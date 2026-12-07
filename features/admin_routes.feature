@issue_96
Feature: Remove the public Django admin login in production
  Staff sign-in must not bypass the application's sign-in protections.

  Scenario: Public admin login is unavailable in production
    Given BudgetWise is running with production settings
    When an anonymous visitor requests "/admin/login/"
    Then the route returns 404
    And no admin login form is served

  Scenario: Other admin routes are unavailable in production
    Given BudgetWise is running with production settings
    When a signed-in student requests "/admin/"
    Then the route returns 404

  Scenario: Normal sign-in remains protected
    Given BudgetWise is running with production settings
    When a student signs in through "/sign-in/"
    Then the existing rate limits and lockout still apply

  Scenario: Development admin remains available
    Given BudgetWise is running with local development settings
    When a developer requests "/admin/login/"
    Then the local admin route remains available
