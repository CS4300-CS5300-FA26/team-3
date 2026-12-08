@issue_11
Feature: Student sign in and sign out
  As a returning student
  I want to sign in
  So that I see my own budget and nobody else's

  Scenario: Signing in shows my saved data
    Given I have an account with 3 saved transactions
    When I sign in with the correct email and password
    Then I see my dashboard
    And my 3 transactions are listed

  Scenario: Wrong password is refused
    Given I have an account with email "student@uccs.edu"
    When I sign in with "student@uccs.edu" and an incorrect password
    Then I see "Email or password is incorrect"
    And I remain on the sign-in screen

  Scenario: An unknown email gets the same message
    Given no account exists for "nobody@uccs.edu"
    When I sign in with "nobody@uccs.edu" and any password
    Then I see "Email or password is incorrect"
    And I see a "Create account" link
    And I remain on the sign-in screen

  Scenario: Signing out ends the session
    Given I am signed in
    When I select Sign out
    Then I am returned to the sign-in screen
    And my dashboard is not reachable without signing in again

  Scenario: Repeated failed attempts from one source are limited
    Given an attacker has made 10 failed sign-in attempts for "student@uccs.edu" from source "192.0.2.10"
    When the attacker submits another wrong password from source "192.0.2.10"
    Then further attempts from that source are limited

  Scenario: Malformed email attempts are also limited
    Given an attacker has made 10 malformed sign-in attempts from source "192.0.2.10"
    When the attacker submits another malformed email from source "192.0.2.10"
    Then further attempts from that source are limited

  Scenario: The student can still sign in from another source
    Given an attacker has made 10 failed sign-in attempts for "student@uccs.edu" from source "192.0.2.10"
    When the student submits the correct password from source "192.0.2.20"
    Then the student can sign in

  Scenario: Unknown accounts are not disclosed
    Given a student account exists for "student@uccs.edu"
    When wrong credentials are submitted for "student@uccs.edu" and unknown email "nobody@uccs.edu"
    Then the sign-in responses do not reveal which email has an account
