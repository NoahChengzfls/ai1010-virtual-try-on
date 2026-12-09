import json

import httpx
import pytest

from scripts import probe_invalid_request as probe
from vto.config import Settings
from vto.google_api import GoogleClient

ACK = {"VTO_PROBE_ACK": probe.ACK_VALUE}


def settings(tmp_path, **kw):
    return Settings(backend="vertex", project="demo-proj-123", diag_log=str(tmp_path / "d.jsonl"), **kw)


def client(statuses, st, seen=None):
    queue = list(statuses)

    def handler(request):
        if seen is not None:
            seen.append((request.method, str(request.url), json.loads(request.content)))
        code = queue.pop(0)
        if code == "net":
            raise httpx.ConnectError("proxy.internal.example down")
        if code == 200:
            return httpx.Response(200, json={"candidates": []})
        status = {400: "INVALID_ARGUMENT", 403: "PERMISSION_DENIED", 429: "RESOURCE_EXHAUSTED", 500: "INTERNAL"}[code]
        return httpx.Response(code, json={"error": {"code": code, "status": status, "message": "echo ya29.LEAK secret prompt"}})

    return GoogleClient(st, http=httpx.Client(transport=httpx.MockTransport(handler)), token_provider=lambda: "tok")


def go(tmp_path, statuses, **kw):
    st = settings(tmp_path)
    seen = []
    kw.setdefault("environ", ACK)
    report = probe.run(execute=True, settings=st, client=client(statuses, st, seen), sleep=lambda s: None, **kw)
    return report, seen


def test_default_is_a_dry_run_that_sends_nothing(tmp_path):
    st = settings(tmp_path)
    report = probe.run(execute=False, settings=st, client=pytest.fail)  # a client would be unusable if touched
    assert report["mode"] == "dry-run" and "contents" not in report["plan"]["body"]
    assert "demo-proj-123" not in json.dumps(report)


@pytest.mark.parametrize("env,diag,message", [({}, True, "VTO_PROBE_ACK"), ({"VTO_PROBE_ACK": "yes"}, True, "VTO_PROBE_ACK"),
                                              (ACK, False, "VTO_DIAG_LOG")])
def test_execute_needs_all_three_gates(tmp_path, env, diag, message):
    st = settings(tmp_path) if diag else Settings(backend="vertex", project="demo-proj-123")
    with pytest.raises(SystemExit, match=message):
        probe.run(execute=True, settings=st, environ=env, client=pytest.fail)


@pytest.mark.parametrize("n", [0, 7, 100, -1])
def test_hard_request_cap(tmp_path, n):
    with pytest.raises(SystemExit):
        probe.run(execute=False, requests=n, settings=settings(tmp_path))


def test_minimum_interval(tmp_path):
    with pytest.raises(SystemExit):
        probe.run(execute=False, interval=0.5, settings=settings(tmp_path))


def test_only_invalid_generatecontent_posts_are_sent_and_never_more_than_asked(tmp_path):
    report, seen = go(tmp_path, [400, 403, 400, 403, 400, 400], requests=4)
    assert len(seen) == 4 == report["sent"]
    for method, url, body in seen:
        assert method == "POST" and url.endswith(":generateContent") and "contents" not in body and "photo" not in json.dumps(body)
    assert report["sequence"] == ["INVALID_ARGUMENT", "PERMISSION_DENIED", "INVALID_ARGUMENT", "PERMISSION_DENIED"]
    assert report["verdict"] == "mixed_400_403"
    assert "ya29" not in json.dumps(report) and "secret prompt" not in json.dumps(report)


def test_stops_at_first_success(tmp_path):
    report, seen = go(tmp_path, [400, 200, 400, 400], requests=6)
    assert len(seen) == 2 and report["verdict"] == "unexpected_success"


@pytest.mark.parametrize("statuses,sent", [
    ([429, 400, 400, 400, 400, 400], 1),            # rate limit: stop at once
    ([500, 400, 400, 400, 400, 400], 1),            # provider error: stop at once
    (["net", "net", 400, 400, 400, 400], 2),        # two consecutive network failures: stop
    (["net", 400, "net", 400, 400, 400], 6),        # non-consecutive failures do not stop the run
])
def test_stop_rules(tmp_path, statuses, sent):
    report, _ = go(tmp_path, statuses, requests=6)
    assert report["sent"] == sent
    assert "proxy.internal.example" not in json.dumps(report)


@pytest.mark.parametrize("statuses,verdict", [([400, 400, 400], "all_400"), ([403, 403], "all_403"), ([400, 403], "mixed_400_403"), ([403], "inconclusive")])
def test_verdicts(tmp_path, statuses, verdict):
    report, _ = go(tmp_path, statuses, requests=len(statuses))
    assert report["verdict"] == verdict


def test_every_probe_is_recorded_in_the_diagnostic_log(tmp_path):
    go(tmp_path, [400, 403], requests=2)
    rows = [json.loads(l) for l in (tmp_path / "d.jsonl").read_text().splitlines()]
    assert [r["status_code"] for r in rows] == [400, 403] and all(r["inline_images"] == 0 for r in rows)
