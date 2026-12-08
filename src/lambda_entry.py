"""Run Django behind API Gateway using Lambda's event format."""
from hmac import compare_digest
from ipaddress import IPv6Address, IPv6Network, ip_address
import os

from django.conf import settings
from django.db import connection
from django.utils.csp import CSP
from mangum import Mangum

# Refuse to use the local development signing key in Lambda.
if len(os.environ.get("DJANGO_SECRET_KEY", "")) < 50:
    raise RuntimeError("A deployment signing key is required")
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "budgetwise.settings")

# Apply deployment settings before Django initializes; runserver is unaffected.
settings.DEBUG = False
settings.ENABLE_DJANGO_ADMIN = False
settings.ALLOWED_HOSTS = ["budget-wise.dev"]
settings.CSRF_TRUSTED_ORIGINS = ["https://budget-wise.dev"]
settings.SECURE_SSL_REDIRECT = True
settings.SECURE_HSTS_SECONDS = 31_536_000
settings.SECURE_HSTS_INCLUDE_SUBDOMAINS = True
settings.MIDDLEWARE = ["django.middleware.csp.ContentSecurityPolicyMiddleware", *settings.MIDDLEWARE]
settings.SECURE_CSP = {
    "default-src": [CSP.SELF],
    "base-uri": [CSP.NONE],
    "form-action": [CSP.SELF],
    "frame-ancestors": [CSP.NONE],
    "object-src": [CSP.NONE],
    "script-src": [CSP.SELF, CSP.NONCE],
    "style-src": [CSP.SELF, CSP.NONCE],
}
settings.SESSION_COOKIE_SECURE = True
settings.CSRF_COOKIE_SECURE = True
settings.SECURE_CONTENT_TYPE_NOSNIFF = True

from budgetwise.asgi import application

# Django handles HTTP but does not implement ASGI startup/shutdown events.
http_handler = Mangum(application, lifespan="off")
ORIGIN_AUTH = os.environ.get("BUDGETWISE_ORIGIN_AUTH", "").encode()


def handler(event, context):
    # CD invokes this exact event through Lambda's authenticated API. Public
    # requests arrive in API Gateway's envelope and cannot select this branch.
    if event == {"operation": "check_database"}:
        try:
            if connection.vendor != "postgresql":
                raise RuntimeError("The deployed database must be PostgreSQL")
            with connection.cursor() as cursor:
                cursor.execute("SELECT 1")
                if cursor.fetchone() != (1,):
                    raise RuntimeError("Database check failed")
            return {"database": "ok"}
        finally:
            connection.close()
    if event == {"operation": "send_fixed_expense_reminders"}:
        from django.core.management import call_command

        try:
            call_command("send_fixed_expense_reminders")
            return {"reminders": "sent"}
        finally:
            connection.close()
    # Only API Gateway v2 can supply origin credentials. Strip the header even
    # during rollout, before Mangum includes the event in Django's request.
    headers = {}
    if event.get("version") == "2.0":
        headers = {key.lower(): value for key, value in (event.get("headers") or {}).items()}
        event = {**event, "headers": headers}
    supplied_auth = headers.pop("x-budgetwise-origin-auth", "").encode()

    if ORIGIN_AUTH:
        visitor = headers.get("cf-connecting-ip", "")
        if not compare_digest(supplied_auth, ORIGIN_AUTH) or "%" in visitor:
            return {"statusCode": 403, "body": "Forbidden"}
        try:
            source = ip_address(visitor)
        except ValueError:
            return {"statusCode": 403, "body": "Forbidden"}
        if isinstance(source, IPv6Address):
            # Keep mapped IPv4 identities consistent. Native IPv6 shares one budget per /64.
            source = source.ipv4_mapped or IPv6Network((source, 64), strict=False).network_address
        # Mangum uses sourceIp for REMOTE_ADDR across all existing limiters.
        request_context = event["requestContext"]
        event["requestContext"] = {
            **request_context, "http": {**request_context["http"], "sourceIp": str(source)},
        }
    return http_handler(event, context)
