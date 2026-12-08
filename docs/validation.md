# Validation and remaining work — 2026-12-08

## Verified

- Google Cloud Agent Platform API (`aiplatform.googleapis.com`) enabled in the course project.
- Account remains on the existing free trial; no paid-account upgrade performed.
- Local Windows / Python 3.12 environment installed; authentication and SOCKS proxy dependencies fixed.
- 60 offline tests pass, including failures/retries consuming the reservation, whole-pair stopping,
  unsafe output IDs, invalid/incomplete ratings, and an end-to-end mock evaluation.
- One upstream Starlette/httpx deprecation warning remains; it does not fail these tests.

## Budget ledger

Total authorized testing allowance: **US$5**, including image, video, retries and all scripts/runs.
Live calls made by Codex so far: **0**. This is a call ledger, not a statement about the project's
entire bill or any other person's activity.

Reserve at most $1 for initial smoke/access checks; retain $4 for the first controlled image experiment.
Start with one object-only image request, no automatic retries and no video. Record its outcome and
usage before further calls. Do not run the live web demo unattended or concurrently with evaluation.
The runner reserves $0.20 per allowed attempt by default; both variants must fit before a pair starts.
Reservations are deliberately conservative and are not invoices. Failed/time-out calls may be billed.
The limit applies to a single run; subtract earlier reservations before launching another run.

## Remaining work

1. Complete local Google Application Default Credentials login; credentials stay outside Git.
2. Run one no-person smoke request and record success/failure, model and latency.
3. Check actual cache/logging settings before identifiable photos; no zero-retention claim is made.
4. Assemble the consented/licensed test set, record provenance and freeze its manifest before comparison.
5. Run the same selected pairs through both variants; report any budget stop and achieved sample size.
6. Obtain human blind ratings, analyze, write limitations and record the demo. Do not replace human
   ratings with generated scores or count offline placeholders as results.

The frozen rubric remains unchanged. Budget constraints may reduce the achieved sample size; document
that deviation before interpreting results. The current workflow tests prompt improvements, while a
quality-checking agent that chooses retries remains a proposed extension, not an implemented claim.
