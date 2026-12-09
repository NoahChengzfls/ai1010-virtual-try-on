# Evaluation summary — run `20261209T002431914489Z_vertex`

Model `gemini-3.1-flash-image` via `vertex`, seed 42, 10 test pairs, code `00065a0`.

Run status: **complete_with_unresolved_request**, 20/20 requests recorded. Budget reserved: $4.00. Costs estimate successful responses only; billing for failed/retried calls may differ.

## Completion, time and cost (all requests)

| variant         |   requests |   completed |   median_latency_s |   mean_latency_s |   total_cost_usd |   retries |   completion_rate |
|:----------------|-----------:|------------:|-------------------:|-----------------:|-----------------:|----------:|------------------:|
| baseline        |         10 |           6 |              7.937 |            6.736 |            0.409 |         0 |               0.6 |
| improved_prompt |         10 |           5 |              7.389 |            4.915 |            0.341 |         0 |               0.5 |

## Failures by kind

| variant         | error_kind          |   count |
|:----------------|:--------------------|--------:|
| baseline        | auth                |       3 |
| baseline        | interrupted_unknown |       1 |
| improved_prompt | auth                |       5 |

## Quality (blind ratings, 1–5; mean / sd / n per variant)

_none_

## Paired comparison (pairs where both variants produced an image)

_none_

## Inter-rater agreement

_none_

_Small test set: treat p-values as descriptive. Failed generations are excluded from quality means but counted in completion and usable rates._
