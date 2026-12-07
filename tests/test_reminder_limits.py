"""#95 (security finding F6): one student cannot flood the shared reminder email."""

from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from decimal import Decimal
from io import StringIO
from smtplib import SMTPException
from threading import Barrier
from unittest import skipUnless
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core import mail
from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import close_old_connections, connection, connections
from django.test import Client, TestCase, TransactionTestCase, override_settings
from django.urls import reverse

from transactions.models import Transaction
from transactions.views import ExpenseForm


LIMIT = 25
LIMIT_ERROR = "You can have up to 25 repeating expenses."
TODAY = date(2026, 11, 1)
MAILERS = {"default": {"BACKEND": "django.core.mail.backends.locmem.EmailBackend"}}
SEND_MAIL = "transactions.management.commands.send_fixed_expense_reminders.send_mail"


def make_student(name):
    return get_user_model().objects.create_user(username=name, email=f"{name}@example.com")


def make_expenses(owner, count, **changes):
    values = {
        "owner": owner,
        "kind": Transaction.Kind.EXPENSE,
        "amount": Decimal("10.00"),
        "date": TODAY,
        "description": "Bill",
        "category": "Housing",
        "is_fixed": True,
        "recurrence": Transaction.Recurrence.MONTHLY,
        "next_due_date": TODAY + timedelta(days=1),
        **changes,
    }
    return [Transaction.objects.create(**values) for _ in range(count)]


def expense_data(**changes):
    return {
        "amount": "650.00",
        "date": "2026-11-01",
        "description": "Rent",
        "category": "Housing",
        "is_fixed": "fixed",
        "recurrence": "monthly",
        "next_due_date": "2026-12-01",
        "reminder_days": "3",
        **changes,
    }


NOT_REPEATING = {"recurrence": "", "next_due_date": ""}


def schedules(owner):
    return Transaction.objects.filter(owner=owner, is_demo=False).exclude(recurrence="")


class ScheduleLimitTests(TestCase):
    def setUp(self):
        self.student = make_student("limit-student")
        self.client.force_login(self.student)

    def add(self, **changes):
        return self.client.post(reverse("record_expense"), expense_data(**changes))

    def edit(self, entry, **changes):
        return self.client.post(
            reverse("edit_transaction", args=[entry.pk]), expense_data(**changes),
        )

    def test_last_schedule_saves_and_the_next_one_is_rejected(self):
        make_expenses(self.student, LIMIT - 1)

        self.assertRedirects(self.add(), reverse("record_expense"))
        response = self.add(description="One too many")

        self.assertContains(response, LIMIT_ERROR)
        self.assertEqual(list(response.context["form"].errors), ["recurrence"])
        self.assertEqual(schedules(self.student).count(), LIMIT)
        self.assertFalse(Transaction.objects.filter(description="One too many").exists())

    def test_dialog_returns_the_limit_as_a_form_error(self):
        make_expenses(self.student, LIMIT)

        response = self.client.post(
            reverse("record_expense"), expense_data(),
            headers={"X-Requested-With": "XMLHttpRequest"},
        )

        self.assertContains(response, LIMIT_ERROR, status_code=422)
        self.assertEqual(schedules(self.student).count(), LIMIT)

    def test_entries_that_do_not_repeat_still_save_at_the_limit(self):
        make_expenses(self.student, LIMIT)

        self.assertEqual(self.add(**NOT_REPEATING).status_code, 302)
        self.assertEqual(self.add(is_fixed="variable").status_code, 302)
        self.assertEqual(self.client.post(reverse("record_income"), {
            "amount": "10.00", "date": "2026-11-01", "description": "Job",
        }).status_code, 302)
        self.assertEqual(schedules(self.student).count(), LIMIT)

    def test_payment_still_advances_its_schedule_at_the_limit(self):
        make_expenses(self.student, LIMIT - 1)
        rent, = make_expenses(
            self.student, 1, description="Rent", amount=Decimal("650.00"),
        )

        self.assertEqual(self.add(**NOT_REPEATING).status_code, 302)

        rent.refresh_from_db()
        self.assertEqual(rent.next_due_date, date(2026, 12, 2))

    def test_edit_cannot_add_a_schedule_past_the_limit(self):
        make_expenses(self.student, LIMIT)
        plain, = make_expenses(
            self.student, 1, recurrence="", next_due_date=None, description="Plain",
        )

        response = self.edit(plain)

        self.assertContains(response, LIMIT_ERROR)
        plain.refresh_from_db()
        self.assertEqual(
            (plain.description, plain.recurrence, plain.next_due_date), ("Plain", "", None),
        )

    def test_student_already_over_the_limit_can_edit_and_remove_schedules(self):
        changed, stopped, deleted, *_ = make_expenses(self.student, LIMIT + 3)

        self.assertEqual(self.edit(changed, recurrence="weekly").status_code, 302)
        changed.refresh_from_db()
        self.assertEqual(changed.recurrence, "weekly")
        self.assertEqual(self.edit(stopped, **NOT_REPEATING).status_code, 302)
        self.assertEqual(
            self.client.post(reverse("delete_transaction", args=[deleted.pk])).status_code, 302,
        )
        # Still one over the limit, so a new schedule must wait.
        self.assertEqual(schedules(self.student).count(), LIMIT + 1)
        self.assertContains(self.add(), LIMIT_ERROR)

    def test_stopping_a_schedule_makes_room_for_another(self):
        first, *_ = make_expenses(self.student, LIMIT)

        self.edit(first, **NOT_REPEATING)

        self.assertEqual(self.add().status_code, 302)
        self.assertEqual(schedules(self.student).count(), LIMIT)

    def test_other_students_and_demo_entries_do_not_count(self):
        make_expenses(make_student("other-student"), LIMIT)
        make_expenses(self.student, LIMIT, is_demo=True)

        self.assertEqual(self.add().status_code, 302)

    def test_past_due_schedules_count_toward_the_limit(self):
        make_expenses(self.student, LIMIT, next_due_date=TODAY - timedelta(days=30))

        self.assertContains(self.add(), LIMIT_ERROR)
        self.assertEqual(schedules(self.student).count(), LIMIT)

    def test_edit_rechecks_a_schedule_that_changed_after_it_loaded(self):
        entry, *_ = make_expenses(self.student, LIMIT)
        original_save = ExpenseForm.save

        def replace_schedule_before_save(form, *args, **kwargs):
            # Another tab stops this schedule and uses the free place.
            Transaction.objects.filter(pk=entry.pk).update(recurrence="", next_due_date=None)
            make_expenses(self.student, 1)
            return original_save(form, *args, **kwargs)

        with patch.object(ExpenseForm, "save", replace_schedule_before_save):
            response = self.edit(entry)

        self.assertContains(response, LIMIT_ERROR)
        self.assertEqual(schedules(self.student).count(), LIMIT)


@override_settings(MAILERS=MAILERS)
class ReminderEmailLimitTests(TestCase):
    def setUp(self):
        self.student = make_student("email-student")

    def run_check(self):
        output = StringIO()
        call_command("send_fixed_expense_reminders", date=TODAY.isoformat(), stdout=output)
        return output.getvalue()

    def test_run_sends_the_soonest_reminders_and_the_next_run_sends_the_rest(self):
        # The later due dates have lower IDs, so ID order would send them first.
        make_expenses(self.student, 2, description="Later",
                      next_due_date=TODAY + timedelta(days=3))
        make_expenses(self.student, LIMIT, description="Sooner")

        output = self.run_check()

        self.assertEqual(len(mail.outbox), LIMIT)
        self.assertTrue(all("Sooner" in message.subject for message in mail.outbox))
        self.assertIn("Held 2 reminder(s)", output)

        output = self.run_check()

        self.assertEqual(len(mail.outbox), LIMIT + 2)
        self.assertNotIn("Held", output)

    def test_one_student_at_the_limit_does_not_block_another(self):
        make_expenses(self.student, LIMIT + 5)
        other = make_student("other-email-student")
        make_expenses(other, 1, next_due_date=TODAY + timedelta(days=3))

        self.run_check()

        recipients = [message.to[0] for message in mail.outbox]
        self.assertEqual(recipients.count(self.student.email), LIMIT)
        self.assertEqual(recipients.count(other.email), 1)

    def test_reminders_already_sent_do_not_use_the_limit(self):
        make_expenses(self.student, LIMIT,
                      last_reminded_due_date=TODAY + timedelta(days=1))
        make_expenses(self.student, 1, description="New")

        self.run_check()

        self.assertEqual([message.subject for message in mail.outbox],
                         ["Upcoming fixed expense: New"])

    def test_failed_sends_count_toward_the_limit_and_can_be_retried(self):
        make_expenses(self.student, LIMIT + 5)

        with patch(SEND_MAIL, side_effect=SMTPException("mail is down")) as sender:
            with self.assertRaises(CommandError):
                self.run_check()
        self.assertEqual(sender.call_count, LIMIT)

        self.run_check()
        self.assertEqual(len(mail.outbox), LIMIT)

    def test_run_with_failed_sends_still_reports_held_reminders(self):
        make_expenses(self.student, LIMIT + 2)
        output = StringIO()

        with patch(SEND_MAIL, side_effect=SMTPException("mail is down")):
            with self.assertRaisesMessage(CommandError, f"Failed to send {LIMIT}"):
                call_command("send_fixed_expense_reminders",
                             date=TODAY.isoformat(), stdout=output)

        self.assertIn("Sent 0 fixed expense reminder(s).", output.getvalue())
        self.assertIn("Held 2 reminder(s)", output.getvalue())

    def test_reminder_held_on_its_due_date_is_not_sent_later(self):
        make_expenses(self.student, LIMIT, description="Sent", next_due_date=TODAY)
        make_expenses(self.student, 1, description="Held", next_due_date=TODAY)

        self.assertIn("Held 1 reminder(s)", self.run_check())
        call_command("send_fixed_expense_reminders",
                     date=(TODAY + timedelta(days=1)).isoformat(), stdout=StringIO())

        self.assertEqual(len(mail.outbox), LIMIT)
        self.assertFalse(any("Held" in message.subject for message in mail.outbox))


@skipUnless(connection.vendor == "postgresql" or (
    connection.vendor == "sqlite" and connection.settings_dict["TEST"].get("NAME")
    and "memory" not in str(connection.settings_dict["TEST"]["NAME"])
), "Concurrency test requires PostgreSQL or file-backed SQLite")
class ScheduleLimitConcurrencyTests(TransactionTestCase):
    def test_simultaneous_adds_and_edits_share_the_last_place(self):
        student = make_student("concurrent-student")
        make_expenses(student, LIMIT - 1)
        plain = make_expenses(student, 4, recurrence="", next_due_date=None)
        urls = [reverse("record_expense")] * 4 + [
            reverse("edit_transaction", args=[entry.pk]) for entry in plain
        ]
        barrier = Barrier(len(urls))

        def submit(url):
            close_old_connections()
            try:
                client = Client()
                client.force_login(student)
                barrier.wait(timeout=10)
                return client.post(url, expense_data()).status_code
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=len(urls)) as executor:
            statuses = list(executor.map(submit, urls))

        self.assertEqual(sorted(statuses), [200] * 7 + [302])
        self.assertEqual(schedules(student).count(), LIMIT)
