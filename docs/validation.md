# Validation and remaining work — 2026-12-08

## Verified

- Google Cloud Agent Platform API (`aiplatform.googleapis.com`) enabled in the course project.
- Account remains on the existing free trial; no paid-account upgrade performed.
- Local Windows / Python 3.12 environment installed; authentication and SOCKS proxy dependencies fixed.
- 68 offline checks pass, including failures/retries consuming the reservation, whole-pair stopping,
  unsafe output IDs, invalid/incomplete ratings, and an end-to-end mock evaluation.
- One upstream Starlette/httpx deprecation warning remains; it does not fail these tests.
- Local Google ADC login completed; credentials remain outside the repository.
- Real object-only image call: 1024 x 1024 PNG returned in 20.3 seconds, 44 input tokens.
- Real object-only video call: an MP4 returned in 38.2 seconds (requested 4 seconds, 720p, no audio).
- Actual project cache configuration read successfully: DURABLE default; caching is not disabled.
- Supplied archive inspected locally: 94 files, including 44 product images, 10 model reference cards,
  20 existing renders and 20 existing videos. All 74 still images passed decoding checks.
- Ten upper-body garments prepared locally with metadata removed. Existing renders and videos are
  excluded from new experimental results. Archive model cards are excluded from experiment inputs.
- Owner supplied original personal photos after the processing disclosure. One frontal photo and
  10 prepared garment inputs were fixed in a hashed manifest before the controlled run.
- Controlled run finished with 11 saved images, 8 Google access/eligibility errors and one unknown
  reserved request after an interruption. Three garments have both outputs; human scores are pending.
- The owner authorized the additional Microsoft telemetry connection after its unverified payload
  was disclosed. Remaining requests then continued; the uncertain request was not reissued.
- Photo transport rejects non-Google HTTPS destinations before authentication and refuses redirects.
  This guard does not establish or control unrelated host-runtime telemetry.

## Budget ledger

Total authorized testing allowance: **US$5**, including image, video, retries and all scripts/runs.
Before controlled evaluation: **2** generation submissions (one image, one video; no retries).
Video operation polling is separate from generation submissions. This is a call ledger, not a statement about the project's
entire bill or any other person's activity.

The initial object-only smoke checks reserved **$0.60** and have an indicative cost of **$0.387022**.
The controlled evaluation reserved **$4.00** including errors and the unresolved request. Combined
reservations are **$4.60 / $5**, leaving **$0.40** unallocated. Evaluation saved-response estimate:
**$0.74994**; combined saved-response estimate: **$1.136962**. These estimates exclude uncertain
charges and unrecorded output text/thinking usage and are not invoices. No account upgrade occurred.

No failed or uncertain request was retried. All 20 planned evaluation slots have a recorded outcome:
11 images, 8 service errors, one unknown. An unknown slot is not proof a request reached Google.
Do not start additional live demos or reruns without accounting for this shared ledger. Local
reservations are not a Cloud billing hard cap.

## Remaining work

1. Obtain genuine human scores for the 11 shuffled outputs. A private standalone page is ready;
   no quality scores are prefilled. A second independent rater is useful if available.
2. Analyze ratings with the frozen rubric. Only three garments have matched outputs; report that
   limited paired sample, and keep provider failures separate from visual quality.
3. Finish the report and record a demonstration. Do not present unknown outcomes as definite
   model failures or the generated preview as a size/fit measurement.

The frozen rubric remains unchanged. Budget constraints may reduce the achieved sample size; document
that deviation before interpreting results. The current workflow tests prompt improvements, while a
quality-checking agent that chooses retries remains a proposed extension, not an implemented claim.
