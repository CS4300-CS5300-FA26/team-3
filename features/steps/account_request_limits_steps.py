from behave import given, then, when

from sign_in_lockout_steps import setup_database


@given("BudgetWise accepts public account requests")
def public_account_requests(context):
    setup_database(context)


@when('a signed-out visitor submits 11 "{action}" requests from one address')
def exhaust_source_budget(context, action):
    from django.test import override_settings
    from django.urls import reverse

    context.account_request_url = reverse(action)
    context.account_request_data = {"email": "limit-scenario@example.test"}
    override = override_settings(MAILERS={"default": {"BACKEND": "django.core.mail.backends.locmem.EmailBackend"}})
    override.enable()
    context.add_cleanup(override.disable)
    for _ in range(10):
        response = context.client.post(context.account_request_url, context.account_request_data)
        assert response.status_code == 302
    context.response = context.client.post(context.account_request_url, context.account_request_data)


@then("their last account request says to try again later")
def retry_message(context):
    assert context.response.status_code == 429
    assert b"Please try again later" in context.response.content


@then("the form keeps the submitted email address")
def email_is_preserved(context):
    email = context.account_request_data["email"]
    assert f'value="{email}"' in context.response.content.decode()


@then("another address can still submit the same account request")
def another_address_is_admitted(context):
    response = context.client.post(context.account_request_url, context.account_request_data, REMOTE_ADDR="192.0.2.2")
    assert response.status_code == 302
