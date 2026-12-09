
"""Behave steps for issue #11: sign-in throttling and account privacy."""

from decimal import Decimal
from behave import given, when, then


EMAIL = "student@uccs.edu"
PASSWORD = "A-tide-of-bright-copper-42!"


def setup_database(context):
    """Create an isolated Django test database for the scenario."""
    import os
    import sys
    from pathlib import Path

    src = Path(__file__).resolve().parents[2] / "src"
    sys.path.insert(0, str(src))
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "budgetwise.settings")

    import django
    django.setup()

    from django.test import Client
    from django.test.runner import DiscoverRunner

    runner = DiscoverRunner(verbosity=0, interactive=False)
    runner.setup_test_environment()
    context.add_cleanup(runner.teardown_test_environment)

    databases = runner.setup_databases()
    context.add_cleanup(runner.teardown_databases, databases)

    context.client = Client()


def create_student(context, email=EMAIL):
    from django.contrib.auth import get_user_model

    context.student = get_user_model().objects.create_user(
        username=email,
        email=email,
        password=PASSWORD,
    )


def submit_sign_in(context, email, password, remote_address=None):
    from django.urls import reverse

    extra = {"REMOTE_ADDR": remote_address} if remote_address else {}
    context.response = context.client.post(
        reverse("sign_in"),
        {"email": email, "password": password},
        **extra,
    )
    return context.response


@given("I have an account with 3 saved transactions")
def three_saved_transactions(context):
    # Set up the test database and create the student
    setup_database(context)
    create_student(context)

    from django.utils import timezone
    from transactions.models import Transaction

    # Create three transactions for the student
    context.descriptions = [
        "My Grocery Purchase",
        "My Part-time Paycheck",
        "My Bus Fare",
    ]

    for description in context.descriptions:
        Transaction.objects.create(
            owner=context.student,
            kind=Transaction.Kind.INCOME,
            amount=Decimal("20.00"),
            date=timezone.localdate(),
            description=description,
            category="Other",
            is_demo=False,
        )

@when("I sign in with the correct email and password")
def correct_sign_in(context):
    submit_sign_in(context, EMAIL, PASSWORD)


@then("I see my dashboard")
def see_dashboard(context):
    from django.urls import reverse

    assert context.response.status_code == 302
    assert context.response.url == reverse("dashboard")

    context.dashboard_response = context.client.get(
        reverse("dashboard")
    )
    assert context.dashboard_response.status_code == 200


@then("my 3 transactions are listed")
def three_transactions_listed(context):
    transactions = list(
        context.dashboard_response.context["transactions"]
    )

    assert len(transactions) == 3
    assert {
        transaction.description for transaction in transactions
    } == set(context.descriptions)


@given('I have an account with email "{email}"')
def existing_account(context, email):
    setup_database(context)
    create_student(context, email)


@when('I sign in with "{email}" and an incorrect password')
def wrong_password(context, email):
    submit_sign_in(context, email, "WrongPassword123!")


@then("I remain on the sign-in screen")
def remain_on_sign_in(context):
    from django.urls import reverse

    assert context.response.status_code == 200
    assert "_auth_user_id" not in context.client.session
    assert context.response.request["PATH_INFO"] == reverse("sign_in")


@given('no account exists for "{email}"')
def unknown_account(context, email):
    from django.contrib.auth import get_user_model

    setup_database(context)
    assert not get_user_model().objects.filter(email=email).exists()


@when('I sign in with "{email}" and any password')
def unknown_email_sign_in(context, email):
    submit_sign_in(context, email, "AnyPassword123!")


@then('I see a "Create account" link')
def create_account_link(context):
    assert context.response.status_code == 200
    assert "Create account" in context.response.content.decode()


@when("I select Sign out")
def select_sign_out(context):
    from django.urls import reverse

    context.response = context.client.post(reverse("sign_out"))


@then("I am returned to the sign-in screen")
def returned_to_sign_in(context):
    from django.urls import reverse

    assert context.response.status_code == 302
    assert context.response.url == reverse("sign_in")
    assert "_auth_user_id" not in context.client.session


@then("my dashboard is not reachable without signing in again")
def dashboard_requires_login(context):
    from django.urls import reverse

    response = context.client.get(reverse("dashboard"))
    assert response.status_code == 302
    assert response.url.startswith(reverse("sign_in"))


@given('an attacker has made 10 failed sign-in attempts for "{email}" from source "{source}"')
def attacker_reaches_source_limit(context, email, source):
    setup_database(context)
    create_student(context, email)
    context.target_email = email
    for _ in range(10):
        submit_sign_in(context, email, "WrongPassword123!", remote_address=source)


@given('an attacker has made 10 malformed sign-in attempts from source "{source}"')
def attacker_reaches_limit_with_malformed_emails(context, source):
    setup_database(context)
    context.target_email = "not-an-email"
    for index in range(10):
        submit_sign_in(
            context, f"invalid-{index}", "WrongPassword123!", remote_address=source,
        )


@when('the attacker submits another wrong password from source "{source}"')
def attacker_exceeds_source_limit(context, source):
    submit_sign_in(context, context.target_email, "WrongPassword123!", remote_address=source)


@when('the attacker submits another malformed email from source "{source}"')
def attacker_exceeds_limit_with_malformed_email(context, source):
    submit_sign_in(context, "still-not-an-email", "WrongPassword123!", remote_address=source)


@then("further attempts from that source are limited")
def source_is_rate_limited(context):
    assert context.response.status_code == 429
    assert context.response["Retry-After"] == "60"
    assert "Too many sign-in requests" in context.response.content.decode()


@when('the student submits the correct password from source "{source}"')
def student_signs_in_from_other_source(context, source):
    submit_sign_in(context, context.target_email, PASSWORD, remote_address=source)


@then("the student can sign in")
def student_can_sign_in(context):
    see_dashboard(context)


@given('a student account exists for "{email}"')
def account_exists_for_privacy_check(context, email):
    setup_database(context)
    create_student(context, email)
    context.known_email = email


@when('wrong credentials are submitted for "{known_email}" and unknown email "{unknown_email}"')
def submit_known_and_unknown_credentials(context, known_email, unknown_email):
    context.known_response = submit_sign_in(
        context, known_email, "WrongPassword123!", remote_address="192.0.2.10",
    )
    context.unknown_response = submit_sign_in(
        context, unknown_email, "WrongPassword123!", remote_address="192.0.2.20",
    )
    context.unknown_email = unknown_email


@then("the sign-in responses do not reveal which email has an account")
def sign_in_does_not_disclose_account_existence(context):
    error = "Email or password is incorrect"
    for response, email in (
        (context.known_response, context.known_email),
        (context.unknown_response, context.unknown_email),
    ):
        assert response.status_code == 200
        content = response.content.decode()
        assert error in content
        assert email not in content
