@issue_98
Feature: Account request limits give clear feedback

  Scenario Outline: A visitor who runs out of requests can retry later
    Given BudgetWise accepts public account requests
    When a signed-out visitor submits 11 "<action>" requests from one address
    Then their last account request says to try again later
    And the form keeps the submitted email address
    And another address can still submit the same account request

    Examples:
      | action                   |
      | accounts:signup          |
      | accounts:forgot_password |
