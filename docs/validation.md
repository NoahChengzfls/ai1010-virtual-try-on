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

1. Confirm the dataset source: synthetic people or consented adult photos. The image-source question
   is pending. Do not treat object-only smoke checks as a try-on test set.
2. Before identifiable uploads, disclose enabled caching and published abuse-log retention; no exemption
   or zero-retention claim is made. Confirm that subjects consent to this external processing.
3. Assemble the test set, record provenance and freeze its manifest before comparison.
4. Run the same selected pairs through both variants; report any budget stop and achieved sample size.
5. Obtain human blind ratings, analyze, write limitations and record the demo. Do not replace human
   ratings with generated scores or count offline placeholders as results.

The frozen rubric remains unchanged. Budget constraints may reduce the achieved sample size; document
that deviation before interpreting results. The current workflow tests prompt improvements, while a
quality-checking agent that chooses retries remains a proposed extension, not an implemented claim.
