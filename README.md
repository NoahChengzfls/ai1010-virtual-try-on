# An Agentic AI Virtual Try-On System for Fashion E-commerce

**AI 1010 semester final project · Honglin Chen**

Upload a photo of a person and a photo of a top; the system generates a preview of that person wearing the
top, and an evaluation harness measures how well it keeps the garment's details and the person's
appearance, plus completion rate, time and cost. The original proposal is in
[`docs/proposal.md`](docs/proposal.md).

> **Status (2026-12-08):** prototype and evaluation tooling validated with 68 offline checks.
> Real-person pilot: **11 saved images / 20 planned requests**, 8 provider access errors and 1 unknown
> outcome after interruption. Three garments have both prompt variants. Total testing reservations:
> **$4.60 / $5**. See [`results/20261208-real-person`](results/20261208-real-person).
> **Human blind ratings are pending; no prompt-quality winner is claimed.**

## How it works
- **Image model:** `gemini-3.1-flash-image` on Google Cloud Vertex AI.
- **Video (demo extension, not evaluated):** `veo-3.1-fast-generate-001` turns a try-on result into a 4-second clip.
- **Comparison:** `baseline` (one-sentence instruction) vs `improved_prompt` (detailed preservation
  instruction). Same inputs, model, image size, seed and aspect ratio; only the instruction text differs.
  `improved_preprocess` (garment crop + person padding) is ready as a second comparison if time allows.
- Details: [`docs/spec.md`](docs/spec.md) · rubric: [`docs/rubric.md`](docs/rubric.md) ·
  provider terms: [`docs/provider.md`](docs/provider.md) · test set: [`docs/test-set.md`](docs/test-set.md)

## Run it

```bash
pip install -r requirements.txt
cp .env.example .env            # VTO_BACKEND=mock by default: no photo leaves the computer
uvicorn app.server:app --host 127.0.0.1 --port 8000
# open http://127.0.0.1:8000
python -m pytest -q             # offline tests
```

### Switch to the real model (Vertex AI)
1. In Google Cloud: use the course project and enable the **Agent Platform API** (formerly Vertex AI).
   This course has a **US$5 total testing limit**; use existing trial credit without upgrading the account.
2. Install the gcloud CLI and run `gcloud auth application-default login`.
3. In `.env`: `VTO_BACKEND=vertex` and `GOOGLE_CLOUD_PROJECT=<your project id>`.
4. Check access with no photo of anyone: `python -m scripts.smoke_test` (≈$0.07; add `--video` to also
   test Veo, ≈$0.32 more). It saves a generated t-shirt to `private/smoke/`, usable as a garment image.
5. Complete the "To verify" items in [`docs/provider.md`](docs/provider.md) before uploading identifiable photos.

Indicative cost: about $0.07 per image and $0.32 per 4-second video. Actual billing may include
failed, retried or additional output tokens. `--max-cost` reserves $0.20 per allowed attempt by default,
including failures, and stops before starting an unaffordable pair. It is a per-run guard, not a Cloud
billing cap. The shared $5 allowance also covers smoke tests and videos; see
[`docs/validation.md`](docs/validation.md). A 20-pair run may stop early under this conservative guard.

Windows: create a virtual environment with `python -m venv .venv`, install with
`.\.venv\Scripts\python.exe -m pip install -r requirements.txt`, then use that Python executable
instead of `python` in the commands below. Run the server with
`.\.venv\Scripts\python.exe -m uvicorn app.server:app --host 127.0.0.1 --port 8000`.

## Evaluation workflow

```bash
# 1. put 15–20 pairs in private/eval/ (git-ignored), see docs/test-set.md
python -m evaluation.run_eval --manifest private/eval/manifest.csv \
    --variants baseline improved_prompt --max-cost 4
# 2. hide which variant made which image
python -m evaluation.make_blind_sheet private/eval/runs/<run_id>
# 3. open private/eval/runs/<run_id>/blind/rating.html, score, Export CSV (ideally a 2nd rater too)
# 4. un-blind and compare; writes non-identifying tables to results/<run_id>/
python -m evaluation.analyze private/eval/runs/<run_id> \
    --ratings private/eval/runs/<run_id>/blind/ratings_R1.csv
```

Every request is logged, including failures, so completion rates reflect all results.
Each run also records input hashes and completion/budget-stop status. Reports reject missing,
out-of-range, duplicate or unknown blind ratings. Mock reports are explicitly labeled as offline checks.

## Privacy controls
- EXIF/GPS and all other metadata are removed before anything is sent.
- The web app processes photos in memory, writes nothing to disk, keeps no session state, and requires a
  consent tick; **Clear** removes inputs and outputs from the page.
- API credentials stay in server-side environment variables; `.env`, photos, outputs, consent records and
  `private/` are git-ignored.
- The page states which provider receives the photos, its training/retention terms and the cost before upload.
- Evaluation photos are deleted by 2027-01-10. Deleting locally does not delete Google's copies.

## Repository layout
```
vto/            core: sanitising, preprocessing, prompts, providers (Gemini, Veo, mock), pipeline
app/            FastAPI server + single-page UI
evaluation/     run_eval, make_blind_sheet, analyze
docs/           proposal, spec, rubric, provider disclosure, test set, AI-assistance log
tests/          offline tests (no network)
```

## Plan (from the project-board submission)
| Day | Planned | Status |
|---|---|---|
| Dec 8 | spec, provider, API access & terms, test images, freeze rubric | spec ✓ provider ✓ Cloud project ✓ rubric frozen ✓ · smoke test, test images, 2 terms items: in progress |
| Dec 9 | interface + workflow, failure handling, baseline results | code ✓ · baseline run: to do |
| Dec 10 | one improvement, same inputs, compare | code ✓ · run + rating: to do |
| Dec 11 | verify, limitations, AI-assistance log, report, demo; submit 11:59 p.m. CT | to do |

The prototype visualises appearance only; it does not establish fit, sizing accuracy or an effect on
return rates. AI assistance is logged in [`docs/ai-assistance.md`](docs/ai-assistance.md).
