# Test set

Target: **15–20 person/garment pairs**, fixed before the first run and identical for every variant.

**Pre-run adjustment (2026-12-08):** prepare **10 pairs** for the first controlled experiment,
with baseline and improved-prompt outputs for each pair (20 requests). Use one attempt per output
and a $4 run reservation, after the $0.60 smoke-test reservation. Keep $0.40 unallocated within the
$5 total allowance. This smaller sample limits generalization; report actual completion and person
diversity separately. The rubric stays unchanged.

The received archive contains 44 product images, 10 unverified model reference cards, 20 existing
renders and 20 existing videos. Ten tops have been sanitized locally. Existing outputs are reference
assets only, never experimental results. The owner selected real-person inputs, but the reference
cards are excluded at the owner's instruction. The owner supplied original personal photos after
the external-processing disclosure. The final manifest uses one fixed frontal photo of one adult
participant across all 10 garments and both variants. Other poses are not part of this experiment.
The manifest was frozen before generation; SHA-256:
`10861a73feec5438743a0e779ee507911a0fe67404204a27a694f19cae8762c1`.
Ten garments on one participant do not represent ten independent participants. Results cannot establish
general performance across people or poses. No garment dimensions or ground-truth worn photographs are
available, so the test evaluates visual rendering, not size recommendation, physical fit or measurement.

## Where it lives
```
private/eval/                 # git-ignored; local working copies
  manifest.csv                # pair_id, person_file, garment_file, notes
  inputs/                     # the photos
  consent/                    # signed consent notes (if any other person appears)
  runs/<run_id>/              # outputs + results.csv, created by run_eval
```
Copy `evaluation/manifest.example.csv` to `private/eval/manifest.csv` to start.
Disk encryption and OS/cloud backup exclusions have not been verified; git-ignore alone does not
provide encryption or prevent synchronization. The user-supplied original attachment is separate
from these working copies and is not removed by the project's local cleanup.

## What to include
Aim for variety the model will actually find hard, and write it in the `notes` column:
- garments: plain solid colours, stripes/checks, a printed logo or text, a graphic print, different necklines
  and sleeve lengths;
- person photos: different lighting, backgrounds, poses (arms down / crossed), clothing to replace.

## Permission rules (from the proposal)
- Use your own photos, photos of adults who gave **explicit written consent to processing by Google**, or
  licensed stock images whose licence allows this use. Public availability is not permission.
- Garment images: your own product photos or images whose licence allows the use.
- Until `docs/provider.md` "To verify" items are done, use only non-identifying samples.

## Documented in the report (non-identifying)
For each pair: pair_id, garment type, difficulty notes, source category (own / consented / licensed).
No faces, names or file paths are published.

## Deletion
Delete project working copies under `private/eval/` and `private/incoming/` (inputs, outputs,
consent notes and any project-controlled backups) by **2027-01-10**, or earlier on a
participant's request. Keep only `results/` tables (scores, timing, cost, failure kinds).
