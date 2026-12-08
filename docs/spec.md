# Specification

## Goal
Given a photo of a person and a photo of a top, produce a preview of that person wearing the top, and
measure how reliably the result preserves (a) the garment's colour, pattern and shape and (b) the person's
appearance, along with completion rate, time and cost.

## Scope
- In: tops; clear, front-facing photos of one adult; JPEG/PNG/WebP up to 15 MB.
- Out: bottoms, dresses, multiple people, fit or size accuracy, effect on returns.
- Demo extension (not evaluated): a 4-second video of the try-on result with Veo.

## Workflow
1. **Sanitise** each upload (`vto/images.py`): decode, apply EXIF rotation, flatten to RGB, cap the long
   side at 2048 px, rebuild from pixels so all metadata (incl. GPS) is dropped. Reject unreadable, tiny or
   unsupported files before anything is sent.
2. **Aspect ratio**: the nearest supported ratio to the original person photo; identical for all variants.
3. **(Variant) preprocessing** (`vto/preprocess.py`): crop the garment to its bounding box on white; pad the
   person photo to the target ratio without cropping.
4. **Generate** (`vto/providers/gemini_image.py`): one `generateContent` call with
   `[label, person, label, garment, instruction]`, fixed model, image size and seed.
5. **Handle failures** (`vto/errors.py`, `vto/pipeline.py`): every failure is classified
   (input, moderation, no_image, auth, config, quota, rate_limit, timeout, provider, network). Transient
   kinds (rate_limit, provider, network, no_image) are retried once with back-off; others are reported
   immediately with a plain-language message. Failed calls cost nothing in the estimate.
6. **Record**: variant, prompt version, model, latency, attempts, estimated cost, error kind.

## Variants (one change at a time)
| Variant | Instruction | Preprocessing | Purpose |
|---|---|---|---|
| `baseline` | `baseline-v1` (one sentence) | no | reference |
| `improved_prompt` | `detailed-v1` (what to keep, what to copy) | no | **main comparison** |
| `improved_preprocess` | `baseline-v1` | yes | second comparison if time allows |

Instructions live in `vto/prompts.py` and are versioned; never edit a version after evaluation starts.

## Interface
Local web page (`app/`): upload two photos, see the data-handling notice and estimated cost, tick consent,
generate, download, optionally make a video, Clear. Binds to 127.0.0.1 only.

## Evaluation
See `docs/rubric.md` and `docs/test-set.md`. Pipeline: `run_eval` → `make_blind_sheet` → rate →
`analyze`. Outputs: completion/time/cost per variant, failure counts, blind quality scores, paired
comparison with win/tie/loss and Wilcoxon, inter-rater agreement.

## Known limitations
- A general image model, not a dedicated try-on model: it may restyle the person or scene.
- Seeds do not guarantee identical images across calls.
- Small test set: results are descriptive, not statistically conclusive.
- Cost is an estimate from published prices; the Cloud bill is authoritative.
