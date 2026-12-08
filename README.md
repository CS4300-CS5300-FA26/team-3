# Team 3 - BudgetWise

CS 4300/5300 Fall 2026 — Team 3 group project

> A student-focused budgeting app that helps UCCS students track money in and out, understand what remains, and make more informed spending decisions.

Public URL: https://budget-wise.dev/

Team Members:

- Fabian Perez Muñoz
- Chase Ripley
- Jack Muterspaugh
- Calvin McDearman
- Noah Dumas

## How to run Django Project locally

Use Python 3.13, matching CI. The Django project resides in `src/`. Run these commands from the repository root:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python src/manage.py check
python src/manage.py migrate
python src/manage.py runserver 0.0.0.0:3000
```

`check` validates the Django project, and `migrate` creates or updates local SQLite tables. The development server uses port 3000 for DevEdu; open `http://localhost:3000/` for a local setup. Stop it with `Ctrl+C`. The root page requires sign-in and displays the current student's transactions and monthly remaining budget.

Calendar dates use Mountain time (`America/Denver`), including daylight saving time.

`manage.py` loads local settings from a repository-root `.env` file without
overriding exported environment variables. Keep this file out of Git.

To enable AI spending observations locally, set `OPENAI_API_KEY` before starting
the server. The optional `OPENAI_SPENDING_SUMMARY_MODEL` selects the model and
defaults to `gpt-6-luna`. Without a key, the dashboard keeps working and shows a
temporary-unavailable message when a summary is requested.

Receipt scanning uses the same server-side `OPENAI_API_KEY`. Optional
`OPENAI_RECEIPT_MODEL` defaults to `gpt-6-luna`, independently of the summary
model. In Add expense or Edit expense, choose **Scan receipt**, review the detected
amount, and save normally. A scan never saves an expense or replaces a nonempty
amount without confirmation. JPEG, PNG and WebP images up to 4 MB and 20 million
pixels are accepted. Unreadable receipts leave manual entry available.

Both AI features allow five requests per student and 100 overall per rolling
hour, with separate budgets; failed provider requests count too. Run migrations
before using the new admission tables. Automated tests mock both providers and
send no real email.

Development always accepts `localhost`, `127.0.0.1`, and `[::1]`. Set
`DJANGO_DEVELOPMENT_HOSTS` only if you access the server through another hostname,
using that hostname without a scheme, port, or path (or a comma-separated list).
For example, `export DJANGO_DEVELOPMENT_HOSTS="preview.example.test"` before
starting the server. No extra setting is needed for `localhost:3000`. The Lambda adapter only accepts `budget-wise.dev`
regardless of this environment variable.

## Tests and automated review

Install test tools with `python -m pip install -r requirements-dev.txt`.
Run `python src/manage.py test tests src` and `python -m behave` locally.
CI runs on every branch push and PR into `main`, without cancelling earlier
pushes. It requires 80% line coverage and saves coverage reports as artifacts.
The same `test` job runs `python -m flake8 . --count --statistics`
for Python errors and basic style, plus `python -m pip_audit --strict -r requirements-dev.txt` for
known vulnerabilities in runtime/development dependencies and their transitive
dependencies. Audit failures block the check; JSON reports are retained for 14
days. Flake8 reports violations, counts, and statistics in the CI console to meet
the Sprint 3 linting requirement. Rules live in [.flake8](.flake8); full formatting
and type checking are not enforced.

CI also runs each Monday at 14:17 UTC to catch new dependency advisories. Chase
owns the weekly review using the Actions results and existing GitHub failure
notifications. Triage failures before merging: review the advisory, update the
smallest affected pin, and rerun CI. Any proposed temporary exception needs an
issue recording the advisory ID, reason, owner, and expiry before changing the
audit command; no exceptions are currently configured.

Dependabot ([.github/dependabot.yml](.github/dependabot.yml)) checks the pip
requirements and the pinned GitHub Actions each Monday and opens update PRs,
grouping routine minor and patch updates. Vulnerability alerts and security
updates are turned on in the repository settings, and alerts are listed under
the Security tab. Dependabot PRs run the same CI checks, skip the Luna review,
and need the same approval before merging. Use `@dependabot rebase` to update
a Dependabot PR that is behind `main`.

The certifi update and its advisory are recorded in the
[changelog](docs/CHANGELOG.md#2026-10-29--address-sprint-1-ci-feedback).
Use the latest audit artifact for current results; dependency counts and findings
can change as the environment and advisories change.

Luna reviews team PRs using the `OPENAI_API_KEY` GitHub secret. Reference issues
in the PR description (for example, `Related: #12`) to include their Gherkin
criteria.
Drafts skip normally. Other review failures appear in the Actions summary;
current author/repository eligibility is checked using GitHub metadata.

## Source layout

- `src/budgetwise/`: Django project settings and URLs.
- `src/budgetwise/db/aurora/`: PostgreSQL connection with AWS IAM authentication.
- `src/accounts/`: identity, signup/shared mail, sign-in/lockout, password recovery,
  and the private dashboard with safety thresholds and warnings.
- `src/transactions/`: transaction model, recording/editing/deletion views and
  templates, migrations, and admin registration.
- `tests/`: account, transaction, CI, database connection, Lambda, and deployment tests.
- `features/`: executable Behave acceptance scenarios and their steps.
- `.github/`: CI, AI-review, deployment workflows, and supporting scripts.

## Architecture decisions

Request flow: `Browser → API Gateway → Lambda → Django → Aurora PostgreSQL`

| Choice | Reason |
| --- | --- |
| Django views, templates, and ORM | Keep pages, application logic, and database models in one project that the team can develop together. |
| API Gateway and AWS Lambda | Receive HTTPS requests and run Django without maintaining an application server. Mangum translates requests for Django. |
| Aurora PostgreSQL | Keep deployed data independent of Lambda releases. IAM provides temporary database authentication; separate app and migration users limit who can change the schema. |
| SQLite locally; temporary PostgreSQL in CI | Let teammates develop without AWS accounts and test PostgreSQL compatibility without using Aurora credits. These databases do not share data. |
| Cloudflare DNS and Resend | Cloudflare manages our domain. Django sends signup email through Resend SMTP. |
| GitHub Actions | Test pull requests and automate releases from `main`, using temporary AWS credentials instead of stored access keys. |

## Deployment

Pull requests to `main` run Django checks, migrations, and tests against a temporary PostgreSQL database in GitHub Actions. This uses no AWS credentials or Aurora credits. Teammates can run local tests with `python src/manage.py test tests src`.

API Gateway sends requests to Django on AWS Lambda. Anonymous visitors are redirected from `/` to sign-in. The deployment workflow tests changes to `main`, applies migrations, checks the candidate sign-in page, and releases it to Lambda. See [deployment instructions](docs/DEPLOYMENT.md) for configuration and rollback.

## Planned Features (as of Sprint 0-2, subject to change)

- **Account and persistence** — Create an account and securely retain financial records between sessions.
- **Record money in and out** — Add income and expenses so the budget reflects actual cash flow.
- **See where I stand** — View the remaining balance and spending by category.
- **AI-assisted insight** — Receive a short, plain-language explanation of spending patterns.
- **Import instead of typing** — Import transactions from a linked Plaid Sandbox test account.

## Product/MVP Delivery

| Sprint | Planned focus |
| --- | --- |
| Sprint 1 | Sign up, sign in, enter income and expenses, and see a remaining balance. |
| Sprint 2 | Correct entries, view category spending, receive low-balance warnings, and reset a password. |
| Sprint 3 | Explain monthly spending with the OpenAI API, scan receipts with OpenAI, and manage recurring-expense schedules and reminders. |
| Sprint 4 | Import transactions from Plaid Sandbox without duplicate entries. |

Receipt scanning now follows Jack’s OpenAI implementation in [PR #81](https://github.com/CS4300-CS5300-FA26/team-3/pull/81), replacing the initial RapidOCR trial. This increment integrates the merged receipt feature with shared expense forms. Plaid Sandbox (#26) is still planned for Sprint 4 and is outside this increment.

## AI Usage Logs

> This section documents where and when Team 3 used AI assistance. It records the tool used, what it supported, and how the team used the result.

### Sprint 0-2: Sep 28, 2026

**Tool:** Claude Code

**What it helped with:**

- Broke down the Sprint 0-2 requirements and rubric, and summarized Team 4's BudgetWise pitch deck
- Generated a blank template for the Sprint 0-2 document with a section for each graded requirement
- Created mock lo-fi wireframes (6 screens) and a screen navigation diagram based on Team 4's pitch (scrapped)

**How we used the result:**

We used the template as the outline for our Sprint 0-2 document and wrote the user stories, Gherkin, storyboards and sprint plan ourselves. We used the mock wireframes as a starting point and revised them to match our high-level stories.

### Sprint 0-2: Sep 29, 2026

**Tool:** Codex

**What it helped with:**

- Reviewed gherkins/stories and what we needed to clarify/include before our submission
- Generated storyboard diagrams for each high level story

**How we used the result:**

We used feedback to improve our Gherkins, discuss with ourselves and the customer team to clarify ambiguity, and to ensure we had everything needed for submission. We used the storyboards for our high-level stories required lofi ui step throughs.

### Sprint 0-2: Sep 29, 2026

**Tool:** Codex

**What it helped with:**

- Analyzed pathways for better development of GitHub Board issues, sprint organization, and proper fielding.

**How we used the result:**

Used the feedback to create organized tasks/issues on GitHub, tying with stories and assigning sprints.

### Sprint 0-2: Sep 29, 2026 — follow-up revisions

**Tool:** Codex

**What it helped with:**

- Revised the lo-fi UI into 17 numbered screen sketches, a navigation diagram, and 5 high-level storyboards in response to the review feedback from Pardot.

**How we used the result:**

We replaced the earlier visuals in the Sprint 0-2 document with the revised sketches and updated the supporting text.

### Sprint 0-3: Oct 5, 2026

**Tool:** Codex

**What it helped with:**

- Reviewed the initial Django setup and removal of the generated secret key from source.
- Helped describe the changes in commits and reconcile the README with the latest `main` branch.

**How we used the result:**

We checked the local Django project, updated its setup instructions, and kept the current Sprint 0-2 project details while adding Sprint 0-3 documentation.

### Sprint 0-3: Oct 5, 2026 — deployment

**Tool:** Codex

**What it helped with:**

- Documentation of deployment steps and architecture decisions
- Configuring the domain settings properly
- Prepared the Lambda adapter
- Wrote tests for AWS Aurora PostgreSQL initial configuration
- Wrote CI yaml for testing Django against temporary PostgreSQL
- Wrote CD yaml for Lambda deployment workflow
- Reviewed deployment checks, package handling, and rollback behavior, suggested improvements

**How we used the result:**

We deployed the initial scaffold at the registered public URL, with API Gateway
invoking Lambda to run Django.

### Sprint 1: Oct 12, 2026 — automated review and coverage

**Tool:** Codex

**What it helped with:**

- Prepared Luna PR review with related issue and Gherkin context.
- Added coverage reporting, the 80% line coverage gate, and automated tests.

**How we used the result:**

We verified the implementation locally with unit/integration tests, Behave scenarios,
PostgreSQL, coverage reports, and workflow linting. These changes subsequently
merged in [PR #42](https://github.com/CS4300-CS5300-FA26/team-3/pull/42), followed by
the eligibility and permission fixes in #45 and #46.

### Sprint 1: Oct 17, 2026 — Recording Income

**Tool:** Codex

**What it helped with:**

- Reviewed the D3 acceptance criteria and existing transaction model.
- Drafted the income form and focused tests for the specified valid and zero-amount inputs.
- Drafted the basic income HTML page, protected view, URL, and page test.
- Drafted the Save income button, POST handling, and tests for valid and zero-amount submissions.
- Drafted tests and feedback for a missing income source and a successful save.
- Helped style the income page and add the BudgetWise home link.

**How we used the result:**

We kept the model as the source of the amount rule and used a model-backed form for
browser input. Fabian chose an explicit GET/POST branch for clarity. He manually ran
the tests, saved an income entry on the local site and verified its date, type, and
amount in Django admin, checked the zero-amount error and absence of a saved row,
and confirmed an incognito visitor is redirected. The full Django suite passed with
54 tests. Fabian also checked the missing-source error, save confirmation, and
updated page locally. At this stage entries were not associated with users or
shown in a personal budget; ownership and dashboard integration followed in
PRs #52 and #53.

### Sprint 1: Oct 17, 2026 — review eligibility

**Tool:** Codex

**What it helped with:** Diagnosed silent AI-review skips and prepared current-PR
eligibility checks with visible failures.

**How we used the result:** Checked the workflow boundaries and exercised eligible,
ineligible, and failure cases. The fixes merged in PRs #45 and #46.

### Sprint 1: Oct 18, 2026 — Account foundation

**Tool:** Codex

**What it helped with:** Reviewed the shared email identity contract, prepared focused
tests, and foundation Behave scenarios for #10.

**How we used the result:** Added email normalization and account creation using
the existing Django user model, with tests for input validation, password handling,
and duplicate protection.

### Sprint 1: Oct 19, 2026 — Calendar month budget integration

**Tool:** Codex

**What it helped with:**

- Integrated the monthly budget work with the latest main branch and resolved conflicts.
- Verified the budget and demo-data behavior, added issue #21 acceptance scenarios,
  and prepared the commit and pull request.

**How we used the result:**

We reviewed the dashboard locally and retained the demo-only scope while combining
it with the team's income form and landing-page styling. The personal dashboard
in PR #53 subsequently replaced the demo page.

### Sprint 1: Oct 19, 2026 — Recording Expenses

**Tool:** Claude Code

**What it helped with:**

- Reviewed the D-4 acceptance criteria and the existing income form, view, and tests.
- Drafted the expense form, protected view, URL, page, and focused tests, written
  before the implementation.
- Reviewed the change for access control, field tampering, and markup issues, and
  added the missing-category Behave scenario.

**How we used the result:**

We followed the income pattern so the two pages behave the same, kept the category
list in the form so the change needed no migration, and left out the transaction-list
and remaining-budget criteria until ownership and dashboard integration were added
in PRs #52 and #53. Noah chose the category list and the issue reference.

### 2026-10-19 — Database email uniqueness

**Tool:** Codex

**What it helped with:** Added database enforcement of unique email identities and
ASCII normalization with international-domain conversion.

**How we used the result:** Kept Django's default user model and checked duplicate
inserts and updates on SQLite and PostgreSQL.

### Sprint 1: Oct 21, 2026 — Transaction ownership

**Tool:** Codex

**What it helped with:**

- Added ownership assertions to the existing income and expense save tests.
- Added the signed-in user to each transaction before saving it.

**How we used the result:**

Fabian ran each focused test with the ownership assertion failing before the view
change, then passing after it. New income and expense entries now belong to the
signed-in student. The optional owner field still allows older and demo records
without an owner. The later D2 dashboard displays only user-owned records.

### Sprint 1: Oct 21, 2026 — Success scenarios and shared Behave steps

**Tool:** Claude Code

**What it helped with:**

- Drafted the "Paycheck is recorded" and "Fixed expense is recorded" Behave
  scenarios and their steps, and the `behave.ini` setting that skips `@wip`.
- Moved the shared sign-in setup and checks into `common_steps.py`.

**How we used the result:**

Following Pardot's advice, we initially added both scenarios with `@wip` while D2
was being developed. We checked that they passed with user-owned dashboard data
and that a wrong error message failed the expense scenario. Both scenarios were
enabled with the personal dashboard in PR #53 and now run in the normal suite.

### Sprint 1: Oct 22, 2026 — Complete D1 and connect D2 navigation

**Tool:** Codex

**What it helped with:** Signup email, single-use verification, the password form,
and integration of D1 signup with D2 sign-in and transaction navigation.

**How we used the result:** Reused Django auth/mail and the shared identity helpers,
joined the D1 and D2 migration histories with a merge migration, and added focused
route and acceptance checks. The application sign-in gate and shared
account/recording navigation merged in PR #55, integrating the private dashboard
from PR #53.

### Sprint 1: Oct 22, 2026 — Student sign-in and account lockout

**Tool:** ChatGPT

**What it helped with:**

- Reviewed D2 implementation against GitHub issue #11 and PR feedback.
- Added Django tests for login lockout, expiration, rolling failure windows, logout, dashboard privacy, and stale-attempt cleanup.
- Implemented the five official Gherkin acceptance scenarios using Behave.
- Added a PostgreSQL-specific concurrency test and a management command for cleaning up stale login attempts.
- Helped integrate the authenticated monthly dashboard with existing transaction ownership.

**How we used the result:**

We reviewed and adapted the suggestions to the existing Django project and its acceptance criteria.

### Sprint 1: Oct 22, 2026 — Sign-in follow-up and dashboard integration

**Tool:** Codex

**What it helped with:** Reviewed PR #53 feedback, prepared focused regressions,
and simplified sign-in retention, request limits, routes, and deployment checks.

**How we used the result:** Kept one private dashboard, removed the legacy demo
route, and used the database for shared limits and automatic cleanup without new
services. Retained focused tests and the existing deployment rollback path.

### Sprint 2: Oct 27, 2026 — Safety threshold foundation

**Tool:** Codex

**What it helped with:** Drafted the threshold model, migration, focused tests,
dashboard display, the setting form, and a regression for competing first-time saves.

**How we used the result:** Fabian directed the work in small slices, ran the
red and green checks himself, and inspected the local dashboard display. We
changed the save path to update the student's single threshold when requests
overlap. The foundation merged in PR #61; warning behavior followed in PR #66.

### Sprint 2: Oct 28, 2026 — Password-reset core

**Tool:** Codex

**What it helped with:** Drafted the password-reset core with tests and independent reviews.

**How we used the result:** Reused Django reset tokens and password validation,
kept password replacement and lockout clearing in one transaction, and added
core acceptance scenarios. The core merged in PR #64; email requests and
throttling are covered by pending PR #68. Public reset pages follow separately.

### Sprint 2: Oct 29, 2026 — CI feedback follow-up

**Tool:** Codex

**What it helped with:** Added all-branch deterministic lint, dependency auditing, and focused
acceptance checks.

**How we used the result:** Kept the existing test/coverage job and human delivery
process, checked intentional lint failures, and approved the certifi dependency
update identified by the first audit. Switched the linter to Flake8 for the
Sprint 3 requirement, reusing the existing checks. Operational monitoring remains
separate.

### Sprint 2: Oct 30, 2026 — D8 low-balance warning

**Tool:** Codex

**What it helped with:** Drafted the dashboard warning, focused tests, and the
issue #22 acceptance scenarios.

**How we used the result:** Fabian checked the red and green test results himself.
We kept the warning tied to the selected month's remaining budget and the
signed-in student's threshold, with the requested wording.

### Sprint 2: Oct 30, 2026 — Password-reset email requests

**Tool:** Codex

**What it helped with:** Wrote focused tests and acceptance scenarios for password-reset
email requests. Advised and verified reset email requests service.

**How we used the result:** Reused Django tokens and the existing account email
transport/style, kept five admission timestamps per hashed email, and checked
concurrent workers on PostgreSQL and SQLite. Public recovery pages follow
separately; the service sends nothing until the completion route exists.

### Sprint 2: Oct 31, 2026 — Spending by category

**Tool:** Claude Code

**What it helped with:**

- Reviewed the D-7 acceptance criteria, the dashboard month selector, and the
  existing expense categories.
- Drafted the category totals page, its tests and the Behave scenario, written
  before the implementation.
- Checked the page in a local browser at desktop and phone widths.

**How we used the result:**

We kept the breakdown on its own page so it does not conflict with other dashboard
work, used plain HTML and CSS bars instead of a chart library, and matched the
dashboard's month rules. Noah chose to deliver the story as one pull request.

### Sprint 2: Nov 2, 2026 — D8 warning regression checks

**Tool:** Codex

**What it helped with:** Added focused tests for selected-month switching,
per-student data isolation, saved threshold changes, and warning absence.

**How we used the result:** Fabian checked the tests and acceptance scenarios,
then tried threshold changes and month switching on the local dashboard. We
also checked account isolation with temporary local accounts. The tests protect
the existing warning behavior without changing the application.

### Sprint 2: Nov 3, 2026 — Password recovery pages

**Tool:** Codex

**What it helped with:** Drafted the forgot-password pages, implemented aggregate
request limits and route-level acceptance scenarios for issue #23.

**How we used the result:** Reused Django's reset form and token handling with our
existing reset services. Kept saved budgets and lockout recovery intact, and
bounded requests across email addresses before the per-email service runs.

### Sprint 3: Nov 9, 2026 — Fixed expense recurrence schedule

**Tool:** Claude Code

**What it helped with:**

- Reviewed the D-13 acceptance criteria, the expense form from D-4, and what the
  D-14 reminders will need.
- Drafted the recurrence fields, migration, database constraints, form rules,
  shared expense form template, tests and Behave scenarios, written before the
  implementation.

**How we used the result:**

We kept the schedule on the expense itself so D-14 can read `next_due_date`
directly, enforced the fixed-only rule in both the form and the database, and
left advancing the due date to D-14. Noah chose to take D-13 first so Fabian's
D-14 is not blocked.

### Sprint 3: Nov 12, 2026 — Shared layout, Account and missing pages

**Tool:** Codex

**What it helped with:** Helped implement the first UI/UX increment for #74
and #54, drafted focused tests and acceptance scenarios.

**How we used the result:** Reused the Django shell, threshold form and recovery
services. Kept password-reset limits, per-user data and POST sign-out intact.
Checked all changes personally in browser and phone widths.

### Sprint 3: Nov 13, 2026 — Upcoming fixed expense dashboard reminder

**Tool:** Codex

**What it helped with:** Drafted a focused D14 dashboard test, the reminder
query and display, and a check for the early-date acceptance scenario.

**How we used the result:** Fabian ran the failing test before the dashboard
change and checked both acceptance dates after it. In this first increment, we
kept the reminder visible without another user action and limited it to the
signed-in student's monthly fixed expenses due within three days.

### Sprint 3: Nov 14, 2026 — Clear a fixed expense reminder after payment

**Tool:** Codex

**What it helped with:** Drafted the payment-clearing test and the automatic
schedule update when a matching fixed expense is recorded.

**How we used the result:** Fabian checked the red and green test results. With
no direct link from a payment to its schedule, we match only one schedule for
the same student, amount, category, and expense name (ignoring capitalization).
For this first increment, the recorded payment date had to be within three days
before the due date or on it. This avoided advancing a schedule for an
unrelated earlier payment. Ambiguous matches leave schedules unchanged.

### Sprint 3: Nov 14, 2026 — Custom notice and recurrence options

**Tool:** Codex

**What it helped with:** Drafted focused tests and Behave scenarios for a
student-selected reminder notice and daily or weekly fixed expense schedules.
Updated the model, form, dashboard reminder, and payment schedule advancement.

**How we used the result:** Fabian decided that a fixed three-day window was too
restrictive for planning ahead. We kept three days as the default to preserve
the original behavior, but let each student choose 1–30 days, with a bounded
30-day limit. Fabian checked the failing daily/weekly test first, then
confirmed the focused Django tests and Behave examples passed. Matching
payments advance daily, weekly, or monthly dates. Email reminders are planned
for a separate PR.

### Sprint 3: Nov 14, 2026 — Fixed expense reminder email

**Tool:** Codex

**What it helped with:** Drafted the daily email command, private scheduler
entry point, and isolated tests for custom notices, delivery failures, retries,
and exclusion of ineligible expenses.

**How we used the result:** Fabian checked failing tests before the email
behavior changed, then verified the focused email and scheduler checks. The
daily check uses each student's saved notice and avoids repeating a recorded
due-date email; a failed delivery can be retried on a later check. Text
messages are outside this change.

### Sprint 3: Nov 16, 2026 — Transaction dialogs and clickable rows

**Tool:** Codex

**What it helped with:** Helped implement the second UI/UX increment for #74 and
checked dialog validation, cancellation, request failures and keyboard/mobile use.

**How we used the result:** Reused our transaction routes, forms and expense
fields for dialogs and fallback pages. Kept recurrence, reminder settings and
payment matching intact, with local tests and browser checks, alongside complete
human review at browser/mobile widths.

### Sprint 3: Nov 16, 2026 — Monthly dashboard and spending exploration

**Tool:** Codex

**What it helped with:** Helped implement the third UI/UX increment for #74: monthly
summaries, category and cumulative charts, and URL-backed transaction filters.

**How we used the result:** Kept the selected month separate from history presets,
used Decimal amounts for chart calculations, and checked date boundaries and
filter behavior with tests and local desktop/mobile browser checks. Reused the
existing dialogs and preserved recurrence, reminders and payment matching.
Human reviewed in browser/mobile widths.

### Sprint 3: Nov 17, 2026 — Monthly details and explanation integration

**Tool:** Codex

**What it helped with:** Prepared the fourth UI increment for #74 and integrated
#9 into monthly spending details, including request limits and failure handling.
Added transaction-card filters and a one-click explanation action.

**How we used the result:** Reused the existing category calculations and summary
service, checked the dialog and fallback with local tests, and reviewed the changes
independently. Integrated the merged reminder-email changes and Jack’s receipt
service from PR #81 into the shared expense dialog and fallback page. Human reviewed
all visual interactions in both browser and mobile widths.

### Sprint 3: Nov 17, 2026 — Dependabot dependency scans

**Tool:** Claude Code

**What it helped with:**

- Compared the Sprint 3 rubric with the CI pipeline and found that the
  Dependabot requirement was not yet configured.
- Drafted the Dependabot configuration for the pip requirements and pinned
  GitHub Actions.

**How we used the result:** Noah kept pip-audit in CI as the blocking check and
added Dependabot for weekly update PRs alongside its vulnerability alerts, with
routine updates grouped to keep review manageable.

### Sprint 3: Nov 17, 2026 — AI Receipt Scanning (Issue #24)

**Tool:** ChatGPT

**What it helped with:**

- Implemented receipt image upload and AI-based total extraction.
- Added image validation, authentication checks, and error handling.
- Integrated receipt scanning with the expense entry interface.
- Developed and debugged Django tests and Behave acceptance scenarios.
- Resolved merge conflicts and test regressions.

**How we used the result:**

We integrated receipt scanning into the existing transaction workflow,
validated supported image formats and upload limits, and ensured scanning
does not automatically create an expense. We verified the implementation
with 398 passing Django tests (8 skipped) and the Behave acceptance suite.

### Sprint 4: Dec 1, 2026 — Input limits (Issue #94, security finding F4)

**Tool:** Claude Code

**What it helped with:**

- Reproduced the date errors from the security report and found that the
  dashboard category filter passed NUL bytes to the database.
- Drafted the date limit, the filter check, the Django tests and the Behave
  scenarios.
- Reviewed the changes with a second model, which found that a session cookie
  could also pass a NUL byte to the database. Drafted a fix and tests for it.

**How we used the result:** Wrote the tests first and confirmed they failed for
the expected reasons. Checked the date limit in the forms, because the code that
advances schedules runs only after form validation. After the automated PR review,
the second model found that a payment on the last allowed date moved its schedule
to a due date the edit form rejected. Changed the code to leave that schedule
unchanged.

### Sprint 4: Dec 1, 2026 — Reminder email limits (Issue #95, security finding F6)

**Tool:** Claude Code

**What it helped with:**

- Reproduced the reminder email finding from the security report.
- Drafted the schedule limit, the email limit per run, the Django tests and the
  Behave scenarios.
- Reviewed the changes with a second model.

**How we used the result:** Wrote the tests first and confirmed they failed for
the expected reasons. Used one limit for schedules and emails, so the email limit
never holds back reminders for students within the schedule limit. Removed the
SQLite lock temporarily, and the simultaneous-save test failed with a database
lock error.

### Sprint 4: Dec 6, 2026 — Production admin routes (Issue #96, security finding F1)

**Tool:** Codex

**What it helped with:**

- Reviewed the security report and issue acceptance criteria for the public
  Django admin login.
- Drafted the production routing change, regression tests, Behave scenarios,
  and deployment documentation.
- Checked Noah's PR review feedback against issue #96 and the latest `main`
  before preparing the follow-up work.

**How we used the result:** Kept the admin route available for local development
while removing it from the Lambda deployment. Verified the production route and
normal sign-in behavior with focused tests and acceptance scenarios, then used
the review feedback to cover signed-in access and record the deployment limit.

### Sprint 4: Dec 7, 2026 — F7 log-redaction security fix

**Tool:** ChatGPT

**What it helped with:**

- Reviewed the F7 security finding and existing redaction logic.
- Developed a performance regression test.
- Identified and corrected inefficient regular expression matching.
- Reviewed credential redaction and automated test results.

**How we used the result:**

We reproduced the performance vulnerability locally before implementing
the fix. We added a negative lookbehind to prevent repeated matching
within character sequences while preserving credential redaction.
We verified the changes using Django tests, Behave, Flake8, and coverage.
