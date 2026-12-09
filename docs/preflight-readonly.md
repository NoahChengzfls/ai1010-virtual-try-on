# Local read-only preflight

`scripts/preflight_google_readonly.py` checks the account facts that can explain a billing-style 403, using your existing
Application Default Credentials in the normal way. It changes nothing and never calls a generation method.

## Run it (Windows PowerShell, from the repo root, in the project's virtual environment)

Dry-run first. It loads no credentials and opens no connection. It prints the exact endpoint list.
```powershell
python -m scripts.preflight_google_readonly --project YOUR_PROJECT_ID
```
Then the read-only run (about 10 requests at most, one POST that only reports your own permissions):
```powershell
python -m scripts.preflight_google_readonly --project YOUR_PROJECT_ID --execute --expect-last4 LAST4_FROM_CONSOLE
```
`--expect-last4` is optional. Use the last four characters of the billing account ID shown in the console.
Add `--json` for machine-readable output. Do not paste tokens, ADC files or full account IDs anywhere.

## What it calls (all other methods are refused by a guard)
| Step | Method | Endpoint | Tells you |
|---|---|---|---|
| project | GET | cloudresourcemanager `/v1/projects/{project}` | lifecycle, creation date, parent type |
| iam_test | POST | cloudresourcemanager `/v1/projects/{project}:testIamPermissions` | which of 5 fixed permissions you hold. Mutates nothing. |
| billing_info | GET | cloudbilling `/v1/projects/{project}/billingInfo` | billingEnabled, linked account (masked) |
| billing_account | GET | cloudbilling `/v1/billingAccounts/{id}` | account open, link consistent |
| service_state | GET | serviceusage `/v1/projects/{project}/services/aiplatform.googleapis.com` | API ENABLED or not |
| quota_metrics | GET | serviceusage `/v1beta1/.../consumerQuotaMetrics` (up to 4 pages) | effective limits for matching metrics |
| publisher_model | GET | aiplatform `/v1/publishers/google/models/{model}?view=...BASIC` | model metadata visible to the project |
Authentication refresh also contacts Google's OAuth endpoint, as every ADC use does. Requests honour your normal proxy settings.

## Reading the result
| Output | Meaning | Not a conclusion about |
|---|---|---|
| `billing_info.billing_enabled: false` | The project has no active billing link. Matches a billing-type 403. | Trial status |
| `billing_account.open: false` or `link_consistent: false` | The linked account is closed or the link is odd. | Trial status |
| `matches_expected_last4: false` | The project is bound to a different account than the console one you looked at. | Which account is right |
| `service_state.state` not ENABLED | The API is off for this project. | Billing |
| `iam_test` shows a `false` | A project-level permission is missing. IAM 403s are deterministic, so this alone would not explain intermittency. | Inherited conditions or deny policies |
| `quota_metrics.zero_effective_limit` not empty | A matching metric has limit 0. Compare with the console Quotas page. | Whether it applies to your model |
| `status: api_disabled` for a step | That Google API is off for the quota project. The script leaves it alone. Use the fallback below. | Anything about the project |
| `status: denied` with a `reasons` list | The caller lacks permission for that read. | Billing |
| `publisher_model` ok | The project can see model metadata. | Whether generation is allowed |

## Not checked here (must be read elsewhere)
Free Trial status, start date, credit balance and product scope (Billing console, Credits); billing account country or
account-level restriction (console, support); organization policy, VPC Service Controls, deny policies and IAM conditions;
audit logs; which serving location handled a request; the proxy's exit address. This script was not run against a real
account by its author. Its response parsing follows Google's REST reference but is unverified against live responses; a
parse miss shows as a missing field, never as invented data.

## gcloud fallback if a step reports `api_disabled` (read-only; prints no token)
```powershell
gcloud billing projects describe YOUR_PROJECT_ID
gcloud billing accounts describe YOUR_BILLING_ACCOUNT_ID
gcloud services list --enabled --project YOUR_PROJECT_ID --filter="name:aiplatform.googleapis.com"
```
Never run `gcloud auth print-access-token` for this, and do not enable any API to make the script pass.
