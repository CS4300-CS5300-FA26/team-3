@issue_100
Feature: Safe log redaction (F7)

  Scenario: Sensitive values are still redacted
    Given a log message contains a supported token format
    When the message is prepared for logging
    Then the token value is hidden

  Scenario: Long nonmatching text is handled promptly
    Given a log message contains a long value with no token
    When the message is prepared for logging
    Then redaction completes within a bounded time

  Scenario: Invalid requests remain cheap to log
    Given an anonymous request uses a long invalid path
    When the app logs the resulting 404
    Then logging does not cause excessive processing or a server error