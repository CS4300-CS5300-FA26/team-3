@issue_95
Feature: Limit repeating expenses and reminder emails
  One student cannot use up the email service that every student shares.

  Background:
    Given I am signed in

  Scenario: A new repeating expense past the limit is rejected
    Given I already have 25 repeating expenses
    When I try to add another repeating expense
    Then I see "You can have up to 25 repeating expenses."
    And I have 25 repeating expenses

  Scenario: An edit cannot add a schedule past the limit
    Given I already have 25 repeating expenses
    And I have an expense that does not repeat
    When I try to make that expense repeat
    Then I see "You can have up to 25 repeating expenses."
    And I have 25 repeating expenses

  Scenario: Stopping a repeating expense makes room for another
    Given I already have 25 repeating expenses
    When I stop one of them from repeating
    And I try to add another repeating expense
    Then the repeating expense is saved
    And I have 25 repeating expenses

  Scenario: The daily check limits emails for schedules saved before the limit
    Given I already have 27 repeating expenses
    And today is 2026-10-29 for fixed expense reminders
    When the daily fixed expense reminder check runs
    Then I receive 25 reminder emails
