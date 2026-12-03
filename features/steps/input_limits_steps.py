"""Issue #94 (security finding F4) acceptance steps. Shared steps are in common_steps.py."""

from datetime import date
from decimal import Decimal

from behave import given, then, when


def save_fixed_expense(context, entry_date):
    from django.urls import reverse

    context.response = context.client.post(reverse("record_expense"), {
        "amount": "650.00",
        "date": entry_date,
        "description": "Rent",
        "category": "Housing",
        "is_fixed": "fixed",
    })


@given("I have a {frequency} fixed expense due on {due}")
def stored_schedule(context, frequency, due):
    # Create the row directly because the form no longer accepts this due date.
    context.schedule = context.Transaction.objects.create(
        owner=context.student,
        kind=context.Transaction.Kind.EXPENSE,
        amount=Decimal("650.00"),
        date=date(2026, 11, 1),
        description="Rent",
        category="Housing",
        is_fixed=True,
        recurrence=frequency,
        next_due_date=date.fromisoformat(due),
        reminder_days=30,
    )


@when("I try to save a fixed expense dated {entry_date}")
@when("I try to save its payment dated {entry_date}")
def try_fixed_expense(context, entry_date):
    save_fixed_expense(context, entry_date)


@then("the payment is saved")
def payment_saved(context):
    assert context.response.status_code == 302, "The payment was not saved"
    assert context.Transaction.objects.filter(
        owner=context.student, recurrence="", description="Rent",
    ).exists()


@when("I filter the dashboard by a category containing a NUL byte")
def filter_with_nul(context):
    from django.urls import reverse

    context.response = context.client.get(reverse("dashboard"), {
        "month": "2026-11", "period": "selected_month", "category": "Food\x00",
    })


@then("the dashboard loads without a category filter")
def no_category_filter(context):
    assert context.response.status_code == 200
    assert context.response.context["filter_values"] == {}


@when("I open the dashboard with a session cookie containing a NUL byte")
def open_with_nul_cookie(context):
    from django.conf import settings
    from django.db import connection
    from django.urls import reverse

    context.parameters = []

    def record(execute, sql, params, many, wrapper_context):
        context.parameters.extend(params or ())
        return execute(sql, params, many, wrapper_context)

    # Cookie parsing turns \000 inside quotes into a NUL byte.
    with connection.execute_wrapper(record):
        context.response = context.client.get(
            reverse("dashboard"),
            headers={"Cookie": settings.SESSION_COOKIE_NAME + r'="abcdefgh\000"'},
        )


@then("I am asked to sign in")
def asked_to_sign_in(context):
    from django.urls import reverse

    assert context.response.status_code == 302
    assert context.response.url.startswith(reverse("sign_in"))


@then("the NUL byte does not reach the database")
def no_nul_parameter(context):
    assert not [value for value in context.parameters if "\x00" in str(value)]
