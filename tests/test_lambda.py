"""Exercise BudgetWise’s Lambda entry point with local requests and test data."""
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest


class LambdaTests(unittest.TestCase):
    def test_https_headers_and_nonce(self):
        self.run_lambda_script("""
import re
previous = None
for _ in range(2):
    response = lambda_entry.handler(event, None)
    assert response["statusCode"] == 200, response["statusCode"]
    headers = response["headers"]
    assert headers.get("strict-transport-security") == "max-age=31536000; includeSubDomains", headers.keys()
    policy = headers["content-security-policy"]
    assert "'unsafe-inline'" not in policy, policy
    nonce = re.search(r"'nonce-([^']+)'", policy)[1]
    assert f"script-src 'self' 'nonce-{nonce}'" in policy
    assert re.findall(r'<script[^>]*>', response["body"]) == [f'<script nonce="{nonce}">']
    assert f'<style nonce="{nonce}">' in response["body"]
    assert nonce != previous
    previous = nonce
""")

    def test_dashboard_inline_scripts_and_styles_match_the_response_policy(self):
        self.run_lambda_script("""
import re
from html.parser import HTMLParser
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import Client

call_command("migrate", verbosity=0)
client = Client()
client.force_login(get_user_model().objects.create_user(username="dashboard-test"))
event["cookies"] = [f"sessionid={client.cookies['sessionid'].value}"]
event["rawPath"] = event["requestContext"]["http"]["path"] = "/dashboard/"
response = lambda_entry.handler(event, None)
assert response["statusCode"] == 200, response["statusCode"]
policy = response["headers"]["content-security-policy"]
nonce = re.search(r"'nonce-([^']+)'", policy)[1]
assert f"script-src 'self' 'nonce-{nonce}'" in policy
assert f"style-src 'self' 'nonce-{nonce}'" in policy

class DashboardTags(HTMLParser):
    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "style" or (tag == "script" and "src" not in attrs):
            assert attrs.get("nonce") == nonce, tag
            found.add(tag)

found = set()
DashboardTags().feed(response["body"])
assert found == {"script", "style"}, found
""")

    def test_cloudflare_identity_requires_origin_authentication(self):
        self.run_lambda_script("""
from unittest.mock import patch

headers = event["headers"]
headers["cf-connecting-ip"] = "2001:0db8::1"
headers["x-forwarded-for"] = "198.51.100.100"
with patch.object(lambda_entry, "http_handler") as http:
    assert lambda_entry.handler(event, None)["statusCode"] == 403
    http.assert_not_called()
    headers["x-budgetwise-origin-auth"] = "wrong"
    assert lambda_entry.handler(event, None)["statusCode"] == 403
    http.assert_not_called()
    headers["x-budgetwise-origin-auth"] = "test-origin-auth"
    assert lambda_entry.handler({**event, "version": "1.0"}, None)["statusCode"] == 403
    http.assert_not_called()
    lambda_entry.handler(event, None)
    forwarded = http.call_args.args[0]
    assert forwarded["requestContext"]["http"]["sourceIp"] == "2001:db8::"
    assert "x-budgetwise-origin-auth" not in forwarded["headers"]
    headers["cf-connecting-ip"] = "2001:db8::1, 198.51.100.100"
    assert lambda_entry.handler(event, None)["statusCode"] == 403
    assert http.call_count == 1
    for visitor in ("192.0.2.4", "::ffff:192.0.2.4"):
        headers["cf-connecting-ip"] = visitor
        lambda_entry.handler(event, None)
        assert http.call_args.args[0]["requestContext"]["http"]["sourceIp"] == "192.0.2.4"
""", origin_auth="test-origin-auth")

    def test_visitors_at_one_edge_have_separate_sign_in_budgets(self):
        self.run_lambda_script("""
from http.cookies import SimpleCookie
from urllib.parse import urlencode
from django.core.management import call_command

call_command("migrate", verbosity=0)
headers = event["headers"]
headers.update({"x-budgetwise-origin-auth": "test-origin-auth", "cf-connecting-ip": "2001:db8:1:2::1"})
page = lambda_entry.handler(event, None)
assert page["statusCode"] == 200, page["statusCode"]
csrf = SimpleCookie(page["cookies"][0])["csrftoken"].value
event["cookies"] = [f"csrftoken={csrf}"]
headers.update({"content-type": "application/x-www-form-urlencoded", "origin": "https://budget-wise.dev"})
event["requestContext"]["http"]["method"] = "POST"

for index in range(11):
    event["body"] = urlencode({
        "csrfmiddlewaretoken": csrf, "email": f"visitor{index}@example.test", "password": "local-check"
    })
    response = lambda_entry.handler(event, None)
    assert response["statusCode"] == (200 if index < 10 else 429), response["statusCode"]

headers["cf-connecting-ip"] = "2001:db8:1:2::2"
assert lambda_entry.handler(event, None)["statusCode"] == 429
headers["cf-connecting-ip"] = "2001:db8:1:3::1"
assert lambda_entry.handler(event, None)["statusCode"] == 200
""", origin_auth="test-origin-auth")

    def run_lambda_script(self, script, origin_auth=""):
        env = dict(os.environ, DJANGO_SETTINGS_MODULE="budgetwise.settings",
                   DJANGO_SECRET_KEY="local-test-only-" * 5, DB_HOST="",
                   BUDGETWISE_ORIGIN_AUTH=origin_auth,
                   PYTHONPATH=str(Path(__file__).resolve().parents[1] / "src"))
        # Isolate production settings and share a disposable database across ASGI threads.
        with TemporaryDirectory() as directory:
            env["LAMBDA_TEST_DB"] = str(Path(directory) / "db.sqlite3")
            result = subprocess.run([sys.executable, "-c", """
import os
from django.conf import settings
settings.DATABASES["default"]["NAME"] = os.environ["LAMBDA_TEST_DB"]
import lambda_entry
event = {
    "version": "2.0", "rawPath": "/sign-in/", "rawQueryString": "",
    "headers": {"host": "budget-wise.dev", "x-forwarded-proto": "https"},
    "requestContext": {"http": {
        "method": "GET", "path": "/sign-in/", "sourceIp": "192.0.2.1",
    }},
}
""" + script], env=env, capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_signed_in_student_cannot_reach_production_admin(self):
        self.run_lambda_script("""
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import Client

call_command("migrate", verbosity=0, interactive=False)
email = "f1-student@example.test"
user = get_user_model().objects.create_user(
    username=email, email=email, password="LocalTestPassword123!",
)
client = Client()
host = {"secure": True, "HTTP_HOST": "budget-wise.dev"}
client.force_login(user)
assert client.get("/admin/", **host).status_code == 404
assert client.get("/admin/auth/user/", **host).status_code == 404
""")

    def test_production_admin_routes_are_unavailable(self):
        self.run_lambda_script("""
from django.test import Client

client = Client()
host = {"secure": True, "HTTP_HOST": "budget-wise.dev"}
for path in ("/admin/login/", "/admin/auth/user/"):
    response = client.get(path, **host)
    assert response.status_code == 404, (path, response.status_code)
response = client.post("/admin/login/", {
    "username": "admin@example.test", "password": "wrong",
}, **host)
assert response.status_code == 404, response.status_code
assert client.get("/sign-in/", **host).status_code == 200
""")

    def test_database_probe_and_public_request_separation(self):
        self.run_lambda_script("""
from unittest.mock import MagicMock, patch

db = MagicMock()
db.vendor = "postgresql"
db.cursor.return_value.__enter__.return_value.fetchone.return_value = (1,)
with patch.object(lambda_entry, "connection", db):
    assert lambda_entry.handler({"operation": "check_database"}, None) == {"database": "ok"}
    db.close.assert_called_once()

    db.reset_mock()
    event = {"version": "2.0", "body": '{"operation":"check_database"}'}
    with patch.object(lambda_entry, "http_handler", return_value={"statusCode": 200}) as http:
        assert lambda_entry.handler(event, None) == {"statusCode": 200}
        http.assert_called_once_with({**event, "headers": {}}, None)
    db.cursor.assert_not_called()

    db.vendor = "sqlite"
    try:
        lambda_entry.handler({"operation": "check_database"}, None)
    except RuntimeError:
        pass
    else:
        raise AssertionError("Deployment check accepted SQLite")
    db.close.assert_called_once()
""")

    def test_rollout_uses_gateway_ip_and_strips_origin_credential(self):
        self.run_lambda_script("""
from unittest.mock import patch
from django.shortcuts import render

event["headers"].update({
    "CF-Connecting-IP": "198.51.100.1",
    "X-Forwarded-For": "198.51.100.2",
    "X-BudgetWise-Origin-Auth": "staged-origin-auth",
})
with patch("accounts.views.render", wraps=render) as page:
    assert lambda_entry.handler(event, None)["statusCode"] == 200
request = page.call_args.args[0]
assert request.META["REMOTE_ADDR"] == "192.0.2.1"
assert "HTTP_X_BUDGETWISE_ORIGIN_AUTH" not in request.META
assert "x-budgetwise-origin-auth" not in request.scope["aws.event"]["headers"]
""")
