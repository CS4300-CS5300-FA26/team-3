# Implementation record

Use this shared record for PR review, sprint reports, and demo preparation. Add
newest entries first, one per logical commit or PR; group related small changes.
Explain the combined result, regardless of who wrote it. AI attribution belongs
in the README's AI usage log. Link to source and existing specifications instead
of copying them. Do not reconstruct undocumented historical decisions.

## Entry format

Use a dated heading and a few short bullets: issue/PR reference, what changed
and why, and important behavior limits. Link to source or acceptance scenarios.
Keep validation results and execution history out of this record.

## Changes

### 2026-12-07 — Trust visitor IPs and add browser security headers

- [#98](https://github.com/CS4300-CS5300-FA26/team-3/issues/98) (F3): accept
  Cloudflare visitor IPs through the authenticated [Lambda origin](../src/lambda_entry.py).
  Native IPv6 visitors share a source limit within each /64.
  [Signup and recovery](../features/account_request_limits.feature) keep the entered
  email and show a retry message at the source limit. Recovery also has a site-wide limit.
- [#99](https://github.com/CS4300-CS5300-FA26/team-3/issues/99) (F5): add HSTS
  and nonce-based CSP in Lambda. See the [Cloudflare rollout](DEPLOYMENT.md#cloudflare-and-browser-security).

### 2026-12-07 — Improve log-redaction performance

- Security finding F7 (PR pending). Updated the
  [log-redaction filter](../src/accounts/logging.py) to prevent repeated
  regular expression matching within character sequences, reducing the
  risk of excessive CPU consumption from unauthenticated requests.
  Preserved verification and password-reset token redaction without
  introducing new dependencies. See
  [regression tests](../tests/test_verification_logging.py).

### 2026-12-06 — Remove public production Django admin routes

- [#96](https://github.com/CS4300-CS5300-FA26/team-3/issues/96), security finding F1;
  [PR #102](https://github.com/CS4300-CS5300-FA26/team-3/pull/102). The
  [Lambda entry point](../src/lambda_entry.py) disables the Django admin route
  before the [URL configuration](../src/budgetwise/urls.py) loads. Production
  requests to the admin login and other admin pages return 404; local development
  keeps the admin route. Normal student sign-in keeps its existing protections.
  See [regression tests](../tests/test_lambda.py) and
  [acceptance scenarios](../features/admin_routes.feature).

### 2026-12-01 — Limit repeating expenses and reminder emails

- [#95](https://github.com/CS4300-CS5300-FA26/team-3/issues/95), security finding F6.
  Each student can have up to 25 repeating
  expenses, so one account cannot flood the shared email service. New expenses
  and edits that add a schedule use the same
  [check](../src/transactions/schedule_limits.py), which locks the student so
  simultaneous saves cannot pass the limit. Past-due schedules count. Students
  already over it can still edit, stop or delete their schedules.
- Each run of the [daily check](../src/transactions/management/commands/send_fixed_expense_reminders.py)
  tries at most 25 emails per student, soonest due first, and reports how many it
  held. Failed sends count. Held reminders can go out in a later run until their
  due date passes. A manual rerun starts a new count, and there is no limit
  across all students. [Acceptance scenarios](../features/reminder_limits.feature).

### 2026-12-01 — Reject input that caused server errors

- [#94](https://github.com/CS4300-CS5300-FA26/team-3/issues/94), security finding F4;
  [PR #101](https://github.com/CS4300-CS5300-FA26/team-3/pull/101). Income dates,
  expense dates and next due dates must be on or before December 31, 2100. Dates
  near year 9999 overflowed the 30-day reminder window or the next due date,
  which returned a 500 error.
  The limit is checked in the [forms](../src/transactions/views.py), so existing
  transactions are unchanged; one with a later date needs an allowed date before
  an edit can be saved. A payment that would move a schedule past December 31,
  2100 is saved, and the schedule keeps its due date.
- PostgreSQL rejects NUL bytes in text. The [dashboard](../src/accounts/dashboard.py)
  ignores a category filter that contains one. [Middleware](../src/accounts/middleware.py)
  ignores a session cookie that contains one, so the visitor is treated as signed out.
  [Acceptance scenarios](../features/input_limits.feature).

### 2026-11-17 — Add Dependabot dependency scans

- [PR #85](https://github.com/CS4300-CS5300-FA26/team-3/pull/85). [Dependabot](../.github/dependabot.yml) checks the pip
  requirements and pinned GitHub Actions weekly and opens update PRs, grouping
  minor and patch updates. The CI pip-audit check still blocks known
  vulnerabilities. Dependabot alerts and security updates are repository
  settings, not part of this file. The Luna review skips Dependabot PRs because
  they cannot use the OpenAI secret.

### 2026-11-17 — Spending and receipt integration (local, PR pending)

- **#74, #9:** Moved explanations into selected-month spending details, independent
  of history filters. Reused category totals for the dialog and fallback; added
  cancellation, retry feedback, bounded request admission and stricter amount validation.
  Added Type/category/date filters inside the transaction card and removed its extra
  filtered totals. “Explain my spending” opens details and generates the summary
  in one action, with loading feedback and retry on failure.
  See [details](../src/transactions/templates/transactions/spending_details.html)
  and [scenarios](../features/monthly_details.feature).
- **#9 / [PR #88](https://github.com/CS4300-CS5300-FA26/team-3/pull/88):** Incorporate
  Calvin’s handling of provider reasoning items and comma punctuation. Preserve
  safe invalid-UTF-8 handling and the income-only guard; reject swapped category
  amounts and partial money matches.
- **PR84 feedback:** Keep monetary amounts on one line at phone widths, use Mountain
  time for calendar dates, and offer sign-in when a transaction dialog session expires.
- **#24 / [PR #81](https://github.com/CS4300-CS5300-FA26/team-3/pull/81):** Incorporate
  Jack’s OpenAI receipt service and actual-image validation from `1deeb07` into the
  shared expense form. Review or edit the detected amount before saving; keep
  manual entry, cancellation and late-response protection. Accept JPEG/MPO images
  and load local `.env` settings without overriding exported variables. Limit upload size,
  decoded pixels and request volume; distinguish unreadable totals from outages.
  [Receipt scenarios](../features/receipt_scanning.feature).
- **Limits:** Requires accounts migration 0010 and transactions migration 0011.
  The merged receipt (#81) and reminder-email (#79) features are included. External service configuration and live
  verification remain delivery steps.

### 2026-11-16 — Explore monthly spending from the dashboard

- [#74](https://github.com/CS4300-CS5300-FA26/team-3/issues/74); [PR #84](https://github.com/CS4300-CS5300-FA26/team-3/pull/84).
  Group monthly income, expenses and remaining budget above ranked category
  spending and a cumulative daily chart. [Dashboard calculations](../src/accounts/dashboard.py)
  use exact Decimal amounts and distinguish chart cutoffs from future-dated totals.
  Align dashboard controls and use compact desktop transaction columns, with
  stacked date/category details on phones.
- Keep kind, category and day drill-downs in the URL with removable criteria.
  Chart actions select their own month; independent history presets remain labeled.
  Reuse the existing transaction dialogs and reminder behavior. Receipt scanning,
  spending explanations and the enhanced details dialog remain later integration work.
  [Acceptance scenarios](../features/dashboard_exploration.feature).

### 2026-11-16 — Manage transactions from the dashboard

- [#74](https://github.com/CS4300-CS5300-FA26/team-3/issues/74); [PR #83](https://github.com/CS4300-CS5300-FA26/team-3/pull/83).
  Open add/edit forms in a centered responsive dialog and use transaction
  descriptions as editor links. Delete is confirmed inside the editor flow.
  Existing [routes and forms](../src/transactions/views.py) serve both dialog
  and fallback pages, preserving recurrence, notices and payment matching.
  [Acceptance scenarios](../features/transaction_dialogs.feature).
- Preserve selected month/history and scroll after successful changes; retain
  invalid drafts, guard dismissal and overlapping saves, and never replay an
  uncertain request. New entries default to today's date. Receipt scanning and
  the chart redesign remain separate increments.

### 2026-11-15 — Explain spending from aggregated category totals

- [#9](https://github.com/CS4300-CS5300-FA26/team-3/issues/9), [PR #78](https://github.com/CS4300-CS5300-FA26/team-3/pull/78): add the D9 dashboard action for selected-period spending summaries. The request
  sends only category totals and transaction counts to the configured OpenAI
  Responses API; descriptions, other students' data, demo rows, and out-of-period
  transactions are excluded. [Summary service](../src/accounts/spending_summary.py)
  and [dashboard tests](../tests/test_transaction_period_filter.py) cover the
  activity threshold, response validation, and provider failures.

### 2026-11-14 — Email upcoming fixed expense reminders

- [#28](https://github.com/CS4300-CS5300-FA26/team-3/issues/28); [PR #79](https://github.com/CS4300-CS5300-FA26/team-3/pull/79).
  The private [daily check](../src/transactions/management/commands/send_fixed_expense_reminders.py)
  emails active students about fixed daily, weekly, or monthly expenses inside
  their saved notice window, including a missed first day. It skips demo
  entries, missing addresses, and overdue expenses; no text is sent.
  [Email scenarios](../features/fixed_expense_reminders.feature).
- A successful due-date email is recorded on the schedule so a repeated check
  does not resend it; a later due date can receive a new email. Individual mail
  failures remain retryable and make the check fail after other schedules are
  processed. The [scheduled workflow](../.github/workflows/fixed-expense-reminders.yml)
  invokes the live Lambda alias through a private event, not an HTTP route.

### 2026-11-14 — Choose when fixed expense reminders appear

- [#28](https://github.com/CS4300-CS5300-FA26/team-3/issues/28); [PR #77](https://github.com/CS4300-CS5300-FA26/team-3/pull/77).
  The original fixed three-day notice was too restrictive for planning ahead.
  A fixed expense schedule still defaults to three days, but the student can
  choose 1–30 days on the [expense form](../src/transactions/views.py). The
  30-day ceiling keeps the reminder window bounded while allowing more time
  to prepare.
  The [dashboard](../src/accounts/views.py) and automatic payment matching use
  that saved notice. Daily and weekly recurrence now work alongside monthly;
  matching payments advance the next due date by one day, one week, or one month.
  See the [notice](../features/fixed_expense_notice.feature) and
  [frequency](../features/fixed_expense_frequency.feature) scenarios.
- Matching still requires one unambiguous schedule owned by the student with
  the same amount, category, and description. With daily or weekly recurrence,
  the next occurrence may already be inside its notice window, so another
  reminder can remain visible after payment. Email delivery remains a separate
  D14 change.

### 2026-11-14 — Clear a fixed expense reminder after payment

- [#28](https://github.com/CS4300-CS5300-FA26/team-3/issues/28); [PR #77](https://github.com/CS4300-CS5300-FA26/team-3/pull/77).
  Recording a matching fixed expense through the existing
  [expense form](../src/transactions/views.py) advances one monthly schedule
  to its next due date, clearing the current dashboard reminder. A match needs
  the same student, amount, category, and name (case-insensitive); in this first
  increment, the payment date had to be within three days before the due date
  or on it. There is no direct payment-to-schedule link, so earlier or late
  payments and ambiguous matches leave the schedule unchanged.
  [Focused check](../tests/test_fixed_expense_payment.py).

### 2026-11-14 — Show upcoming fixed expense reminders on the dashboard

- [#28](https://github.com/CS4300-CS5300-FA26/team-3/issues/28); [PR #77](https://github.com/CS4300-CS5300-FA26/team-3/pull/77).
  The [dashboard](../src/accounts/views.py) initially showed a signed-in
  student's monthly fixed expenses due within three days, using the schedule
  added in D13.
  [Focused checks](../tests/test_fixed_expense_reminders.py) cover the reminder
  three days before Rent is due and its absence earlier. Payment clearing and
  daily email delivery belong to separate D14 changes.

### 2026-11-12 — Shared navigation, Account settings and missing pages

- [#74](https://github.com/CS4300-CS5300-FA26/team-3/issues/74); [PR #82](https://github.com/CS4300-CS5300-FA26/team-3/pull/82).
  Reuse the [shared shell](../src/accounts/templates/accounts/base.html) across
  entry pages, show a Dashboard header link only for signed-in visitors away
  from either dashboard URL, keep add actions in dashboard content, and move the safety-threshold
  editor to [Account](../src/accounts/views.py). Account shows a read-only email
  and requests recovery through the existing aggregate and per-email limits.
  Threshold entry uses the same non-stepping decimal text input as income and
  expenses, preventing wheel changes while keeping server-side validation.
  The warning remains on the dashboard; transaction dialogs and charts follow
  in later increments. [Acceptance scenarios](../features/account_settings.feature).
- [#54](https://github.com/CS4300-CS5300-FA26/team-3/issues/54): missing application
  pages return a generic styled 404 for either session state, with sign-in or
  dashboard recovery. Valid private routes still require sign-in. Django admin
  kept its own routing and staff gate at the time; #96 later removed its
  production routes.

### 2026-11-09 — Set a recurrence schedule for a fixed expense

- [#25](https://github.com/CS4300-CS5300-FA26/team-3/issues/25); [PR #76](https://github.com/CS4300-CS5300-FA26/team-3/pull/76).
  Fixed expenses can repeat monthly with a next due date, set when recording or
  editing the expense. The [expense form](../src/transactions/views.py) shows the
  schedule only for Fixed and ignores any schedule sent with a variable expense
  before validating it; database constraints allow only a monthly schedule, only
  on fixed expenses, and always with a due date. The dashboard shows the next due
  date. [Acceptance scenarios](../features/expense_recurrence.feature).
- The new recurrence column keeps a database default, so inserts from the
  previous version during a deploy or after a rollback still succeed.
- `next_due_date` on `Transaction` is the date D14 reminders read. The due date
  does not advance on its own yet; that belongs with D14.

### 2026-11-03 — Complete password recovery from sign-in

- [#23](https://github.com/CS4300-CS5300-FA26/team-3/issues/23): add public
  [recovery pages](../src/accounts/recovery.py) for requesting a reset, setting
  a password, and returning to sign-in. Reuse Django's token-to-session redirect
  and the atomic reset core so saved budgets survive and old sessions expire.
  [Acceptance scenarios](../features/password_recovery.feature) cover the five
  issue requirements.
- Before the per-email service, admit at most 100 requests total and 10 per
  source in a rolling hour, using one bounded database row independent of
  sign-in/signup. The existing five-per-email limit and common confirmation
  remain; synchronous email delivery can still differ in response time.
  
### 2026-11-02 — Strengthen low-balance warning regressions

- [#22](https://github.com/CS4300-CS5300-FA26/team-3/issues/22); PR pending.
  Extend the [focused warning tests](../tests/test_low_balance_warning.py) to
  check selected-month switching, separation between students, and the warning
  after a saved threshold changes. Absence checks now catch any low-balance
  warning text. Application behavior is unchanged.
  
### 2026-10-31 — See spending by category

- [#20](https://github.com/CS4300-CS5300-FA26/team-3/issues/20); PR pending.
  [Spending by category](../src/transactions/views.py) totals the signed-in
  student's expenses per category for a selected month, ranks them highest first,
  and draws each as a horizontal bar scaled to the largest category. Linked from
  the main navigation; [acceptance scenario](../features/spending_by_category.feature).
  Income, demo data and other students' entries are excluded. The page is separate
  from the dashboard so dashboard work for D5, D8 and D15 is unaffected.
  
### 2026-10-31 — Refine the monthly budget summary

- **Reference:** [Issue #21](https://github.com/CS4300-CS5300-FA26/team-3/issues/21).
- Make the month picker update the dashboard automatically and present the
  selected period and remaining budget in a clearer summary card. See the
  [calendar-month scenarios](../features/remaining_budget.feature).

### 2026-10-30 — Complete transaction editing and deletion from the dashboard

- [#19](https://github.com/CS4300-CS5300-FA26/team-3/issues/19); merged through
  [#62](https://github.com/CS4300-CS5300-FA26/team-3/pull/62) (editing),
  [#63](https://github.com/CS4300-CS5300-FA26/team-3/pull/63) (deletion), and
  [#67](https://github.com/CS4300-CS5300-FA26/team-3/pull/67) (dashboard actions
  and acceptance scenarios). [Transaction views](../src/transactions/views.py)
  reuse the recording forms, require the signed-in owner, and exclude demo rows.
- Deletion needs a confirmation POST; cancelling preserves the record. Saved
  changes affect the monthly budget, and successful actions return to the current
  month's dashboard. [Scenarios](../features/transaction_management.feature)
  cover editing, deletion, cancellation, ownership, and dashboard links.

### 2026-10-30 — Warn below the saved safety threshold

- [#22](https://github.com/CS4300-CS5300-FA26/team-3/issues/22);
  merged in [#66](https://github.com/CS4300-CS5300-FA26/team-3/pull/66).
  The [dashboard](../src/accounts/views.py) compares the selected month's
  remaining budget with the signed-in student's saved threshold and shows the
  specified warning only when it is lower. The
  [acceptance scenarios](../features/low_balance_warning.feature) cover the
  warning at $120 and its absence at $310 for a $150 threshold.
- Equality and an unset threshold do not warn. An empty month has zero balance
  and warns when the threshold is positive. The warning stays inline below the
  threshold editor; it does not send notifications or add a new migration.

### 2026-10-29 — Add password-reset email requests and throttling

- [#23](https://github.com/CS4300-CS5300-FA26/team-3/issues/23); pending PR #68.
  [Reset requests](../src/accounts/password_reset_requests.py) admit at most five
  requests per normalized email in a rolling hour, including unknown addresses
  and failed deliveries. Store only a hashed address and bounded timestamps;
  requesting mail does not change passwords, sessions or sign-in lockout.
- Share the [account mail helper](../src/accounts/mail.py) and email style with
  signup. Eligible accounts receive Django's 30-minute reset tokens; all expected
  outcomes return the same confirmation. Synchronous delivery still differs in timing.
  [Service scenarios](../features/password_reset_requests.feature) use a test-only
  route. Public pages follow separately: mail remains disabled until
  `accounts:reset_password` resolves with `uidb64` and `token`. The future
  completion view must call the reset core.
- Extend [application-log redaction](../src/accounts/logging.py) to Django reset
  tokens so request logs do not expose recovery credentials.

### 2026-10-29 — Align linting with Sprint 3

- Follow-up to [#41](https://github.com/CS4300-CS5300-FA26/team-3/issues/41)
  in merged [PR #65](https://github.com/CS4300-CS5300-FA26/team-3/pull/65).
  Use Flake8 as our single linter, as allowed by the Sprint 3 rubric, with console
  reports and the existing [failure scenarios](../features/ci_quality.feature).
  Preserve the focused rule scope in [.flake8](../.flake8) and remove the old
  linter dependency/configuration; intentional bootstrap imports remain allowed.

### 2026-10-29 — Address Sprint 1 CI feedback

- Follow-up to [#41](https://github.com/CS4300-CS5300-FA26/team-3/issues/41);
  merged in [#65](https://github.com/CS4300-CS5300-FA26/team-3/pull/65).
  [CI](../.github/workflows/ci.yml) checks every branch push, retains
  PR checks, and adds lint and dependency auditing to the test job.
  A weekly run and [review cadence](../README.md#tests-and-automated-review) catch
  new advisories; [lint scenarios](../features/ci_quality.feature) cover failures.
- Update certifi to 2026.10.19 for
  [GHSA-6q48-6c7w-9gw2](https://github.com/advisories/GHSA-6q48-6c7w-9gw2).
  Full formatting, type checking, and live service alerts remain outside this change.

### 2026-10-28 — Add the password-reset core

- [#23](https://github.com/CS4300-CS5300-FA26/team-3/issues/23);
  merged in [#64](https://github.com/CS4300-CS5300-FA26/team-3/pull/64).
  [Reset completion](../src/accounts/password_reset.py) uses Django's 30-minute
  tokens and password validation, replaces the password and clears sign-in lockout
  atomically, and invalidates existing sessions and outstanding tokens.
  [Core scenarios](../features/password_reset_core.feature) cover recovery and
  expiry. Email requests and throttling are covered by pending PR #68, recorded
  above; public reset pages follow separately.

### 2026-10-27 — Store and set safety thresholds

- [#22](https://github.com/CS4300-CS5300-FA26/team-3/issues/22);
  merged in [#61](https://github.com/CS4300-CS5300-FA26/team-3/pull/61).
  Add an optional [per-student threshold](../src/accounts/models.py) stored in
  exact cents with a nonnegative database constraint. The
  [dashboard](../src/accounts/templates/accounts/dashboard.html) shows the saved
  amount or “Not set” below the monthly balance and lets the signed-in student
  set or change it. [Saving](../src/accounts/views.py) handles competing
  first-time requests without creating a second row. Low-balance warnings
  were subsequently added in #66, recorded above.

### 2026-10-22 — Show account form submission progress

- [#10](https://github.com/CS4300-CS5300-FA26/team-3/issues/10) and
  [#11](https://github.com/CS4300-CS5300-FA26/team-3/issues/11);
  merged in [#59](https://github.com/CS4300-CS5300-FA26/team-3/pull/59).
  [Account forms](../src/accounts/templates/accounts/base.html) show progress and
  prevent repeat submissions while waiting. Restore controls on browser Back;
  [email failures](../features/signup.feature) leave signup ready to retry.
  Email sending still completes before the confirmation redirect.

### 2026-10-22 — Identify the deployment health probe

- Deployment follow-up, merged in
  [#58](https://github.com/CS4300-CS5300-FA26/team-3/pull/58). Give the public health probe a BudgetWise
  user agent so Cloudflare does not reject Python's default client signature.
  Report the actual failing HTTP status and retain automatic rollback.

### 2026-10-22 — Match dashboard styling to the account pages

- **Reference:** [#11](https://github.com/CS4300-CS5300-FA26/team-3/issues/11)
  and [#21](https://github.com/CS4300-CS5300-FA26/team-3/issues/21);
  merged in [#57](https://github.com/CS4300-CS5300-FA26/team-3/pull/57).
- Reuse the shared account layout and navigation on the dashboard. Style the
  month summary and transaction list for desktop and narrow screens, removing
  the duplicate navigation and sign-out form.

### 2026-10-22 — Complete signup and connect account navigation

- **Reference:** [#10](https://github.com/CS4300-CS5300-FA26/team-3/issues/10),
  integrated with [#11](https://github.com/CS4300-CS5300-FA26/team-3/issues/11);
  [PR #55](https://github.com/CS4300-CS5300-FA26/team-3/pull/55).
- Add [email-only signup](../src/accounts/signup.py), 24-hour single-use verification,
  password setup, and existing-account notices with identical public confirmations.
  Shared database limits bound email delivery; application logs redact tokens.
- Connect signup, sign-in, dashboard, income, expense, and POST sign-out through
  shared navigation. Require sign-in for application URLs except signup and keep
  Django admin login separate. Use the private dashboard provided by D2 (#53).
  See the [signup journey](../features/signup.feature).
- Merge the independent signup and sign-in migrations without rewriting their history.
  Real mail requires configured Resend credentials. The deployment candidate probe
  checks the public sign-in page because the homepage now redirects anonymous users.

### 2026-10-22 — Complete sign-in and the personal budget dashboard

- **Reference:** [PR #53](https://github.com/CS4300-CS5300-FA26/team-3/pull/53),
  [#11](https://github.com/CS4300-CS5300-FA26/team-3/issues/11), and
  [#21](https://github.com/CS4300-CS5300-FA26/team-3/issues/21).
- Add email sign-in, POST sign-out, and a 15-minute lockout after five failures.
  Serialize sign-in decisions; allow 10 attempts per source IP and 100 overall
  per minute using expiring hashed counters in one shared row. Shared networks
  share their source allowance. Prune expired records on the first sign-in each minute.
- Serve the user's monthly transactions and remaining budget at `/` and
  `/dashboard/`, with private cache headers. Remove `/demo/`; retained synthetic
  rows stay excluded. Connect income, expense, and sign-out.
- Exercise real user-owned data in the [D6 scenarios](../features/remaining_budget.feature)
  and enable the income/expense success scenarios. See the
  [sign-in scenarios](../features/sign_in_lockout.feature) and
  [lockout implementation](../src/accounts/lockout.py).
- Probe the public sign-in page before deployment promotion, since anonymous
  requests to `/` now redirect.

### 2026-10-21 — Assign new transactions to students

- **Reference:** [Issue #12](https://github.com/CS4300-CS5300-FA26/team-3/issues/12) and [Issue #18](https://github.com/CS4300-CS5300-FA26/team-3/issues/18); [PR #52](https://github.com/CS4300-CS5300-FA26/team-3/pull/52).
- The [income and expense save paths](../src/transactions/views.py) now assign the signed-in student to each new transaction before saving it. The [income](../tests/test_transaction_view.py) and [expense](../tests/test_expense_view.py) view tests check that ownership.
- Existing and demo transactions may have no owner; the D2 dashboard excludes them.

### 2026-10-21 — Income/expense success scenarios and shared Behave steps

- **Reference:** [#12](https://github.com/CS4300-CS5300-FA26/team-3/issues/12) and
  [#18](https://github.com/CS4300-CS5300-FA26/team-3/issues/18); [PR #51](https://github.com/CS4300-CS5300-FA26/team-3/pull/51).
- Add "Paycheck is recorded" and "Fixed expense is recorded", worded as in the
  issues, to the [income](../features/record_income.feature) and
  [expense](../features/record_expense.feature) features, with steps that check
  the dashboard list and remaining budget for the new entry.
- Move the sign-in setup and shared checks into
  [common_steps.py](../features/steps/common_steps.py), so the income and expense
  steps no longer import each other. All four scenarios now start with the issues'
  wording, `Given I am signed in`.
- Both scenarios are enabled against the private dashboard added in #53.

### 2026-10-19 — Record an expense (D-4)

- **Reference:** [Issue #18](https://github.com/CS4300-CS5300-FA26/team-3/issues/18);
  merged in [PR #50](https://github.com/CS4300-CS5300-FA26/team-3/pull/50).
- Add a signed-in-only [expense page](../src/transactions/templates/transactions/record_expense.html)
  at `/expense/` with amount, date, description, a required category (Housing,
  Food, Books, Transportation, or Other), and a Fixed/Variable choice, so rent
  can be told apart from coffee. Descriptions made only of invisible characters,
  such as a zero-width space, are rejected. See the [acceptance scenario](../features/record_expense.feature).
- Student ownership and dashboard integration were added in the entries above.

### 2026-10-19 — Calendar month budget summary

- **Reference:** [Issue #21](https://github.com/CS4300-CS5300-FA26/team-3/issues/21); [PR #48](https://github.com/CS4300-CS5300-FA26/team-3/pull/48).
- Add a month selector and exact income-minus-expenses total to the
  initial demo dashboard, with current-month fallback and
  an empty-period message. See the [acceptance scenarios](../features/remaining_budget.feature).
- Add a repeatable [demo command](../src/transactions/management/commands/seed_demo_transactions.py)
  for January 2027 examples, preserving existing records.
- The later D2 integration applies this behavior to user-owned transactions.

### 2026-10-18 — Shared account foundation

- **Reference:** [Issue #10](https://github.com/CS4300-CS5300-FA26/team-3/issues/10).
- Add [shared identity helpers](../src/accounts/identity.py) for canonical email and
  ordinary Django user creation after mailbox verification, supported by
  [foundation scenarios](../features/account_identity.feature).
- Enforce nonempty email uniqueness in the database across usernames, ignoring
  ASCII case, surrounding spaces, and a trailing domain dot. Store international
  domains as punycode;
  direct database writes must use printable ASCII. Empty emails remain allowed.
- Callers must verify mailbox ownership before creating an account.

### 2026-10-17 — Record income regression coverage and page feedback

- **Reference:** [Issue #12](https://github.com/CS4300-CS5300-FA26/team-3/issues/12);
  merged in [PR #47](https://github.com/CS4300-CS5300-FA26/team-3/pull/47), following #44.
- Add [view regression tests](../tests/test_transaction_view.py) for access, CSRF,
  negative amounts, and posted field overrides, plus a [Behave scenario](../features/record_income.feature)
  for the non-positive amount criterion.
- Show source errors and save confirmation on the [income page](../src/transactions/templates/transactions/record_income.html),
  with clearer styling and a BudgetWise home link.
- Student ownership and dashboard integration were added in the entries above.

### 2026-10-17 — Fix unexpected AI-review skips

- **Reference:** [#41](https://github.com/CS4300-CS5300-FA26/team-3/issues/41),
  prompted by #44; merged in [#45](https://github.com/CS4300-CS5300-FA26/team-3/pull/45).
- Check author/repository eligibility in the [review script](../.github/scripts/ai_review.py)
  using current GitHub metadata; report failures in the Actions summary. Drafts
  still skip normally. [#46](https://github.com/CS4300-CS5300-FA26/team-3/pull/46)
  subsequently added comment permissions, safe failure diagnostics, and the
  repository-permission check now used for reviewer eligibility.

### 2026-10-12 — Luna PR review and CI coverage

- **Reference:** [Issue #41](https://github.com/CS4300-CS5300-FA26/team-3/issues/41),
  Sprint 1; merged in [PR #42](https://github.com/CS4300-CS5300-FA26/team-3/pull/42).
- **Changes:** Luna reviews PR patches and referenced issue criteria using trusted
  base-branch code. CI runs Django and Behave tests, reports coverage, and enforces
  80% line coverage. See the [review script](../.github/scripts/ai_review.py),
  [CI workflow](../.github/workflows/ci.yml), and [scenarios](../features/ai_review.feature).
- **Limits:** The workflow is on `main`; review execution still requires its
  configured API secret and an eligible PR event. Feedback is advisory and
  limited to patches and linked issues.

### 2026-10-08 — Sprint 1 development guidance

- **Reference / requirement:** Commit
  [fa13615](https://github.com/CS4300-CS5300-FA26/team-3/commit/fa13615);
  requested team-wide guidance for
  simple, explainable code, SOLID, TDD, coverage, and consolidated explanations.
- **Result and design:** [AGENTS.md](../AGENTS.md) routes agents to relevant files
  and defines RED–GREEN–REFACTOR, practical SOLID boundaries, coverage reporting,
  and teammate walkthroughs. This record holds unified implementation explanations;
  README retains AI attribution. Existing tagged-demo review guidance is condensed.
- **Limits:** These instructions do not establish teammate understanding or change
  application behavior. Coverage tooling and the CI gate were added separately
  in #42; this entry records the original guidance change.
