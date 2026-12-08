"""Acceptance steps for issue #100, safe log redaction."""

import logging
import os
from pathlib import Path
import sys
from time import perf_counter

from behave import given, when, then


def _start_app():
    src = Path(__file__).resolve().parents[2] / "src"
    if str(src) not in sys.path:
        sys.path.insert(0, str(src))
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "budgetwise.settings")

    import django
    django.setup()


@given("a log message contains a supported token format")
def supported_token(context):
    _start_app()

    from accounts.verification import issue_verification_token

    context.token = issue_verification_token("student@example.com")
    context.message = f"Verification token: {context.token}"


@given("a log message contains a long value with no token")
def long_message(context):
    _start_app()
    context.message = "a" * 100_000


@when("the message is prepared for logging")
def prepare_message(context):
    from accounts.logging import VerificationTokenFilter

    record = logging.LogRecord(
        "django.request", logging.WARNING, "", 0,
        context.message, (), None,
    )

    start = perf_counter()
    VerificationTokenFilter().filter(record)
    context.elapsed = perf_counter() - start
    context.result = record.getMessage()


@then("the token value is hidden")
def token_hidden(context):
    assert context.token not in context.result
    assert "[redacted]" in context.result


@then("redaction completes within a bounded time")
def bounded_redaction(context):
    assert context.result == context.message
    assert context.elapsed < 0.1


@given("an anonymous request uses a long invalid path")
def invalid_path(context):
    _start_app()

    from django.test import Client
    from django.test.runner import DiscoverRunner

    runner = DiscoverRunner(verbosity=0, interactive=False)
    runner.setup_test_environment()
    context.add_cleanup(runner.teardown_test_environment)
    databases = runner.setup_databases()
    context.add_cleanup(runner.teardown_databases, databases)

    context.client = Client()
    context.path = "/" + "a" * 4_000 + "/"


@when("the app logs the resulting 404")
def request_invalid_path(context):
    start = perf_counter()
    context.response = context.client.get(context.path)
    context.elapsed = perf_counter() - start


@then("logging does not cause excessive processing or a server error")
def safe_request_logging(context):
    assert context.response.status_code == 404
    assert context.elapsed < 0.5