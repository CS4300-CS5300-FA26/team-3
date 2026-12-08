"""Acceptance steps for issue #96, the production Django admin route."""

import importlib
import os
from pathlib import Path
import sys

from behave import given, then, when


def _reload_urls():
    from django.urls import clear_url_caches
    import budgetwise.urls

    importlib.reload(budgetwise.urls)
    clear_url_caches()


def _start_app(context, admin_enabled):
    src = Path(__file__).resolve().parents[2] / "src"
    sys.path.insert(0, str(src))
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "budgetwise.settings")

    import django
    django.setup()

    from django.test import Client, override_settings
    from django.test.runner import DiscoverRunner

    runner = DiscoverRunner(verbosity=0, interactive=False)
    runner.setup_test_environment()
    context.add_cleanup(runner.teardown_test_environment)
    databases = runner.setup_databases()
    context.add_cleanup(runner.teardown_databases, databases)

    override = override_settings(ENABLE_DJANGO_ADMIN=admin_enabled)
    override.enable()
    _reload_urls()

    def restore_urls():
        override.disable()
        _reload_urls()

    context.add_cleanup(restore_urls)
    context.client = Client()


@given("BudgetWise is running with production settings")
def production_settings(context):
    _start_app(context, admin_enabled=False)


@given("BudgetWise is running with local development settings")
def development_settings(context):
    _start_app(context, admin_enabled=True)


@when('an anonymous visitor requests "{path}"')
def anonymous_request(context, path):
    context.response = context.client.get(path)


@when('a signed-in student requests "{path}"')
def signed_in_request(context, path):
    from django.contrib.auth import get_user_model

    user = get_user_model().objects.create_user(username="f1-student")
    context.client.force_login(user)
    context.response = context.client.get(path)


@then("the route returns 404")
def route_missing(context):
    assert context.response.status_code == 404


@then("no admin login form is served")
def no_login_form(context):
    assert b'id="login-form"' not in context.response.content


@when('a student signs in through "{path}"')
def sign_in_with_limits(context, path):
    from django.contrib.auth import get_user_model
    from accounts.models import SignInBudget

    email = "f1-student@example.test"
    password = "LocalTestPassword123!"
    get_user_model().objects.create_user(
        username=email, email=email, password=password,
    )
    context.signed_in = context.client.post(path, {"email": email, "password": password})
    context.client.logout()
    for _ in range(5):
        context.client.post(path, {"email": email, "password": "wrong"})
    context.after_failures = context.client.post(path, {"email": email, "password": password})
    context.client.logout()

    budget = SignInBudget.objects.get(pk=1)
    budget.requests = 100
    budget.save(update_fields=["requests"])
    context.rate_limited = context.client.post(path, {"email": email, "password": password})


@then("the source and shared request limits still apply")
def sign_in_protected(context):
    assert context.signed_in.status_code == 302, context.signed_in.status_code
    assert context.after_failures.status_code == 302, context.after_failures.status_code
    assert context.rate_limited.status_code == 429, context.rate_limited.status_code


@when('a developer requests "{path}"')
def developer_request(context, path):
    context.response = context.client.get(path)


@then("the local admin route remains available")
def local_admin_available(context):
    assert context.response.status_code == 200
    assert b'id="login-form"' in context.response.content
