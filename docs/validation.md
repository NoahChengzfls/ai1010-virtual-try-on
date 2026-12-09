# Validation and remaining work — 2026-12-08

## Verified

- Google Cloud Agent Platform API (`aiplatform.googleapis.com`) enabled in the course project.
- Account remains on the existing free trial; no paid-account upgrade performed.
- Local Windows / Python 3.12 environment installed; authentication and SOCKS proxy dependencies fixed.
- 60 offline tests pass, including failures/retries consuming the reservation, whole-pair stopping,
  unsafe output IDs, invalid/incomplete ratings, and an end-to-end mock evaluation.
- One upstream Starlette/httpx deprecation warning remains; it does not fail these tests.
- Local Google ADC login completed; credentials remain outside the repository.
- Real object-only image call: 1024 x 1024 PNG returned in 20.3 seconds, 44 input tokens.
- Real object-only video call: an MP4 returned in 38.2 seconds (requested 4 seconds, 720p, no audio).
- Actual project cache configuration read successfully: DURABLE default; caching is not disabled.
- Supplied archive inspected locally: 94 files, including 44 product images, 10 model reference cards,
  20 existing renders and 20 existing videos. All 74 still images passed decoding checks.
- Ten upper-body garments prepared locally with metadata removed. Existing renders and videos are
  excluded from new experimental results. No archive images have been sent to the model.

## Budget ledger

Total authorized testing allowance: **US$5**, including image, video, retries and all scripts/runs.
Generation submissions made by Codex so far: **2** (one image, one video; no generation retries).
Video operation polling is separate from generation submissions. This is a call ledger, not a statement about the project's
entire bill or any other person's activity.

Reserve at most $1 for initial smoke/access checks; retain $4 for the first controlled image experiment.
The completed smoke checks reserved **$0.60** and have an indicative total cost of **$0.387022**.
This estimate is not the Cloud bill; the original image smoke script did not retain output text/thinking
token counts. Keep **$4** available for controlled evaluation, with the remaining $0.40 as a buffer.
No further generation calls have been submitted. Do not run the live web demo unattended or concurrently with evaluation.
The runner reserves $0.20 per allowed attempt by default; both variants must fit before a pair starts.
Reservations are deliberately conservative and are not invoices. Failed/time-out calls may be billed.
The limit applies to a single run; subtract earlier reservations before launching another run.

## Remaining work

1. The owner selected self/consented real-person photos. The supplied archive has model reference
   cards but no separately identified original person photos; whether those cards are original photos
   or generated images is still pending. Do not classify them as real-person inputs without confirmation.
2. Before identifiable uploads, disclose enabled caching and published abuse-log retention; no exemption
   or zero-retention claim is made. Confirm that subjects consent to this external processing.
3. Complete person-source provenance, then freeze the manifest. Ten garments are ready; the first run
   is capped at 10 pairs / 20 image requests with one attempt each and a $4 reservation. This is a
   reduction from the original 15-20-pair target, decided before generation to fit the shared budget.
4. Run the same selected pairs through both variants; report any budget stop and achieved sample size.
5. Obtain human blind ratings, analyze, write limitations and record the demo. Do not replace human
   ratings with generated scores or count offline placeholders as results.

The frozen rubric remains unchanged. Budget constraints may reduce the achieved sample size; document
that deviation before interpreting results. The current workflow tests prompt improvements, while a
quality-checking agent that chooses retries remains a proposed extension, not an implemented claim.
