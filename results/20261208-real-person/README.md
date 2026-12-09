# Real-person pilot: generation complete, human evaluation pending

The system saved **11 images from 20 planned requests**: baseline 6/10, detailed prompt 5/10.
Eight requests returned a Google `PERMISSION_DENIED` message requiring an eligible paid billing
account in a supported region; this message does not establish the underlying cause. One request
had an unknown outcome when automatic approval review interrupted the session. It was never retried.
The account was not upgraded. No human quality scores or prompt-winner claims are available.

## What was compared

One consenting adult owner supplied a frontal photo, reused across ten upper-body garment images.
Archive model reference cards and existing renders/videos were excluded. The person and garment
images, model (`gemini-3.1-flash-image`), 1K output, seed 42 and aspect ratio were fixed. Only the
instruction changed: a short baseline versus explicit garment/detail and person/scene preservation.
The original 15-20-pair target was reduced to ten before generation to fit the $5 total allowance.
The manifest and input hashes were frozen before the run. Photos and the blind key remain private.

## Interruption and continuation

Two outputs were saved before an approval block concerning an additional Microsoft telemetry
connection. After disclosure that its payload was unverified, the owner explicitly permitted that
connection and continuation. The third reserved slot was recorded as `interrupted_unknown` with
blank latency, zero **known** response-cost estimate and its full $0.20 reservation retained.
The remaining 17 slots were processed once each. The zero is not evidence the unknown slot was free.

Continuation added Google HTTPS destination checks, disabled HTTP redirects and verified unchanged
manifest, inputs, model settings and prompts. Those transport changes do not establish what host
telemetry contains. `code_integrity.json` records code provenance; the earlier two-output checkpoint
is retained separately. No outputs were excluded because of their appearance.

## Interpreting the numbers

The achieved image availability is **55% of planned slots**. There are **three complete garment
pairs**, all remaining visual comparisons must acknowledge unmatched outputs. The latency table
includes fast access errors and excludes the unknown latency, so its means must not be presented
as comparative image-generation speed. Provider access failures do not prove poor prompt quality.

The private blind page includes all eleven successful outputs, each shown alongside its inputs,
under randomized IDs. Four 1-5 criteria and an independent usability judgment follow the frozen
rubric. No scores have been invented. Human ratings must be completed before quality analysis.

## Cost and limits

Evaluation reservation: **$4.00**; smoke-check reservation: **$0.60**; total **$4.60 / $5**.
Successful-response estimates are $0.74994 for evaluation and $1.136962 including smoke checks.
These are not billing totals: unknown/failure charges and unrecorded text/thinking usage may differ.

One person in one pose cannot establish general performance across users, bodies or environments.
There are no garment dimensions or true worn-photo references, so outputs cannot validate physical
fit or size recommendations. With three matched garments, any later paired statistics are exploratory.
The system implements a prompt comparison and deterministic orchestration, not an autonomous
quality critic that learns to select or retry outputs. Video was tested only on a person-free shirt.
