# Model provider disclosure

The proposal commits to documenting the provider, access, cost, training use, retention and deletion
**before the first external upload**. Facts below come from Google's public pages, read on 2026-12-08.
Anything marked **To verify** must be checked in the actual Google Cloud account before uploading
identifiable photos.

## What is used

| | Image try-on | Video (demo extension only) |
|---|---|---|
| Model | `gemini-3.1-flash-image` (Nano Banana 2) | `veo-3.1-fast-generate-001` |
| Service | Google Cloud **Vertex AI** (`VTO_BACKEND=vertex`) | Vertex AI only |
| Endpoint | `…/publishers/google/models/gemini-3.1-flash-image:generateContent` (location `global`) | `…/veo-3.1-fast-generate-001:predictLongRunning` + `:fetchPredictOperation` (location `us-central1`) |
| What is sent | the sanitised person photo, the sanitised garment photo, the text instruction | the generated try-on image and a text prompt |
| Settings held fixed | 1K output, seed 42, aspect ratio from the person photo | 4 s, 720p, no audio, 9:16 or 16:9 |
| Published price | $0.067 per 1K output image + $0.50 per 1M input tokens | $0.08 per second (720p, video only) → $0.32 per clip |
| Launch stage | listed on the Gemini image-generation page as the general-purpose model | GA, released 2025-11-17, retirement "May 4, 2027 or later" |

Why Vertex rather than an AI Studio key: Google's notes say `-001` Veo model IDs are not served on the Gemini
Developer API and the Veo 3.1 previews there were shut down on 2026-10-22, so the requested video model
needs Vertex. Using Vertex for both keeps one account and one bill. The code also supports
`VTO_BACKEND=gemini_api` for images only.

## Access
- A Google Cloud project with billing enabled and the Vertex AI API turned on.
- Authentication on the server only: `gcloud auth application-default login` (or a `VERTEX_API_KEY` in
  `.env`). Credentials never reach the browser or GitHub (`.env` is git-ignored).
- The Gemini API terms require users to be 18 or older.

## Training use, retention, deletion
- **Paid Gemini API** (terms page): Google does not use prompts (including uploaded images) or responses to
  improve its products; it logs them for a limited, unstated period only to detect Prohibited Use Policy
  violations; data may be stored transiently or cached in any country. The image-generation pricing table
  confirms "Used to improve our products: No" for the paid tier. Gemini image models have no free tier.
- **Vertex AI / Agent Platform**: Google states it does not train or fine-tune managed models on customer
  data without permission. Its policy for Google models outside the Frontier/Advanced AI categories
  allows flagged prompts to be retained for abuse review for **up to 90 days**, including review by
  authorized staff. No account-specific logging exemption has been verified for this course project.
- **Caching**: supported Gemini models cache data by default for up to 24 hours. With a global endpoint,
  requests and cached data can be served from any region. A successful project `cacheConfig` read on
  2026-12-08 returned `retentionType: DURABLE` without `disableCache`, consistent with the enabled default.
  No cache-setting change was made. This project does not claim zero retention or US-only processing.
- No grounding, Interactions API storage, explicit cache creation or request-response logging is
  requested by this code. Project-level settings can still affect provider retention.
- **This app**: processes photos in memory, writes nothing to disk, keeps no session state. Clear in the
  page removes everything the app holds. Evaluation images are stored only in `private/` (git-ignored) and
  are deleted by **2027-01-10** (30 days after submission).
- **Deleting here does not delete Google's copies.** Provider-side copies follow Google's retention above.
- All generated images and videos carry an invisible **SynthID** watermark.

## Decision
Identifiable photos are uploaded only after the "To verify" items are checked and recorded here.
Until then, use only object-only smoke tests or clearly synthetic people. Face cropping alone does not
guarantee anonymity, and a stock license alone does not establish consent for external model processing.
Record the date and what was checked:

| Date | Checked by | Item | Result |
|---|---|---|---|
| 2026-12-08 | Codex, official Google docs | Published abuse-logging policy | Up to 90 days for flagged prompts; account exemption unverified |
| 2026-12-08 | Codex, Cloud console | Agent Platform API | Enabled; account remains on free trial |
| 2026-12-08 | Codex | Live object-only smoke checks | One image + one video succeeded; approx. $0.387 estimate; $0.60 reserved; no Cloud budget alert configured |
| 2026-12-08 | Codex, authenticated API GET | Project cache configuration | DURABLE default; not disabled |
| Pending | | Account-specific abuse-logging exemption | None verified; disclose the published retention policy before identifiable uploads |

The evaluation runner reserves funds for every allowed attempt, including failed calls, and stops before
starting a pair it cannot cover. This is a conservative local estimate, **not a Cloud billing hard cap**.
Its limit covers one run, not other scripts or repeated runs; maintain a shared testing ledger. A Cloud
budget alert is a notification, not a spending stop. Do not run the live web demo unattended.

## Sources
- Google data governance: https://docs.cloud.google.com/gemini/platform/resources/zero-data-retention
- Google abuse monitoring: https://docs.cloud.google.com/gemini-enterprise-agent-platform/models/abuse-monitoring
- Gemini API pricing: https://ai.google.dev/gemini-api/docs/pricing
- Gemini API terms: https://ai.google.dev/gemini-api/terms
- Nano Banana image generation: https://ai.google.dev/gemini-api/docs/image-generation
- Vertex AI pricing (Veo 3.1 Fast, Gemini 3.1 Flash Image): https://cloud.google.com/vertex-ai/generative-ai/pricing
- Veo 3.1 model card: https://docs.cloud.google.com/vertex-ai/generative-ai/docs/models/veo/3-1-generate
- Veo image-to-video: https://docs.cloud.google.com/vertex-ai/generative-ai/docs/video/generate-videos-from-an-image
