from datetime import timedelta
from unittest.mock import patch
from accounts.lockout import cleanup_stale_attempts
from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier, Event
from django.db import connection, connections, close_old_connections
from django.test import Client, TransactionTestCase
from unittest import skipUnless
from accounts.models import FailedSignIn, LoginAttempt, SignInBudget
from transactions.models import Transaction


class LoginLockoutTests(TestCase):

    def create_user(self, email):
        return get_user_model().objects.create_user(
            username=email,
            email=email,
            password="TestPassword123!",
        )

    def fail_login(self, email):
        return self.client.post(
            reverse("sign_in"),
            {
                "email": email,
                "password": "WrongPassword123",
            },
        )

    def test_five_failures_cannot_lock_the_account_owner_out(self):
        self.create_user("test@example.com")

        for _ in range(5):
            self.client.post(
                reverse("sign_in"),
                {"email": "test@example.com", "password": "WrongPassword123"},
                REMOTE_ADDR="192.0.2.10",
            )

        response = self.client.post(
            reverse("sign_in"),
            {"email": "test@example.com", "password": "TestPassword123!"},
            REMOTE_ADDR="192.0.2.20",
        )

        self.assertRedirects(response, reverse("dashboard"))

    def test_repeated_failed_attempts_are_limited_per_source(self):
        self.create_user("test@example.com")
        attacker_source = "192.0.2.10"

        for _ in range(10):
            response = self.client.post(
                reverse("sign_in"),
                {"email": "test@example.com", "password": "WrongPassword123"},
                REMOTE_ADDR=attacker_source,
            )
            self.assertEqual(response.status_code, 200)

        limited = self.client.post(
            reverse("sign_in"),
            {"email": "test@example.com", "password": "WrongPassword123"},
            REMOTE_ADDR=attacker_source,
        )

        self.assertEqual(limited.status_code, 429)
        self.assertEqual(limited["Retry-After"], "60")
        self.assertContains(limited, "Too many sign-in requests", status_code=429)

    def test_malformed_emails_are_counted_toward_the_source_limit(self):
        source = "192.0.2.10"
        for _ in range(10):
            response = self.client.post(
                reverse("sign_in"),
                {"email": "not-an-email", "password": "WrongPassword123"},
                REMOTE_ADDR=source,
            )
            self.assertContains(response, "Email or password is incorrect")

        limited = self.client.post(
            reverse("sign_in"),
            {"email": "still-not-an-email", "password": "WrongPassword123"},
            REMOTE_ADDR=source,
        )

        self.assertEqual(limited.status_code, 429)
        self.assertEqual(limited["Retry-After"], "60")
        budget = SignInBudget.objects.get(pk=1)
        self.assertEqual(budget.requests, 10)
        self.assertEqual(list(budget.sources.values()), [10])
        self.assertFalse(LoginAttempt.objects.exists())

    def test_owner_can_sign_in_from_another_source_after_attack_limit(self):
        self.create_user("test@example.com")
        for _ in range(10):
            self.client.post(
                reverse("sign_in"),
                {"email": "test@example.com", "password": "WrongPassword123"},
                REMOTE_ADDR="192.0.2.10",
            )

        response = self.client.post(
            reverse("sign_in"),
            {"email": "test@example.com", "password": "TestPassword123!"},
            REMOTE_ADDR="192.0.2.20",
        )

        self.assertRedirects(response, reverse("dashboard"))

    def test_invalid_credentials_do_not_disclose_account_existence(self):
        self.create_user("known@example.com")

        known_email_response = self.client.post(
            reverse("sign_in"),
            {"email": "known@example.com", "password": "WrongPassword123"},
            REMOTE_ADDR="192.0.2.10",
        )
        unknown_email_response = self.client.post(
            reverse("sign_in"),
            {"email": "unknown@example.com", "password": "WrongPassword123"},
            REMOTE_ADDR="192.0.2.20",
        )

        self.assertEqual(known_email_response.status_code, 200)
        self.assertEqual(unknown_email_response.status_code, 200)
        self.assertContains(known_email_response, "Email or password is incorrect")
        self.assertContains(unknown_email_response, "Email or password is incorrect")
        self.assertNotContains(known_email_response, "known@example.com")
        self.assertNotContains(unknown_email_response, "unknown@example.com")

    def test_legacy_lockout_state_does_not_block_a_correct_password(self):
        self.create_user("test@example.com")
        LoginAttempt.objects.create(
            email="test@example.com",
            failed_count=5,
            first_failed_at=timezone.now(),
            blocked_until=timezone.now() + timedelta(minutes=15),
        )

        response = self.client.post(
            reverse("sign_in"),
            {"email": "test@example.com", "password": "TestPassword123!"},
        )
        self.assertRedirects(response, reverse("dashboard"))
        attempt = LoginAttempt.objects.get(email="test@example.com")
        self.assertEqual(attempt.failed_count, 0)
        self.assertIsNone(attempt.blocked_until)

    def test_successful_signin_clears_failure_history(self):
        self.create_user("test@example.com")
        for _ in range(5):
            self.fail_login("test@example.com")

        response = self.client.post(
            reverse("sign_in"),
            {"email": "test@example.com", "password": "TestPassword123!"},
        )
        self.assertRedirects(response, reverse("dashboard"))
        attempt = LoginAttempt.objects.filter(
            email="test@example.com"
        ).first()
        self.assertIsNotNone(attempt)
        self.assertEqual(attempt.failed_count, 0)
        self.assertIsNone(attempt.blocked_until)
        self.assertFalse(
            FailedSignIn.objects.filter(
                email="test@example.com"
            ).exists()
        )

    def test_failed_signins_for_one_email_do_not_affect_another_account(self):
        # Create two test users
        self.create_user("user1@example.com")
        self.create_user("user2@example.com")

        for _ in range(5):
            self.fail_login("user1@example.com")

        # A correct password remains valid for the account with failures.
        response = self.client.post(
            reverse("sign_in"),
            {
                "email": "user1@example.com",
                "password": "TestPassword123!",
            },
        )

        self.assertRedirects(response, reverse("dashboard"))

        # Confirm the second user can still sign in
        response = self.client.post(
            reverse("sign_in"),
            {
                "email": "user2@example.com",
                "password": "TestPassword123!",
            },
        )

        self.assertRedirects(response, reverse("dashboard"))

    def test_rolling_fifteen_minute_window(self):
        # Create a test user
        self.create_user("test@example.com")

        # Record four failed sign ins
        for _ in range(4):
            self.fail_login("test@example.com")

        # Move those failures outside the 15 minute window
        old_time = timezone.now() - timedelta(minutes=16)

        FailedSignIn.objects.filter(
            email="test@example.com"
        ).update(created_at=old_time)

        # Submit one new failed sign in
        self.fail_login("test@example.com")

        # Only the recent failure should count
        attempt = LoginAttempt.objects.get(
            email="test@example.com"
        )

        self.assertEqual(attempt.failed_count, 1)
        self.assertIsNone(attempt.blocked_until)

    def test_dashboard_requires_login(self):
        # Try opening the dashboard without signing in
        response = self.client.get(reverse("dashboard"))

        # Confirm the user is redirected to sign in
        self.assertEqual(response.status_code, 302)
        self.assertTrue(
            response.url.startswith(reverse("sign_in"))
        )

    def test_dashboard_only_shows_own_transactions(self):
        # Create two users
        user1 = self.create_user("user1@example.com")
        user2 = self.create_user("user2@example.com")

        # Create transactions for each user
        Transaction.objects.create(
            owner=user1,
            kind="expense",
            amount="25.00",
            date="2026-10-22",
            description="User 1 Purchase",
            category="Food",
        )

        Transaction.objects.create(
            owner=user2,
            kind="expense",
            amount="50.00",
            date="2026-10-22",
            description="User 2 Purchase",
            category="Shopping",
        )

        # Sign in as the first user
        self.client.force_login(user1)

        response = self.client.get(reverse("dashboard"),{"month": "2026-10"},)

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "User 1 Purchase")
        self.assertNotContains(response, "User 2 Purchase")

    def test_logout_invalidates_session(self):
        # Create and sign in a user
        user = self.create_user("test@example.com")
        self.client.force_login(user)

        # Confirm the dashboard is accessible
        response = self.client.get(reverse("dashboard"))
        self.assertEqual(response.status_code, 200)

        # Sign out using POST
        response = self.client.post(reverse("sign_out"))
        self.assertRedirects(response, reverse("sign_in"))

        # Confirm the authenticated session is gone
        self.assertNotIn("_auth_user_id", self.client.session)

        # Confirm the dashboard is protected again
        response = self.client.get(reverse("dashboard"))
        self.assertEqual(response.status_code, 302)
        self.assertTrue(
            response.url.startswith(reverse("sign_in"))
        )


    def test_one_source_cannot_spend_other_sources_signin_capacity(self):
        with patch("accounts.lockout.authenticate", return_value=None) as authenticate:
            for index in range(10):
                response = self.client.post(reverse("sign_in"), {
                    "email": f"source-{index}@example.com", "password": "wrong",
                }, REMOTE_ADDR="192.0.2.1")
                self.assertEqual(response.status_code, 200)
            for index in range(20):
                response = self.client.post(reverse("sign_in"), {
                    "email": f"excess-{index}@example.com", "password": "wrong",
                }, REMOTE_ADDR="192.0.2.1", HTTP_X_FORWARDED_FOR=f"198.51.100.{index}")
                self.assertEqual(response.status_code, 429)
            response = self.client.post(reverse("sign_in"), {
                "email": "other-source@example.com", "password": "wrong",
            }, REMOTE_ADDR="192.0.2.2")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(authenticate.call_count, 11)
        self.assertEqual(SignInBudget.objects.get(pk=1).requests, 11)
        self.assertEqual(LoginAttempt.objects.count(), 11)
        self.assertEqual(FailedSignIn.objects.count(), 11)

    def test_distinct_emails_share_a_request_limit_before_authentication(self):
        SIGN_IN_LIMIT = 100

        with patch("accounts.lockout.authenticate", return_value=None) as authenticate:
            for index in range(SIGN_IN_LIMIT):
                response = self.client.post(reverse("sign_in"), {
                    "email": f"distinct-{index}@example.com", "password": "wrong",
                }, REMOTE_ADDR=f"192.0.2.{index + 1}")
                self.assertEqual(response.status_code, 200)
            response = self.client.post(reverse("sign_in"), {
                "email": "over-limit@example.com", "password": "wrong",
            }, REMOTE_ADDR="198.51.100.1")
        self.assertEqual(response.status_code, 429)
        self.assertEqual(response["Retry-After"], "60")
        self.assertContains(response, "Try again in a minute", status_code=429)
        self.assertEqual(authenticate.call_count, SIGN_IN_LIMIT)
        budget = SignInBudget.objects.get(pk=1)
        self.assertEqual(len(budget.sources), SIGN_IN_LIMIT)
        self.assertTrue(all(len(key) == 64 for key in budget.sources))
        self.assertEqual(LoginAttempt.objects.count(), SIGN_IN_LIMIT)
        self.assertEqual(FailedSignIn.objects.count(), SIGN_IN_LIMIT)

    def test_shared_budget_resets_and_cleanup_runs_on_the_next_active_minute(self):
        now = timezone.now()
        SignInBudget.objects.create(pk=1, requests=100, sources={"expired": 10}, resets_at=now - timedelta(seconds=1))
        LoginAttempt.objects.create(
            email="stale@example.com", failed_count=1,
            first_failed_at=now - timedelta(minutes=20),
        )
        with patch("accounts.lockout.authenticate", return_value=None):
            response = self.fail_login("after-reset@example.com")
        self.assertEqual(response.status_code, 200)
        self.assertFalse(LoginAttempt.objects.filter(email="stale@example.com").exists())
        budget = SignInBudget.objects.get(pk=1)
        self.assertEqual(budget.requests, 1)
        self.assertNotIn("expired", budget.sources)
        self.assertEqual(list(budget.sources.values()), [1])
        self.assertGreater(budget.resets_at, now)

    def test_signin_prunes_idle_records_including_legacy_lockouts(self):
        old = timezone.now() - timedelta(minutes=30)
        LoginAttempt.objects.create(email="stale@example.com", failed_count=1, first_failed_at=old)
        FailedSignIn.objects.create(email="stale@example.com", created_at=old)
        LoginAttempt.objects.create(
            email="blocked@example.com", failed_count=5, first_failed_at=old,
            blocked_until=timezone.now() + timedelta(minutes=10),
        )
        with patch("accounts.lockout.authenticate", return_value=None):
            self.fail_login("new@example.com")
        self.assertFalse(LoginAttempt.objects.filter(email="stale@example.com").exists())
        self.assertFalse(FailedSignIn.objects.filter(email="stale@example.com").exists())
        self.assertFalse(LoginAttempt.objects.filter(email="blocked@example.com").exists())


    def test_cleanup_removes_stale_failures_and_idle_attempts(self):
        # Create an old inactive login record
        LoginAttempt.objects.create(
            email="old@example.com",
            failed_count=2,
            first_failed_at=timezone.now() - timedelta(minutes=30),
        )

        FailedSignIn.objects.create(
            email="old@example.com",
            created_at=timezone.now() - timedelta(minutes=30),
        )

        cleanup_stale_attempts()

        # Inactive identities must not remain permanently.
        self.assertFalse(
            LoginAttempt.objects.filter(
                email="old@example.com"
            ).exists()
        )

        self.assertFalse(
            FailedSignIn.objects.filter(
                email="old@example.com"
            ).exists()
        )

    def test_cleanup_removes_successful_identities_but_keeps_recent_failures(self):
        LoginAttempt.objects.create(email="successful@example.com")
        LoginAttempt.objects.create(
            email="recent@example.com", failed_count=1,
            first_failed_at=timezone.now(),
        )
        cleanup_stale_attempts()
        self.assertFalse(LoginAttempt.objects.filter(email="successful@example.com").exists())
        self.assertTrue(LoginAttempt.objects.filter(email="recent@example.com").exists())

    def test_cleanup_removes_stale_legacy_lockout_records(self):
        LoginAttempt.objects.create(
            email="blocked@example.com",
            failed_count=5,
            first_failed_at=timezone.now() - timedelta(minutes=20),
            blocked_until=timezone.now() + timedelta(minutes=10),
        )

        cleanup_stale_attempts()
        self.assertFalse(LoginAttempt.objects.filter(email="blocked@example.com").exists())



@skipUnless(
    connection.vendor == "postgresql" or (
        connection.vendor == "sqlite"
        and connection.settings_dict["TEST"].get("NAME")
        and "memory" not in str(connection.settings_dict["TEST"]["NAME"])
    ),
    "Concurrency test requires PostgreSQL or file-backed SQLite",
)
class LoginConcurrencyTests(TransactionTestCase):

    def test_simultaneous_failed_logins_do_not_lock_out_the_account(self):
        email = "concurrent@example.com"

        # Create a student account
        get_user_model().objects.create_user(
            username=email,
            email=email,
            password="TestPassword123!",
        )

        # Start five requests at approximately the same time
        barrier = Barrier(5)

        def attempt_login():
            close_old_connections()

            try:
                client = Client()
                barrier.wait(timeout=10)

                return client.post(
                    reverse("sign_in"),
                    {
                        "email": email,
                        "password": "WrongPassword123",
                    },
                ).status_code
            finally:
                connections.close_all()

        # Run each request with its own database connection
        with ThreadPoolExecutor(max_workers=5) as executor:
            results = list(
                executor.map(
                    lambda _: attempt_login(),
                    range(5),
                )
            )

        # All five requests should finish successfully
        self.assertEqual(results, [200] * 5)

        # All failures must be recorded
        attempt = LoginAttempt.objects.get(email=email)

        self.assertEqual(attempt.failed_count, 5)
        self.assertEqual(
            FailedSignIn.objects.filter(email=email).count(),
            5,
        )
        self.assertIsNone(attempt.blocked_until)

        response = self.client.post(
            reverse("sign_in"),
            {"email": email, "password": "TestPassword123!"},
        )
        self.assertRedirects(response, reverse("dashboard"))

    def test_concurrent_failures_are_checked_without_account_lockout(self):
        email = "last-attempt@example.com"
        for _ in range(4):
            self.client.post(reverse("sign_in"), {"email": email, "password": "wrong"})
        barrier = Barrier(2)

        def attempt_login():
            close_old_connections()
            try:
                barrier.wait(timeout=10)
                return Client(raise_request_exception=False).post(reverse("sign_in"), {
                    "email": email, "password": "wrong",
                }).content.decode()
            finally:
                connections.close_all()

        second_password_check = Event()
        def check_password(*args, **kwargs):
            if authenticate.call_count == 1:
                second_password_check.wait(timeout=1)
            else:
                second_password_check.set()
            return None

        with patch("accounts.lockout.authenticate", side_effect=check_password) as authenticate:
            with ThreadPoolExecutor(max_workers=2) as executor:
                results = list(executor.map(lambda _: attempt_login(), range(2)))
        self.assertEqual(authenticate.call_count, 2)
        self.assertFalse(any("Too many attempts" in result for result in results))
        self.assertEqual(FailedSignIn.objects.filter(email=email).count(), 6)
        self.assertIsNone(LoginAttempt.objects.get(email=email).blocked_until)

    @skipUnless(connection.vendor == "postgresql", "Requires PostgreSQL row locks")
    def test_cleanup_waits_for_signin_without_deleting_its_active_record(self):
        from django.db.models.query import QuerySet

        SignInBudget.objects.create(pk=1, resets_at=timezone.now() + timedelta(minutes=1))
        email = "cleanup-race@example.com"
        old = timezone.now() - timedelta(minutes=30)
        LoginAttempt.objects.create(email=email, failed_count=1, first_failed_at=old)
        FailedSignIn.objects.create(email=email, created_at=old)
        authenticating = Event()
        cleanup_deleting_parent = Event()
        original_delete = QuerySet.delete

        def authenticate_while_cleanup_starts(*args, **kwargs):
            authenticating.set()
            self.assertTrue(cleanup_deleting_parent.wait(timeout=10))
            return None

        def observe_delete(queryset):
            if queryset.model is LoginAttempt:
                cleanup_deleting_parent.set()
            return original_delete(queryset)

        def sign_in():
            close_old_connections()
            try:
                return Client().post(reverse("sign_in"), {
                    "email": email, "password": "wrong",
                }).status_code
            finally:
                connections.close_all()

        def cleanup():
            close_old_connections()
            try:
                self.assertTrue(authenticating.wait(timeout=10))
                cleanup_stale_attempts()
            finally:
                connections.close_all()

        with patch("accounts.lockout.authenticate", side_effect=authenticate_while_cleanup_starts), patch.object(QuerySet, "delete", observe_delete):
            with ThreadPoolExecutor(max_workers=2) as executor:
                login_result = executor.submit(sign_in)
                cleanup_result = executor.submit(cleanup)
                self.assertEqual(login_result.result(timeout=15), 200)
                cleanup_result.result(timeout=15)
        self.assertEqual(LoginAttempt.objects.get(email=email).failed_count, 1)
        self.assertEqual(FailedSignIn.objects.filter(email=email).count(), 1)

    def test_concurrent_distinct_emails_cannot_exceed_shared_budget(self):
        SignInBudget.objects.create(
            pk=1, requests=99, resets_at=timezone.now() + timedelta(minutes=1),
        )
        barrier = Barrier(2)

        def attempt_login(index):
            close_old_connections()
            try:
                barrier.wait(timeout=10)
                return Client().post(reverse("sign_in"), {
                    "email": f"budget-{index}@example.com", "password": "wrong",
                }).status_code
            finally:
                connections.close_all()

        with patch("accounts.lockout.authenticate", return_value=None) as authenticate:
            with ThreadPoolExecutor(max_workers=2) as executor:
                results = list(executor.map(attempt_login, range(2)))
        self.assertEqual(sorted(results), [200, 429])
        self.assertEqual(authenticate.call_count, 1)
        self.assertEqual(LoginAttempt.objects.count(), 1)
        self.assertEqual(SignInBudget.objects.get(pk=1).requests, 100)

    def test_concurrent_requests_cannot_exceed_one_sources_allowance(self):
        with patch("accounts.lockout.authenticate", return_value=None):
            for index in range(9):
                self.client.post(reverse("sign_in"), {
                    "email": f"source-seed-{index}@example.com", "password": "wrong",
                }, REMOTE_ADDR="192.0.2.1")
        barrier = Barrier(2)

        def attempt_login(index):
            close_old_connections()
            try:
                barrier.wait(timeout=10)
                return Client().post(reverse("sign_in"), {
                    "email": f"source-race-{index}@example.com", "password": "wrong",
                }, REMOTE_ADDR="192.0.2.1").status_code
            finally:
                connections.close_all()

        with patch("accounts.lockout.authenticate", return_value=None) as authenticate:
            with ThreadPoolExecutor(max_workers=2) as executor:
                results = list(executor.map(attempt_login, range(2)))
        self.assertEqual(sorted(results), [200, 429])
        self.assertEqual(authenticate.call_count, 1)
        budget = SignInBudget.objects.get(pk=1)
        self.assertEqual(budget.requests, 10)
        self.assertEqual(list(budget.sources.values()), [10])
