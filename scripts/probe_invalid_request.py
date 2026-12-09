"""Bounded, DEFAULT-OFF probe: does the 403 gate act before request validation?

NOT RUN BY THE AUTHOR. Executing it sends a few ``generateContent`` requests with a deliberately invalid body
(no ``contents``) to the configured Vertex endpoint, using your ADC. It cannot ask the model to generate
anything, but zero cost is NOT guaranteed: Google documents neither that rejected requests are free nor that
validation always precedes billing checks. Read docs/probe-plan.md first.

    python -m scripts.preflight_google_readonly ...        # preferred first: truly read-only
    python -m scripts.probe_invalid_request --project ID    # dry-run (default): prints the plan only

To execute, ALL of these are required:
    --execute
    VTO_PROBE_ACK=I_UNDERSTAND_ZERO_COST_IS_NOT_GUARANTEED   (environment variable)
    VTO_DIAG_LOG=<path under private/>                        (so every response is captured safely)
Limits: at most 6 requests (default 4), at least 2 s apart (default 8 s, like the pilot), stops at the first
2xx, at 429, at any 5xx and after 2 consecutive network failures. No retries. No photo, no prompt.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
from dataclasses import replace

from vto import diagnostics
from vto.config import get_settings
from vto.errors import TryOnError
from vto.google_api import GoogleClient

ACK_VALUE = "I_UNDERSTAND_ZERO_COST_IS_NOT_GUARANTEED"
HARD_CAP = 6
DEFAULT_REQUESTS = 4
MIN_INTERVAL_S = 2.0
DEFAULT_INTERVAL_S = 8.0
# Intentionally invalid: ``contents`` is required by generateContent, and the field below is unknown.
# Either way the request must be rejected during validation, before any model runs.
INVALID_BODY = {"vtoProbeIntentionallyInvalid": True}

MEANING = {
    "all_400": "Authorization and the gate passed for each probe. This does NOT show generation would pass: billing or "
               "credit checks may happen after validation.",
    "all_403": "The gate rejects before body validation, independent of content. Prompt, photo and payload size are "
               "ruled out as triggers. The sub-cause (billing, region, account state) is NOT identified.",
    "mixed_400_403": "The gate flaps even for a request that is invalid. The intermittency is independent of payload and "
                     "sits in routing, eligibility evaluation or the network path. Use the diagnostic records to look "
                     "for differences in headers, ErrorInfo and connection reuse.",
    "unexpected_success": "A 2xx came back for an invalid body. Stop. Check Billing reports for a charge and tell the owner.",
    "inconclusive": "Too few usable responses to say anything.",
}


def label(err: TryOnError) -> str:
    """Status label from the classified error. Never includes the server's message text."""
    head = (err.detail or "").split(":", 1)[0].strip()
    if re.fullmatch(r"[A-Z][A-Z_]{2,40}|\d{3}", head):
        return head
    return err.kind


def classify(labels: list[str]) -> str:
    if any(l == "OK" for l in labels):
        return "unexpected_success"
    usable = [l for l in labels if l in ("INVALID_ARGUMENT", "PERMISSION_DENIED", "400", "403")]
    denied = [l for l in usable if l in ("PERMISSION_DENIED", "403")]
    if len(usable) < 2:
        return "inconclusive"
    if len(denied) == len(usable):
        return "all_403"
    if not denied:
        return "all_400"
    return "mixed_400_403"


def plan(settings, n: int, interval: float) -> dict:
    return {"endpoint": f"POST https://{'aiplatform.googleapis.com' if settings.image_location == 'global' else settings.image_location + '-aiplatform.googleapis.com'}"
                        f"/v1/projects/<project#{diagnostics.short_hash(settings.project or '', 8)}>/locations/{settings.image_location}"
                        f"/publishers/google/models/{settings.image_model}:generateContent",
            "body": INVALID_BODY, "requests": n, "interval_s": interval, "hard_cap": HARD_CAP,
            "stops_on": ["first 2xx", "429", "any 5xx", "2 consecutive network failures"],
            "requires": ["--execute", f"VTO_PROBE_ACK={ACK_VALUE}", "VTO_DIAG_LOG set"]}


def run(*, execute: bool, requests: int = DEFAULT_REQUESTS, interval: float = DEFAULT_INTERVAL_S, settings=None,
        client: GoogleClient | None = None, sleep=time.sleep, environ=None) -> dict:
    env = os.environ if environ is None else environ
    settings = settings or replace(get_settings(), backend="vertex")
    if not 1 <= requests <= HARD_CAP:
        raise SystemExit(f"--max-requests must be between 1 and {HARD_CAP}")
    if interval < MIN_INTERVAL_S:
        raise SystemExit(f"--interval must be at least {MIN_INTERVAL_S} seconds")
    report = {"mode": "dry-run", "plan": plan(settings, requests, interval)}
    if not execute:
        return report
    if env.get("VTO_PROBE_ACK") != ACK_VALUE:
        raise SystemExit("Refusing to run: set VTO_PROBE_ACK to the acknowledgement string shown in docs/probe-plan.md")
    if not settings.diag_log:
        raise SystemExit("Refusing to run: set VTO_DIAG_LOG so every response is captured")
    if not settings.project:
        raise SystemExit("Refusing to run: GOOGLE_CLOUD_PROJECT is not set")
    client = client or GoogleClient(settings)
    url = client.image_url()
    labels, network_failures = [], 0
    for i in range(requests):
        if i:
            sleep(interval)
        try:
            client.post(url, INVALID_BODY)
            labels.append("OK")
            break  # a 2xx for an invalid body is unexpected: stop immediately
        except TryOnError as err:
            labels.append(label(err))
            if err.kind in ("timeout", "network"):
                network_failures += 1
                if network_failures >= 2:
                    break
            else:
                network_failures = 0
            if err.kind in ("rate_limit", "provider"):
                break
    verdict = classify(labels)
    report.update(mode="executed", sent=len(labels), sequence=labels, verdict=verdict, meaning=MEANING[verdict],
                  diag_log="written (see VTO_DIAG_LOG)")
    return report


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--execute", action="store_true")
    ap.add_argument("--max-requests", type=int, default=DEFAULT_REQUESTS)
    ap.add_argument("--interval", type=float, default=DEFAULT_INTERVAL_S)
    ap.add_argument("--project")
    args = ap.parse_args(argv)
    settings = replace(get_settings(), backend="vertex")
    if args.project:
        settings = replace(settings, project=args.project)
    print(json.dumps(run(execute=args.execute, requests=args.max_requests, interval=args.interval, settings=settings), indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
