# Use of AI assistants

The course asks for AI assistance to be documented. Keep this log current.

| Date | Tool | What it did | What I checked or changed |
|---|---|---|---|
| 2026-12-08 | Claude (Anthropic), coding agent | Researched provider options and Google's published prices and terms; wrote the initial code (`vto/`, `app/`, `evaluation/`), tests and docs on branch `prototype` | _fill in: what you reviewed, ran and changed_ |

## Not AI-generated
No real test set, human ratings or final conclusions exist yet. Offline unit-test fixtures are synthetic
and are not experimental evidence. If synthetic model-generated images enter the final dataset, label
their provenance and report their limitations separately. Human consent and ratings must not be invented.

## Additional development assistance
On 2026-12-08, Codex inspected the prototype, enabled the Google Cloud model API with the student's
permission, installed a local Windows environment, fixed authentication/proxy dependencies, added
conservative attempt reservations and input hashes, and made rating validation reject incomplete or
invalid data. Codex checked official provider retention documentation and ran automated regression
tests. These automated checks do not substitute for the student's own review or human evaluation.

## PerFit
No PerFit code is used in this repository. If any is added later, list it here with what it does,
so it is clearly separated from work done for this course.
