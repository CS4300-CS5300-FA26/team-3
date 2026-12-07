"""Issue #95 (security finding F6) acceptance steps. Shared steps are in common_steps.py."""

from datetime import date
from decimal import Decimal

from behave import given, then, when


EXPENSE = {
    "amount": "10.00",
    "date": "2026-10-01",
    "description": "Subscription",
    "category": "Other",
    "is_fixed": "fixed",
}
SCHEDULE = {"recurrence": "monthly", "next_due_date": "2026-11-01"}


def create_expense(context, **changes):
    # Create rows directly so a scenario can start over the limit.
    return context.Transaction.objects.create(
        owner=context.student,
        kind=context.Transaction.Kind.EXPENSE,
        amount=Decimal("10.00"),
        date=date(2026, 10, 1),
        description="Subscription",
        category="Other",
        is_fixed=True,
        **changes,
    )


def edit_expense(context, expense, **changes):
    from django.urls import reverse

    context.response = context.client.post(
        reverse("edit_transaction", args=[expense.pk]), {**EXPENSE, **changes},
    )


@given("I already have {count:d} repeating expenses")
def existing_schedules(context, count):
    context.schedules = [
        create_expense(context, recurrence="monthly", next_due_date=date(2026, 11, 1))
        for _ in range(count)
    ]


@given("I have an expense that does not repeat")
def plain_expense(context):
    context.plain = create_expense(context)


@when("I try to add another repeating expense")
def add_schedule(context):
    from django.urls import reverse

    context.response = context.client.post(
        reverse("record_expense"), {**EXPENSE, **SCHEDULE},
    )


@when("I try to make that expense repeat")
def make_expense_repeat(context):
    edit_expense(context, context.plain, **SCHEDULE)


@when("I stop one of them from repeating")
def stop_schedule(context):
    # The edit form submits these fields as blank when nothing is selected.
    edit_expense(context, context.schedules[0], recurrence="", next_due_date="")
    assert context.response.status_code == 302, "The schedule was not stopped"


@then("the repeating expense is saved")
def schedule_saved(context):
    assert context.response.status_code == 302, "The repeating expense was not saved"


@then("I have {count:d} repeating expenses")
def schedule_count(context, count):
    saved = context.Transaction.objects.filter(
        owner=context.student, is_demo=False,
    ).exclude(recurrence="").count()
    assert saved == count, f"Expected {count} repeating expenses, found {saved}"


@then("I receive {count:d} reminder emails")
def reminder_email_count(context, count):
    assert len(context.sent_email) == count, f"Received {len(context.sent_email)} emails"
    assert all(message.to == [context.student.email] for message in context.sent_email)
