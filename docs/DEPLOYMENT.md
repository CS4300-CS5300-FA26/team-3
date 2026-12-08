# BudgetWise Deployment

Chase maintains the AWS and Resend setup for Team 3. Local setup is documented
in the [README](../README.md).

## Hosting

`budget-wise.dev → Cloudflare → API Gateway → Lambda → Django → Aurora`

Cloudflare provides DNS and public HTTP filtering. API Gateway uses HTTP payload
format 2.0 and invokes the `live` alias of Lambda function `budgetwise` in
`us-east-1`.

| Lambda setting | Value |
| --- | --- |
| Runtime / architecture | Python 3.13 / x86_64 |
| Handler | `lambda_entry.handler` |
| Memory | 1,024 MB |
| Timeout | 30 seconds |
| Temporary storage | 512 MB |
| Package | ZIP |

API Gateway times out after 30 seconds. The [Lambda entry point](../src/lambda_entry.py)
applies production settings and disables the public Django admin.

## Environment configuration

Set these variables on the Lambda function before publishing a version. Published
versions retain their own configuration; changing `$LATEST` does not change the
version served by `live`. CD preserves function configuration when updating code.
Keep keys and database hostnames out of source control.

| Variable | Value or purpose |
| --- | --- |
| `DJANGO_SECRET_KEY` | Private random signing key, at least 50 characters |
| `DB_HOST` | Aurora writer instance endpoint |
| `DB_NAME` | `budgetwise` |
| `DB_USER` | `budgetwise_app` |
| `AWS_REGION` | `us-east-1` (provided by Lambda) |
| `RESEND_API_KEY` | Sending-only key restricted to `budget-wise.dev` |
| `BUDGETWISE_ORIGIN_AUTH` | Shared secret for the Cloudflare request-header rule below. |
| `SIGNUP_BASE_URL` | Account email link origin; defaults to `https://budget-wise.dev` |
| `OPENAI_API_KEY` | Application key shared by spending explanations and receipt scanning |
| `OPENAI_SPENDING_SUMMARY_MODEL` | Optional; defaults to `gpt-6-luna` |
| `OPENAI_RECEIPT_MODEL` | Optional; defaults to `gpt-6-luna` |

The GitHub AI-review secret is separate from the application's OpenAI key.
Leave `OPENAI_RESPONSES_URL` unset to use the standard OpenAI endpoint.
Spending explanations allow 10 seconds for the provider call. Receipt scans allow
20 seconds, disable SDK retries and send `store=False` to the provider.
Keep receipt uploads within 4 MiB to leave room for base64 encoding in
Lambda’s 6 MB synchronous payload limit.

## Cloudflare and browser security

Keep **Always Use HTTPS** on for `budget-wise.dev`. Bypass caching and HTML
rewrites for Django pages so each CSP nonce reaches the browser with its page.

1. Deploy the header-stripping Lambda version with `BUDGETWISE_ORIGIN_AUTH` unset.
2. For `http.host eq "budget-wise.dev"`, use Cloudflare **Set static** to overwrite
   `x-budgetwise-origin-auth` with a random secret. Preserve `CF-Connecting-IP`.
3. Set the same secret on Lambda, publish via CD, and verify the public sign-in page.

With the secret configured, CD checks that the candidate returns HTTP 403
without the header and serves sign-in with it before promoting the version.

To roll back origin authentication while keeping the current code, clear
`BUDGETWISE_ORIGIN_AUTH` on the unpublished Lambda configuration, redeploy
through CD, and verify public sign-in before disabling the Cloudflare rule.
During this window, limits use the API Gateway source address, so visitors
behind one edge can share a budget.

To rotate the secret, schedule a maintenance window and retain the old secret
and live version until sign-in succeeds. Stage the new value on Lambda, set
the same value in the Cloudflare rule, then run CD. The old live version
returns HTTP 403 after the rule changes until CD promotes the matching version.
If the deployment fails, confirm which version is live and restore its matching
Cloudflare value. Restore that value on the unpublished Lambda configuration
before retrying. Keep both secrets out of logs.

## Database

Aurora PostgreSQL cluster `budgetwise` runs PostgreSQL 17.9 in `us-east-1`, with
one writer, 0.5–1 ACU capacity, auto-pause disabled and one-day backup retention.

The [Aurora backend](../src/budgetwise/db/aurora/base.py) generates a fresh IAM
authentication token for each connection. It uses port 5432, verifies the server
certificate and hostname, and has a 25-second connection timeout.
`CONN_MAX_AGE=0` closes connections after each request. Lambda authenticates with
its execution role; no database password is stored.

The application connects as `budgetwise_app`. CD runs migrations as
`budgetwise_migrator`, whose new tables grant the app access. Keep `DB_HOST` in
Lambda and GitHub Actions synchronized if the writer endpoint changes.

Without `DB_HOST`, Django uses SQLite. CI uses a disposable PostgreSQL 17 service
through `budgetwise.ci_settings`; never run test database creation against Aurora.

## Email and scheduled reminders

Signup, password recovery and expense reminders send from
`accounts@budget-wise.dev` through `smtp.resend.com`, port 465, with implicit TLS
and a five-second timeout. Delivery failures appear in Resend's Emails dashboard.
Revoking the BudgetWise Resend key disables all application email.

The [fixed expense reminder workflow](../.github/workflows/fixed-expense-reminders.yml)
runs daily at 15:17 UTC: 08:17 Mountain standard time or 09:17 daylight time.
It uses GitHub OIDC to invoke `budgetwise:live` with
`{"operation":"send_fixed_expense_reminders"}`. The deployment role requires
`lambda:InvokeFunction` on that alias; there is no public reminder endpoint.

The command uses each student's notice window and records delivery per schedule
and due date. Failed sends remain retryable; past-due expenses are skipped.
Each run tries at most 25 emails per student, soonest due first. Failed sends
count, and the Lambda log reports any held reminders. Each rerun starts a new count.
A held reminder goes out in a later run only if its due date has not passed, so
one held on its due date is not sent. If a student has more than 25 schedules
and the soonest 25 keep failing, the later ones stay held.
A crash between SMTP acceptance and recording delivery can cause a duplicate.
Check failed Actions runs and `/aws/lambda/budgetwise` logs, then rerun from
`main` while the notice window remains open. Disable the workflow in Actions to
stop scheduled reminders while retaining account email.

## Deployment workflow

[Deploy](../.github/workflows/cd.yml) runs for `main` changes under `src/`,
`tests/`, `requirements.txt` or `.github/workflows/`, and supports manual runs
from `main`. Documentation-only changes do not trigger deployment.

| GitHub Actions setting | Purpose |
| --- | --- |
| Variable `AWS_DEPLOY_ROLE_ARN` | ARN of `budgetwise-github-deploy` |
| Variable `ROOT_STATUS` | `200`, the expected sign-in response status |
| Secret `DB_HOST` | Same Aurora writer endpoint used by Lambda |

The deployment role trusts this repository's `main` branch through OIDC.
The workflow:

1. Runs CI and builds a ZIP without AWS credentials.
2. Downloads that exact artifact, rejects stale `main` revisions and obtains temporary AWS credentials.
3. Applies migrations from the package and publishes a Lambda version.
4. Checks the new version's database connection and `/sign-in/` response before moving `live`.
5. Checks the public URL and restores the previous alias target if that request fails.

The package contains `src/` and dependencies from `requirements.txt`, excluding
local databases, environment files and caches. The build accepts
`manylinux2014_x86_64` and `manylinux_2_28_x86_64` wheels for the Python 3.13
Amazon Linux 2023 runtime. Keep the ZIP below 50 MB and unpacked contents,
including layers, below 250 MB. Artifacts are retained for one day; rerun the
workflow if an artifact expires.

## Operations and rollback

Application logs are in `/aws/lambda/budgetwise`. The public deployment probe
follows the root redirect to sign-in and uses
`BudgetWise-Deployment-Check/1.0` as its user agent for Cloudflare compatibility.

CD uses revision checks and reads back ambiguous alias updates to avoid
overwriting another change. It reports the previous Lambda version.
Before a manual code rollback, check
which origin secret that published version expects. If it matches the active
Cloudflare rule, point `live` to that version in Lambda's Aliases tab. If the
version expects an older secret or predates origin authentication, keep the
current secret on Cloudflare and Lambda. Revert the application change through
the normal PR and CD workflow, preserving origin authentication.

After either rollback, open `https://budget-wise.dev/sign-in/` in a signed-out
browser and confirm it returns HTTP 200 and displays the BudgetWise sign-in
form. If it returns 403, check which version `live` serves and confirm its
origin secret matches the Cloudflare rule.

Alias rollback does not undo migrations. Keep schema changes compatible with
the previous application version. Aurora backups provide a separate data-recovery
path; a database restore requires its own operator action.
