"""#94 (security finding F4): out-of-range dates and NUL bytes must not cause errors."""

from datetime import date
from decimal import Decimal

from django.conf import settings
from django.contrib.auth import get_user_model
from django.db import connection
from django.test import TestCase
from django.urls import reverse

from transactions.models import Transaction


DATE_ERROR = "Enter a date on or before December 31, 2100."


class DateLimitTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.student = get_user_model().objects.create_user(username="date-student")

    def setUp(self):
        self.client.force_login(self.student)

    def expense_data(self, **changes):
        return {
            "amount": "650.00",
            "date": "2026-11-01",
            "description": "Rent",
            "category": "Housing",
            "is_fixed": "fixed",
            "recurrence": "",
            "next_due_date": "",
            "reminder_days": "30",
            **changes,
        }

    def saved(self):
        # Migrations add demo rows, so count only this student's transactions.
        return Transaction.objects.filter(owner=self.student)

    def make_schedule(self, recurrence, due):
        return Transaction.objects.create(
            owner=self.student,
            kind=Transaction.Kind.EXPENSE,
            amount=Decimal("650.00"),
            date=date(2026, 11, 1),
            description="Rent",
            category="Housing",
            is_fixed=True,
            recurrence=recurrence,
            next_due_date=due,
            reminder_days=30,
        )

    def test_fixed_expense_near_the_last_date_shows_an_error(self):
        # Adding the 30-day reminder window to these dates overflows.
        for value in ("9999-12-02", "9999-12-31"):
            with self.subTest(date=value):
                response = self.client.post(
                    reverse("record_expense"), self.expense_data(date=value),
                )
                self.assertContains(response, DATE_ERROR)
        self.assertFalse(self.saved().exists())

    def test_payment_cannot_advance_a_stored_schedule_past_the_last_date(self):
        # Rows saved before this limit can still hold these due dates. The form
        # must reject the payment date before the schedule code can overflow.
        for recurrence, due in (
            (Transaction.Recurrence.DAILY, date(9999, 12, 31)),
            (Transaction.Recurrence.WEEKLY, date(9999, 12, 25)),
            (Transaction.Recurrence.MONTHLY, date(9999, 12, 1)),
        ):
            with self.subTest(recurrence=recurrence):
                # A second schedule would stop the payment from matching.
                self.saved().delete()
                schedule = self.make_schedule(recurrence, due)
                response = self.client.post(
                    reverse("record_expense"), self.expense_data(date="9999-12-01"),
                )
                self.assertContains(response, DATE_ERROR)
                schedule.refresh_from_db()
                self.assertEqual(schedule.next_due_date, due)
                self.assertEqual(self.saved().count(), 1)

    def test_next_due_date_has_the_same_limit(self):
        response = self.client.post(reverse("record_expense"), self.expense_data(
            recurrence=Transaction.Recurrence.MONTHLY, next_due_date="2101-01-01",
        ))

        self.assertContains(response, DATE_ERROR, count=1)
        self.assertEqual(list(response.context["form"].errors), ["next_due_date"])
        self.assertFalse(self.saved().exists())

    def test_hidden_next_due_date_does_not_block_a_variable_expense(self):
        response = self.client.post(reverse("record_expense"), self.expense_data(
            is_fixed="variable", next_due_date="9999-12-31",
        ))

        self.assertRedirects(response, reverse("record_expense"))
        self.assertIsNone(self.saved().get().next_due_date)

    def test_income_date_has_the_same_limit(self):
        response = self.client.post(reverse("record_income"), {
            "amount": "10.00", "date": "2101-01-01", "description": "Job",
        })

        self.assertContains(response, DATE_ERROR)
        self.assertFalse(self.saved().exists())

    def test_edit_rejects_a_late_date_and_keeps_the_saved_one(self):
        expense = self.make_schedule(Transaction.Recurrence.MONTHLY, date(2026, 12, 1))
        response = self.client.post(
            reverse("edit_transaction", args=[expense.pk]),
            self.expense_data(
                date="9999-12-31", recurrence=Transaction.Recurrence.MONTHLY,
                next_due_date="2026-12-01",
            ),
        )

        self.assertContains(response, DATE_ERROR)
        expense.refresh_from_db()
        self.assertEqual(expense.date, date(2026, 11, 1))

    def test_dialog_returns_the_date_error_as_a_form_error(self):
        response = self.client.post(
            reverse("record_expense"), self.expense_data(date="9999-12-31"),
            headers={"X-Requested-With": "XMLHttpRequest"},
        )

        self.assertContains(response, DATE_ERROR, status_code=422)

    def test_payment_on_the_last_date_saves_and_leaves_its_schedule_unchanged(self):
        # Advancing would store a due date the edit form then rejects.
        for recurrence in (
            Transaction.Recurrence.DAILY,
            Transaction.Recurrence.WEEKLY,
            Transaction.Recurrence.MONTHLY,
        ):
            with self.subTest(recurrence=recurrence):
                self.saved().delete()
                schedule = self.make_schedule(recurrence, date(2100, 12, 31))
                response = self.client.post(
                    reverse("record_expense"), self.expense_data(date="2100-12-31"),
                )
                self.assertRedirects(response, reverse("record_expense"))
                self.assertTrue(self.saved().filter(date=date(2100, 12, 31)).exists())
                schedule.refresh_from_db()
                self.assertEqual(schedule.next_due_date, date(2100, 12, 31))

    def test_payment_still_advances_a_schedule_within_the_limit(self):
        schedule = self.make_schedule(Transaction.Recurrence.MONTHLY, date(2100, 11, 30))
        response = self.client.post(
            reverse("record_expense"), self.expense_data(date="2100-11-30"),
        )

        self.assertRedirects(response, reverse("record_expense"))
        schedule.refresh_from_db()
        self.assertEqual(schedule.next_due_date, date(2100, 12, 30))


class DashboardFilterTests(TestCase):
    def setUp(self):
        self.student = get_user_model().objects.create_user(username="filter-student")
        self.client.force_login(self.student)

    def test_category_filter_with_a_nul_byte_is_ignored(self):
        # PostgreSQL raises an error for NUL in a text parameter; SQLite does not.
        # Checking that the filter is dropped covers both databases.
        for category in ("\x00", "Food\x00", "Fo\x00od"):
            with self.subTest(category=category):
                response = self.client.get(reverse("dashboard"), {
                    "month": "2026-11", "period": "selected_month", "category": category,
                })
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.context["filter_values"], {})


class SessionCookieTests(TestCase):
    def get_with_cookie(self, value):
        """Load the sign-in page and return its response and database parameters."""
        parameters = []

        def record(execute, sql, params, many, context):
            parameters.extend(params or ())
            return execute(sql, params, many, context)

        with connection.execute_wrapper(record):
            response = self.client.get(
                reverse("sign_in"),
                headers={"Cookie": f"{settings.SESSION_COOKIE_NAME}={value}"},
            )
        return response, parameters

    def test_session_cookie_with_a_nul_byte_never_reaches_the_database(self):
        # Cookie parsing turns \000 inside quotes into a NUL byte. PostgreSQL
        # rejects it but SQLite does not, so check the query parameters.
        for value in ('"' + r"\000" * 8 + '"', r'"abcdefgh\000"'):
            with self.subTest(cookie=value):
                response, parameters = self.get_with_cookie(value)
                self.assertEqual(response.status_code, 200)
                self.assertFalse([p for p in parameters if "\x00" in str(p)])

    def test_ordinary_session_cookie_still_signs_the_student_in(self):
        student = get_user_model().objects.create_user(username="cookie-student")
        self.client.force_login(student)
        key = self.client.cookies[settings.SESSION_COOKIE_NAME].value

        response, parameters = self.get_with_cookie(key)

        self.assertRedirects(response, reverse("dashboard"))
        self.assertIn(key, parameters)
