# Test set

Target: **15–20 person/garment pairs**, fixed before the first run and identical for every variant.

## Where it lives
```
private/eval/                 # git-ignored; local only, encrypted disk, no cloud sync
  manifest.csv                # pair_id, person_file, garment_file, notes
  inputs/                     # the photos
  consent/                    # signed consent notes (if any other person appears)
  runs/<run_id>/              # outputs + results.csv, created by run_eval
```
Copy `evaluation/manifest.example.csv` to `private/eval/manifest.csv` to start.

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
Delete `private/eval/` (inputs, outputs, consent notes and any backups) by **2027-01-10**, or earlier on a
participant's request. Keep only `results/` tables (scores, timing, cost, failure kinds).
