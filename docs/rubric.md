# Scoring rubric — v1 (DRAFT, freeze before the first evaluation run)

> Status: drafted 2026-12-08. **Freeze it** by changing the line below to "Frozen on <date>" and committing,
> *before* any evaluation output is generated. After that, do not edit it; if it must change, add a v2 and say
> in the report which version each result used.
>
> Frozen on: _not yet_

Each successful output is scored on four criteria, 1–5, by looking at it **next to the two inputs**. Score
what you see, not what you expect a variant to do. Raters do not know which workflow made an output
(see `evaluation/make_blind_sheet.py`).

## 1. Garment colour (`garment_color`)
| Score | Meaning |
|---|---|
| 5 | Colour and shade match the garment photo; differences only from the person photo's lighting. |
| 4 | Small shade shift (slightly lighter/darker/warmer) that a shopper would still accept. |
| 3 | Noticeable shift, but clearly the same colour family. |
| 2 | Different shade a shopper would complain about (e.g. navy → royal blue). |
| 1 | Wrong colour, or the garment was not changed at all. |

## 2. Pattern, print and shape (`garment_pattern_shape`)
Covers prints, stripes, logos and text, neckline, sleeve length, length and cut.
| Score | Meaning |
|---|---|
| 5 | All visible details reproduced; text/logos legible and correct. |
| 4 | One minor detail off (e.g. slightly different stripe spacing, logo slightly blurred). |
| 3 | Recognisably the same garment, but one clear error (wrong neckline, sleeve length, logo garbled). |
| 2 | Several errors; looks like a similar but different product. |
| 1 | A different garment, or the original top is still worn. |

## 3. Person consistency (`person_consistency`)
Face and identity, skin tone, hair, body shape, pose, hands, lower-body clothing, background.
| Score | Meaning |
|---|---|
| 5 | Same person and scene; only the top changed. |
| 4 | Small unintended change (background detail, hair strand, slight body-shape change). |
| 3 | Clear unintended change in one area (face looks slightly different, pose shifted, background altered). |
| 2 | Identity is doubtful or several areas changed. |
| 1 | A different person or a different scene. |

## 4. Artifacts (`artifacts`) — 5 means none
| Score | Meaning |
|---|---|
| 5 | No visible artifacts. |
| 4 | Minor artifact only noticed on close inspection (soft edge, small seam glitch). |
| 3 | Visible artifact at normal viewing (blurry patch, odd fold, wrong shadow). |
| 2 | Obvious defect (warped hand, melted fabric, duplicated limb part). |
| 1 | Image is broken or unusable. |

## Overall usability (`usable`, yes/no)
"Would this be acceptable as a shopping preview on a store website?" Answer independently of the scores.

## Operational measures (recorded automatically, not scored)
- **Completion rate**: requests that returned an image ÷ all requests, failures by kind.
- **Processing time**: wall-clock seconds per request including any retry.
- **Cost**: estimated USD from the provider's published prices and returned token counts.

## Rules
- Score every output in `rating.html`; do not skip hard ones.
- Do not look at `key.csv` until all ratings are exported.
- A second rater (a classmate) scores the same sheet independently if possible; agreement is reported.
