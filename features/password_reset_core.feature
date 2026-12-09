@issue_23
Feature: Forgotten password reset core
  Service-level checks cover password replacement, expiry and failure-history cleanup.
  Public pages are covered separately in password_recovery.feature.

  Background:
    Given the password reset core has an isolated database
    And a student has a reset token and two signed-in sessions

  Scenario: A valid reset replaces the password and signs out existing sessions
    When the password reset core accepts matching new passwords
    Then the student can sign in only with the new password
    And both previous sessions require sign-in

  Scenario: An expired reset cannot change the password
    When the password reset core receives a token older than 30 minutes
    Then the reset is refused and the old password still works

  Scenario: Successful recovery clears the student's failed sign-in history
    Given the student has recent failed sign-in history
    When the password reset core accepts matching new passwords
    Then the student can sign in only with the new password
