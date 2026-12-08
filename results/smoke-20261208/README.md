# Live smoke checks — December 8, 2026

Both external model integrations returned valid media. These checks used a generated product image
with **no person or private photograph**; they do not measure virtual try-on quality.

| Check | Model | Result | Measured latency | Indicative cost |
|---|---|---|---:|---:|
| Text to product image | `gemini-3.1-flash-image` | 1024 x 1024 PNG | 20.3 s | $0.067022 |
| Product image to video | `veo-3.1-fast-generate-001` | MP4; container confirms 4.0 s, 1280 x 720 | 38.2 s | $0.32 |

One generation submission per check, with no generation retries. Total indicative cost: **$0.387022**;
total budget reserved: **$0.60** of the $5 authorization. Prices are estimates, not a verified invoice;
the first script did not retain output text/thinking usage. No human ratings or comparative quality
conclusions are reported. Polling a submitted video operation was not counted as another generation.

The JSON receipts record model IDs, timings, settings and output hashes. Media remain local under
`private/smoke/` and are excluded from Git. Credentials are also excluded. The project cache setting
was read successfully and returned the DURABLE default; no zero-retention claim is made.

Next: select and document the test-image source, freeze the manifest, run both variants on the same
inputs within the remaining evaluation allocation, and obtain human blind ratings.
