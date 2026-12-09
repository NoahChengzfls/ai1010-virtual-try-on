# Intermittent Google 403 — offline diagnosis (2026-12-09)

Scope: read-only. No generation, upgrade, region/network/permission change, private photo or credential was
touched. Sources: this repo at commit 44fce6a, `results/20261208-real-person/`, and the Google pages below, read
on 2026-12-09.

## Official statements read directly (2026-12-09)
- Free Trial features page (`docs.cloud.google.com/free/docs/free-cloud-features`, last updated 2026-12-04):
  "The $300 credit can't pay for Gemini platform (formerly known as Gemini Enterprise Agent Platform, Vertex AI)
  services if you sign up for a free trial or upgrade to a paid account on or after November 16, 2026." It adds
  that the credit cannot pay for Gemini API in AI Studio, and that a non-billable Free Trial account cannot request
  quota increases.
- Firebase AI Logic FAQ, "Changes to using $300 Free Trial credits for the Agent Platform Gemini API (as of
  November 16, 2026)": a trial created on or after 2026-11-16 cannot use credits; a trial created before it can
  still use them while it stays a Free Trial; created and upgraded before 2026-11-16 can still use them; created
  before but upgraded on or after 2026-11-16 can no longer use them.
- Model card for `gemini-3.1-flash-image` (last updated 2026-12-09): launch stage GA, release 2026-05-28,
  retirement 2027-05-28 or later; availability global, multi-region us and eu; Standard PayGo on global.
- Vertex API errors page: lists 403 PERMISSION_DENIED only as insufficient permission (enable APIs, check roles
  and service agent). It says nothing about billing eligibility, ErrorInfo reasons or request-id headers, so the
  billing wording of our 403 is not documented there, and `x-goog-request-id` remains unverified.
- The 2026-11-16 pages explain why a Free Trial account may be refused. They do not say the refusal is
  intermittent, and they do not say which serving path enforces it.

## Confirmed (from the repo and logs)
- 11 of 20 slots succeeded; 8 returned `PERMISSION_DENIED` (kind `auth`); 1 is `interrupted_unknown`.
- Failures cluster at 0.18–0.31 s (7 of 8); successes take 7.2–18.4 s. One failure took 8.4 s (first call after resume).
- Outcome is not decided by the inputs or prompt: in 5 of 9 pairs one variant succeeded and the other failed
  with identical inputs. Variant failure rates (3/8 vs 5/9) are not distinguishable (Fisher p = 0.64).
- No time trend in the 17 post-resume slots (4/9 early vs 4/8 late, p = 1.0).
- The code that ran matches HEAD (SHA-256 match after CRLF normalisation). Between the first two successes and the
  continuation, the only request-path change is a host check and `follow_redirects=False`; URL, headers and body are
  unchanged. Failures are server answers, not client-side errors.
- The client discarded everything except `error.status` and `error.message`: `error.details` (ErrorInfo reason,
  domain, metadata), response headers, HTTP version and connection reuse were never recorded. This is the main
  evidence gap, and the code labels every 403 `auth` ("credentials rejected"), which is misleading.
- Baseline: 68 offline tests pass; 104 with the new diagnostics tests.

## Most likely, not confirmed
1. **Account/billing eligibility gate evaluated inconsistently.** The message names a paid billing account in a
   supported region and the account is still a Free Trial. Since 2026-11-16 trial credits cannot pay
   for Agent Platform Gemini calls for trials created (or upgraded) on or after that date (verified above).
   - If the trial opened on or after 2026-11-16 (for example 2026-12-08): a rule-based block would be
     deterministic, yet 11 image calls, the smoke image and the Veo call succeeded the same day. So either
     enforcement is not uniform across serving paths, or those successes were not covered by the rule. Treat this
     as a strong lead for *why 403 appears*, not as the whole cause of the *intermittency*, and not as proof that
     the successes were legitimately eligible.
   - If the trial opened before 2026-11-16 and was never upgraded: the rule should not apply, and the 403s would be
     a platform-side inconsistency or a different gate.
   - Creation or upgrade date is **not yet verified**. It decides which branch applies.
2. **Serving-location variance on the `global` endpoint.** Google states global requests can be served from any
   region, and the message mentions a region. A gate that differs by serving location would give fast, random-looking
   rejections. Needs ErrorInfo/location evidence.
3. **Proxy exit variance.** An unlogged managed SOCKS exit could matter if the gate looks at caller location. Not
   shown by anything yet; successes and failures could share one exit.

## Excluded or low priority
- **IAM:** deterministic for one principal/project/model; same identity succeeded; message text is not an IAM
  denial. Low.
- **Quota:** quota exhaustion is documented as 429 `RESOURCE_EXHAUSTED`, not this message. Low.
- **Model lifecycle:** a missing or retired model gives 404, and the same model succeeded. The model card lists
  it as GA on global/us/eu (verified above). Low.
- **Prompt, photo or garment content:** concordant-by-pair analysis above. Low.
- **Code defect in the request path:** none found. Code only adds to the evidence gap.
- **Microsoft telemetry approval:** a local approval interruption; no Google-side signal. It explains only the one
  unknown slot's missing outcome.

## Zero-generation checks, in priority order
1. Billing console, read only: Free Trial **start and end date** (end minus 90 days is the start), any upgrade
   event, and which products the remaining credit applies to. Decides the 2026-11-16 branch.
2. Billing reports for 2026-12-08/09 by service: do the 11 images, the smoke image and the Veo call appear, and
   with a credit offset? (Reports lag.) Shows whether credits actually paid for the successes.
3. `gcloud billing projects describe PROJECT` (billing enabled) and `gcloud billing accounts describe ACCOUNT`
   (open). Never print tokens or ADC files.
4. Console Quotas page, read only: is there a quota row for the model on `global`?
5. Cloud Logging read: filter `protoPayload.serviceName="aiplatform.googleapis.com"` with status code 7 in policy
   and activity logs. Expected, not verified: IAM or VPC-SC denials appear there, a billing gate does not.
6. Next approved run: set `VTO_DIAG_LOG=private/diag/google.jsonl`. Join records to `results.csv` by time.
7. Optional, needs explicit approval: a loop of `generateContent` calls with an intentionally invalid body at the
   same cadence. HTTP 400 means authorisation passed; 403 means the gate rejects before validation. Caveat: if
   validation runs first, a 400 says nothing about billing. Do not use real photos.

## Diagnostic record (what is and is not stored)
Enabled only when `VTO_DIAG_LOG` is set; JSONL, owner-only file mode where supported. Stored: UTC start, elapsed
and time to first byte, new-connection/TLS flags, host, location, model, method, hashed project, body size,
image count, auth mode, whether the user-project header was sent, credential class, token-lifetime bucket, proxy
scheme with a hash of host:port, HTTP status/version, response size, an exact-name header allowlist with format
checks (date, content type/length, retry-after, request id, trace context), RPC status and code, a fixed
message-template label plus message hash, and ErrorInfo type, reason and domain after pattern checks with a
small validated metadata set. Never stored: photos, prompt text, tokens or keys, free-text error messages,
cookies, `via`/`alt-svc`/`server`, wildcard `x-goog-*` headers, raw project ids or numbers, proxy host or
credentials. Anything that fails validation is dropped. A failure inside diagnostics never changes the request
or its result, and with logging off none of this code runs.
