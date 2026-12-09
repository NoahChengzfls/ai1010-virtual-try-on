# Invalid-request probe plan (default off, not run)

Question: does the 403 gate act before request validation? Script: `scripts/probe_invalid_request.py`.

## Why this is not "guaranteed zero cost"
The body has no `contents` and one unknown field, so the request must be rejected during validation and no model runs.
But Google does not document that rejected requests are free, nor that validation always precedes billing or eligibility
checks. A 403 may be billed or counted differently from what we expect. Treat the cost as unproven, and keep the count tiny.

## Gates and limits (all enforced in code and tests)
- Dry-run is the default and sends nothing.
- To execute you need `--execute`, the environment variable `VTO_PROBE_ACK=I_UNDERSTAND_ZERO_COST_IS_NOT_GUARANTEED`, and
  `VTO_DIAG_LOG` set so every response is captured safely.
- At most 6 requests (default 4), at least 2 s apart (default 8 s, like the pilot). No retries.
- Stops at the first 2xx, at 429, at any 5xx, and after two consecutive network failures.
- No photo, no prompt, no model-specific content. Output contains status labels only, never message text.

## What the result can and cannot show
| Result | Can show | Cannot show |
|---|---|---|
| Mixed 400 and 403 | The gate flaps even for an invalid body, so the intermittency is independent of payload and prompt, and sits before validation | Which sub-cause: billing, region, account state or network |
| All 403 | The gate rejects before validation regardless of content | Why some real calls succeeded |
| All 400 | Authorization passed for those probes at that moment | That generation would pass: billing or credit checks may occur after validation, and a 400 clears nothing about eligibility |
| Any 2xx | Unexpected. Stop. Check Billing reports and tell the owner. | n/a |
| Fewer than 2 usable responses | Nothing | Anything |

Do not run it before the preflight. Run it only with explicit approval of the account owner. Any charge comes out of the
shared US$5 testing allowance (US$0.40 is unallocated), so record the request count in the shared ledger. It must not
replace the billing-console checks.

## Run (only after approval), Windows PowerShell
```powershell
python -m scripts.probe_invalid_request --project YOUR_PROJECT_ID
$env:VTO_PROBE_ACK = "I_UNDERSTAND_ZERO_COST_IS_NOT_GUARANTEED"
$env:VTO_DIAG_LOG = "private/diag/probe.jsonl"
python -m scripts.probe_invalid_request --project YOUR_PROJECT_ID --execute --max-requests 4
```
The first command is the dry-run plan. `countTokens` was deliberately not used: its billing and permission semantics are
not verified here.
