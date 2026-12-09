# Intermittent Google 403: offline diagnosis (updated 2026-12-09)

Scope: read-only analysis. No generation, upgrade, region/network/permission change, private photo or credential
was used. This file separates what is verified from what is inferred. Companion files: `docs/preflight-readonly.md`
(local read-only checks) and `docs/probe-plan.md` (bounded, default-off probe).

## 1. Verified facts

From this repo and the pilot logs:
- 11 of 20 slots succeeded, 8 returned `PERMISSION_DENIED` (kind `auth`), 1 is `interrupted_unknown`.
- 7 of the 8 failures took 0.18 to 0.31 s. Successes took 7.2 to 18.4 s. One failure took 8.4 s (first call after resume).
- Outcome is not decided by inputs or prompt: in 5 of 9 pairs one variant succeeded and the other failed on identical
  inputs. Failure rate by variant (3/8 vs 5/9) is not distinguishable (Fisher p = 0.64). No time trend after resume
  (4/9 early vs 4/8 late, p = 1.0). With 17 slots these tests are weak: they cannot rule out small effects.
- The code that ran matches HEAD (SHA-256 match after CRLF normalisation). The request URL, headers and body did not
  change between the first two successes and the continuation.
- The client discarded `error.details`, response headers and connection facts, so the cause class cannot be read from
  the pilot data. Every 403 was labelled `auth` ("credentials rejected"), which is misleading.

From Google pages read directly on 2026-12-09:
- Free Trial features page (last updated 2026-12-04): "The $300 credit can't pay for Gemini platform (formerly known as
  Gemini Enterprise Agent Platform, Vertex AI) services if you sign up for a free trial or upgrade to a paid account on or
  after November 16, 2026." The credit also cannot pay for Gemini API in AI Studio.
- Firebase AI Logic FAQ ("Changes to using $300 Free Trial credits ... as of November 16, 2026"): a trial created on or
  after 2026-11-16 cannot use credits for the Agent Platform Gemini API; a trial created before it can, while it stays a
  Free Trial; created and upgraded before it can; created before and upgraded on or after it can no longer.
- Model card `gemini-3.1-flash-image` (last updated 2026-12-09): GA, released 2026-05-28, retirement 2027-05-28 or later;
  global, and multi-region us and eu.
- Vertex API errors page: 403 `PERMISSION_DENIED` is described only as insufficient permission. Billing eligibility,
  ErrorInfo reason codes and request-id headers are not documented there, so the billing wording of our 403 has no official
  explanation page, and `x-goog-request-id` is unverified.

## 2. Conditional analysis: trial opened 2026-12-08, not upgraded

Not yet known: the billing account bound to the project, and its creation or upgrade date. The preflight reports the
binding (masked) and whether billing is enabled. Trial start must be read from the console; do not infer it from the
trial end date. Google describes a 90-day trial, so end minus 90 days is only a consistency hint.

| Question | If the trial opened 2026-12-08 | What it does and does not explain |
|---|---|---|
| Credit applicability | Rule applies: credit cannot pay for these calls. A non-billable trial account has nothing else to pay with. | Explains why a 403 with "paid billing account" wording can occur. Predicts deterministic denial, yet 11 pilot images, the smoke image and the Veo call succeeded the same day. So it cannot be the whole explanation, and it does not show the successes were legitimately eligible. |
| Account eligibility | A trial is not a paid account; the message asks for one. | Consistent with the wording. Says nothing about why some requests pass. |
| "Supported region" | Could be the billing account's country, the serving location of a `global` request, or the caller's network location. Unknown which. | Needs the console country field, diagnostic headers and ErrorInfo location. Not shown by anything yet. |
| IAM | Same principal, project and model succeeded; the text is not an IAM denial. | Low. The preflight lists which permissions the caller holds. |
| Project bound to a different billing account than assumed | Possible: successes could come from another link. | Checked by the preflight (masked last four and consistency). |

If the trial instead opened before 2026-11-16 and was not upgraded, the credit rule should not apply, and the 403s would
need another explanation (account-level restriction, serving path, network path). If it opened before and was upgraded on
or after 2026-11-16, credits are unusable, but the account would be paid, which does not match the wording; the owner states
it was not upgraded.

## 3. Public reports of the same error text (anecdotal, second-hand)

Forum hosts were unreadable from the analysis sandbox, so these come from search-result summaries only, and no official
Google statement was found. Treat all as unverified.

Same API and error text, different model:
- A developer-forum thread titled "Gemini-4-carbon on Vertex AI: intermittent 403 'Access requires an eligible paid billing
  account' - same model returns 200 and 403 within minutes" (discuss.ai.google.dev, thread 205724). It shows the same wording and
  the same alternation on one project and credentials. The poster refers to an earlier case in which Google's account team lifted
  a billing-account-level restriction on the newest top-tier models, said to be invisible in the console. Single-poster claim.
- Related threads on the same model family (India billing, Neon and Carbon on the global endpoint) describe first calls
  succeeding and later ones failing, and some say other models on the same account work. Different model, so they show
  the failure class exists, not that it is ours.

Different cases (do not conflate):
- "Lightning dunning decision is deny" on every Vertex call for two projects under one billing account: different message,
  persistent rather than intermittent.
- "User location is not supported" and "Your project has been denied access": Gemini Developer API and AI Studio, different
  messages. Location error handling there says nothing about Vertex.
- 403 after earlier 200 on Gemini 3.8 Flash (discuss.google.dev thread 410227): different model, no reply, no cause.
- Reports of 403 on `gemini-3-pro-image-preview` despite billing, resolved or attributed to allowlisting: a preview model.
  Ours is GA.

## 4. Ranking (evidence-weighted, none confirmed)

1. **Billing-account-level eligibility evaluated inconsistently per request.** Supported by: verbatim billing wording on a
   non-billable trial, the verified 2026-11-16 rule, one public case with identical wording and 200/403 alternation. Weak
   points: the rule alone predicts all-deny; the public case is a different model.
   - Strengthened by: trial start on or after 2026-11-16, or an account-level model restriction confirmed by support, or
     ErrorInfo reasons that name billing or eligibility.
   - Weakened by: trial before 2026-11-16 and not upgraded together with 403 ErrorInfo of another class, or a probe returning
     400 on every request over many attempts while real calls still flap.
2. **Serving-location variance on the `global` endpoint.** Google states global requests can be served from any region.
   - Strengthened by: 403s and successes differing in `x-goog-*` response headers or ErrorInfo location.
   - Weakened by: identical headers and location metadata across both outcomes (weak, since these may not be exposed).
3. **Proxy exit variance.**
   - Strengthened by: failures aligned with a new connection or a changed proxy endpoint hash.
   - Weakened by: failures on reused connections with an unchanged proxy hash while successes occur on that same connection.

Low or excluded: IAM (deterministic, wrong text), quota (documented as 429), model lifecycle (GA, 404 expected if absent),
prompt or photo content (pair analysis), request-path code defect (none found), Microsoft telemetry approval (local only).

## 5. Evidence still missing, and the check for each

| Missing | Check | Needs |
|---|---|---|
| Trial start and upgrade date, credit scope | Billing console (read-only) | Console access |
| Project to billing-account binding, billing enabled | `preflight_google_readonly` | ADC, local run |
| API enabled, quota rows, permissions held | `preflight_google_readonly` | ADC, local run |
| ErrorInfo reason, headers, connection reuse per request | `VTO_DIAG_LOG` on the next approved run | An approved run |
| Whether the gate acts before validation | `probe_invalid_request` (default off) | Explicit approval, zero cost not guaranteed |
| Account-level restriction | Google Cloud support or account team | Support channel |

## 6. Diagnostic record

`VTO_DIAG_LOG` enables JSONL records (owner-only file mode where supported; keep it under the git-ignored `private/`).
Stored: UTC start, elapsed, time to first byte, new-connection and TLS flags, host, location, model, method, a hash of the
project id, body size, image count, auth mode, whether the user-project header was sent, credential class, a token-lifetime
bucket, proxy scheme with a hash of host:port, HTTP status and version, response size, an exact-name header allowlist with
format checks, RPC status and code, a fixed message-template label with a message hash, and ErrorInfo type, reason and domain
after pattern checks plus a small validated metadata set. Never stored: photos, prompt text, tokens or keys, free-text error
messages, cookies, `via`, `alt-svc`, `server`, wildcard `x-goog-*` headers, raw project ids or numbers, proxy host or
credentials. Anything failing validation is dropped. Hashes support comparison inside one log; they are not secrecy, because
a low-entropy value such as a project id can be guessed and checked, so do not share the file. A failure inside diagnostics
never changes the request or its result, and with logging off none of this code runs.
