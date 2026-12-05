@issue_94
Feature: Reject transaction input that would cause an error
  Out-of-range dates, filters and cookies must not cause a server error.

  Background:
    Given I am signed in

  Scenario: A fixed expense dated near the last supported date is rejected
    When I try to save a fixed expense dated 9999-12-31
    Then I see "Enter a date on or before December 31, 2100."
    And no entry is created

  Scenario Outline: A payment cannot move a schedule past the last supported date
    Given I have a <frequency> fixed expense due on <due>
    When I try to save its payment dated 9999-12-01
    Then I see "Enter a date on or before December 31, 2100."
    And its next due date is <due>

    Examples:
      | frequency | due        |
      | daily     | 9999-12-31 |
      | weekly    | 9999-12-25 |
      | monthly   | 9999-12-01 |

  Scenario: A payment on the last supported date keeps its schedule's due date
    Given I have a monthly fixed expense due on 2100-12-31
    When I try to save its payment dated 2100-12-31
    Then the payment is saved
    And its next due date is 2100-12-31

  Scenario: A category filter with a NUL byte is ignored
    When I filter the dashboard by a category containing a NUL byte
    Then the dashboard loads without a category filter

  Scenario: A session cookie with a NUL byte is ignored
    When I open the dashboard with a session cookie containing a NUL byte
    Then I am asked to sign in
    And the NUL byte does not reach the database
