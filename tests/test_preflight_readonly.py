import json
import subprocess
import sys

import httpx
import pytest

from scripts import preflight_google_readonly as pf

PROJECT = "demo-secret-proj-42"
ACCOUNT = "billingAccounts/0A1B2C-3D4E5F-6A7B8C"
TOKEN = "ya29.TOKEN-CANARY-NEVER-PRINT"
DISPLAY = "Acme Secret Billing Name"
NUMBER = "987654321098"
FORBIDDEN = ("generatecontent", "predict", "counttokens", ":enable", ":disable", "setiampolicy", "updatebillinginfo")


class Server:
    """Records every request and answers like the documented read-only APIs."""

    def __init__(self, overrides=None, quota_pages=1):
        self.seen, self.overrides, self.quota_pages = [], overrides or {}, quota_pages

    def __call__(self, request: httpx.Request) -> httpx.Response:
        path = request.url.path
        self.seen.append((request.method, request.url.host, path, request.url.query.decode()))
        assert request.headers["authorization"] == f"Bearer {TOKEN}"
        for key, response in self.overrides.items():
            if key in path:
                return response(request) if callable(response) else response
        if path == f"/v1/projects/{PROJECT}":
            return httpx.Response(200, json={"projectId": PROJECT, "projectNumber": NUMBER, "lifecycleState": "ACTIVE",
                                             "createTime": "2026-12-08T01:02:03.000Z", "parent": {"type": "organization", "id": "1"}})
        if path.endswith(":testIamPermissions"):
            body = json.loads(request.content)
            return httpx.Response(200, json={"permissions": [p for p in body["permissions"] if p != "aiplatform.endpoints.predict"]})
        if path.endswith("/billingInfo"):
            return httpx.Response(200, json={"name": f"projects/{PROJECT}/billingInfo", "projectId": PROJECT,
                                             "billingAccountName": ACCOUNT, "billingEnabled": True})
        if path == f"/v1/{ACCOUNT}":
            return httpx.Response(200, json={"name": ACCOUNT, "open": True, "displayName": DISPLAY})
        if path.endswith("/services/aiplatform.googleapis.com"):
            return httpx.Response(200, json={"name": f"projects/{NUMBER}/services/aiplatform.googleapis.com", "state": "ENABLED"})
        if path.endswith("/consumerQuotaMetrics"):
            page = int(dict(httpx.QueryParams(request.url.query.decode())).get("pageToken", "0") or 0)
            nxt = {"nextPageToken": str(page + 1)} if page + 1 < self.quota_pages else {}
            return httpx.Response(200, json={"metrics": [
                {"metric": "aiplatform.googleapis.com/generate_content_requests_per_minute_per_project_per_base_model",
                 "consumerQuotaLimits": [{"unit": "1/min/{project}/{base_model}", "quotaBuckets": [
                     {"effectiveLimit": "0", "defaultLimit": "60"}, {"effectiveLimit": "9", "dimensions": {"base_model": "x"}}]}]},
                {"metric": "aiplatform.googleapis.com/unrelated_metric", "consumerQuotaLimits": []}], **nxt})
        if "/publishers/google/models/" in path:
            return httpx.Response(200, json={"name": "publishers/google/models/gemini-3.1-flash-image", "launchStage": "GA", "versionId": "default"})
        return httpx.Response(404, json={"error": {"code": 404, "status": "NOT_FOUND", "message": "x"}})


def execute(server=None, **kw):
    server = server or Server()
    http = httpx.Client(transport=httpx.MockTransport(server))
    report = pf.run(PROJECT, execute=True, http=http, token_provider=lambda: (TOKEN, FakeCreds()), **kw)
    return report, server


class FakeCreds:
    quota_project_id = PROJECT


def everything(report) -> str:
    return pf.render(report) + json.dumps(report, sort_keys=True)


def test_dry_run_default_loads_nothing_and_prints_no_project_id():
    out = subprocess.run([sys.executable, "-c", (
        "import sys, scripts.preflight_google_readonly as m;"
        f"r = m.run('{PROJECT}', execute=False); text = m.render(r);"
        "print('google.auth' in sys.modules, 'httpx' in sys.modules, 'dry-run' in text, "
        f"'{PROJECT}' in text)")], capture_output=True, text=True, cwd=".")
    assert out.stdout.split() == ["False", "False", "True", "False"], out.stderr


def test_main_without_execute_is_a_dry_run(capsys, monkeypatch):
    monkeypatch.setattr(pf, "_adc_token", lambda: pytest.fail("credentials must not load in a dry run"))
    assert pf.main(["--project", PROJECT]) == 0
    assert "mode=dry-run" in capsys.readouterr().out


def test_endpoint_table_is_read_only_and_bounded():
    assert {e.method for e in pf.ENDPOINTS} == {"GET", "POST"}
    assert [e.id for e in pf.ENDPOINTS if e.method == "POST"] == ["iam_test"]
    assert sum(e.max_calls for e in pf.ENDPOINTS) <= pf.MAX_REQUESTS
    for e in pf.ENDPOINTS:
        assert e.host in pf.HOSTS
        template = (e.path + e.query).lower()
        assert not any(f in template for f in pf.FORBIDDEN_FRAGMENTS), e.id
        assert not any(f in template for f in FORBIDDEN)
    assert "aiplatform.endpoints.predict" in pf.IAM_PERMISSIONS  # a permission name is allowed in a body, never a path


def test_executed_run_only_makes_the_documented_requests_and_prints_nothing_sensitive():
    report, server = execute(expect_last4="7b8c")
    methods = [(m, h) for m, h, _, _ in server.seen]
    assert 0 < len(server.seen) == report["requests_made"] <= pf.MAX_REQUESTS
    assert methods.count(("POST", "cloudresourcemanager.googleapis.com")) == 1
    assert all(m == "GET" for m, h in methods if h != "cloudresourcemanager.googleapis.com")
    for _, host, path, query in server.seen:
        assert host in pf.HOSTS
        assert not any(f in (path + query).lower() for f in FORBIDDEN), path
    text = everything(report)
    for secret in (TOKEN, PROJECT, NUMBER, DISPLAY, ACCOUNT, "0A1B2C", "3D4E5F", "Bearer"):
        assert secret not in text, secret
    checks = report["checks"]
    assert checks["billing_info"]["billing_enabled"] is True and checks["billing_info"]["linked_account"]["last4"] == "7B8C"
    assert checks["billing_account"]["open"] is True and checks["billing_account"]["link_consistent"] is True
    assert checks["billing_account"]["matches_expected_last4"] is True
    assert checks["service_state"]["state"] == "ENABLED"
    assert checks["project"]["created_date"] == "2026-12-08" and checks["project"]["parent_type"] == "organization"
    assert checks["iam_test"]["permissions"]["aiplatform.endpoints.predict"] is False
    assert checks["quota_metrics"]["matched"] == 1 and checks["quota_metrics"]["zero_effective_limit"]
    assert report["credentials"]["quota_project_matches_target"] is True
    assert any("effective limit 0" in f for f in report["findings"])
    assert any("aiplatform.endpoints.predict" in f for f in report["findings"])


def test_wrong_expected_last4_is_reported_as_false():
    report, _ = execute(expect_last4="ZZZZ")
    assert report["checks"]["billing_account"]["matches_expected_last4"] is False


@pytest.mark.parametrize("response,status", [
    (httpx.Response(403, json={"error": {"code": 403, "status": "PERMISSION_DENIED", "message": "secret echo ya29.LEAK my-key",
                                         "details": [{"@type": "type.googleapis.com/google.rpc.ErrorInfo", "reason": "SERVICE_DISABLED",
                                                      "domain": "googleapis.com", "metadata": {"consumer": "projects/1"}}]}}), "api_disabled"),
    (httpx.Response(403, json={"error": {"code": 403, "status": "PERMISSION_DENIED", "message": "Permission 'x.y.z' denied on resource"}}), "denied"),
    (httpx.Response(401, json={"error": {"code": 401, "status": "UNAUTHENTICATED", "message": "ya29.LEAK"}}), "unauthenticated"),
    (httpx.Response(404, json={}), "not_found"),
    (httpx.Response(500, text="<html>ya29.LEAK</html>"), "error"),
    (httpx.Response(302, headers={"location": "https://evil.example/ya29.LEAK"}), "redirect_refused"),
])
def test_failures_are_classified_without_message_text(response, status):
    server = Server({"/billingInfo": response})
    report, _ = execute(server)
    assert report["checks"]["billing_info"]["status"] == status
    assert report["checks"]["billing_account"]["status"] == "skipped"
    assert "LEAK" not in everything(report) and "evil.example" not in everything(report)
    assert not any(h == "evil.example" for _, h, _, _ in server.seen)  # redirects are never followed


def test_network_failure_reports_class_only_and_other_steps_still_run():
    def boom(request):
        raise httpx.ConnectError("connect to proxy.internal.example:1080 failed")

    report, server = execute(Server({"/consumerQuotaMetrics": boom}))
    assert report["checks"]["quota_metrics"] == {"status": "error", "http": None, "exception": "ConnectError"}
    assert report["checks"]["publisher_model"]["status"] == "ok"
    assert "proxy.internal.example" not in everything(report)


def test_quota_pagination_is_capped():
    report, server = execute(Server(quota_pages=50))
    pages = [s for s in server.seen if s[2].endswith("/consumerQuotaMetrics")]
    assert len(pages) == pf.QUOTA_PAGE_LIMIT and report["checks"]["quota_metrics"]["truncated"] is True
    assert report["requests_made"] <= pf.MAX_REQUESTS


@pytest.mark.parametrize("junk", [[], "text", None, 5, {"metrics": "x"}, {"metrics": [None, 3, {"metric": 5}]},
                                  {"permissions": "all"}, {"state": ["A"]}, {"billingEnabled": "true", "billingAccountName": 7}])
def test_hostile_response_shapes_never_crash_or_leak(junk):
    server = Server({"/v1/projects": lambda r: httpx.Response(200, json=junk)})
    report, _ = execute(server)
    assert report["mode"] == "executed" and "findings" in report


def test_project_id_with_forbidden_looking_words_is_allowed_but_templates_are_not():
    http = httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(200, json={"state": "ENABLED"})))
    guard = pf.Guard(http, {"Authorization": "Bearer t"})
    name = "my-predict-delete-app"
    url = f"https://serviceusage.googleapis.com/v1/projects/{name}/services/aiplatform.googleapis.com"
    assert guard.send(pf.BY_ID["service_state"], url, variables=(name,)).status_code == 200
    with pytest.raises(pf.GuardError):  # same URL without declaring the variable fails closed
        pf.Guard(http, {}).send(pf.BY_ID["service_state"], url)


@pytest.mark.parametrize("endpoint_id,url,body,why", [
    ("service_state", "https://evil.example/v1/projects/abcde1/services/aiplatform.googleapis.com", None, "host"),
    ("service_state", "http://serviceusage.googleapis.com/v1/projects/abcde1/services/aiplatform.googleapis.com", None, "scheme"),
    ("service_state", "https://serviceusage.googleapis.com/v1/projects/abcde1/services/aiplatform.googleapis.com/x", None, "path"),
    ("project", "https://cloudresourcemanager.googleapis.com/v1/projects/abcde1/../x", None, "path traversal"),
    ("project", "https://cloudresourcemanager.googleapis.com/v1/projects/abcde1:generateContent", None, "path"),
    ("iam_test", "https://cloudresourcemanager.googleapis.com/v1/projects/abcde1:testIamPermissions", {"permissions": ["*"]}, "body"),
    ("iam_test", "https://cloudresourcemanager.googleapis.com/v1/projects/abcde1:testIamPermissions", None, "body"),
    ("service_state", "https://user@serviceusage.googleapis.com/v1/projects/abcde1/services/aiplatform.googleapis.com", None, "userinfo"),
    ("service_state", "https://serviceusage.googleapis.com:8443/v1/projects/abcde1/services/aiplatform.googleapis.com", None, "port"),
])
def test_guard_refuses_unapproved_requests(endpoint_id, url, body, why):
    def unexpected(request):
        pytest.fail(f"request must not be sent ({why})")

    guard = pf.Guard(httpx.Client(transport=httpx.MockTransport(unexpected)), {})
    with pytest.raises(pf.GuardError):
        guard.send(pf.BY_ID[endpoint_id], url, body, variables=("abcde1",))


def test_guard_refuses_a_generation_endpoint_even_if_someone_adds_it():
    rogue = pf.Endpoint("rogue", "POST", "aiplatform.googleapis.com",
                        "/v1/projects/{project}/locations/global/publishers/google/models/{model}:generateContent", "x", "x")
    guard = pf.Guard(httpx.Client(transport=httpx.MockTransport(lambda r: pytest.fail("sent"))), {})
    with pytest.raises(pf.GuardError):
        guard.send(rogue, "https://aiplatform.googleapis.com/v1/projects/abcde1/locations/global/publishers/google/models/gemini-3.1-flash-image:generateContent", {})
    with pytest.raises(pf.GuardError):  # a table entry whose template contains a forbidden fragment is refused too
        guard.send(pf.Endpoint("project", "GET", "cloudresourcemanager.googleapis.com", "/v1/projects/{project}:predict", "x", "x"),
                   "https://cloudresourcemanager.googleapis.com/v1/projects/abcde1:predict")


def test_request_cap_and_per_endpoint_cap():
    guard = pf.Guard(httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(200, json={}))), {})
    url = "https://serviceusage.googleapis.com/v1/projects/abcde1/services/aiplatform.googleapis.com"
    guard.send(pf.BY_ID["service_state"], url, variables=("abcde1",))
    with pytest.raises(pf.GuardError):
        guard.send(pf.BY_ID["service_state"], url, variables=("abcde1",))
    guard.count = pf.MAX_REQUESTS
    with pytest.raises(pf.GuardError):
        guard.send(pf.BY_ID["project"], "https://cloudresourcemanager.googleapis.com/v1/projects/abcde1", variables=("abcde1",))


@pytest.mark.parametrize("bad", ["", "UPPER", "a", "has space", "x" * 40, "proj/../x", "proj;rm"])
def test_invalid_project_ids_are_rejected_before_any_work(bad):
    with pytest.raises(SystemExit):
        pf.run(bad, execute=False)


def test_forbidden_fragment_filter_works_even_if_the_table_were_tampered(monkeypatch):
    """Defence in depth: put a generation endpoint into the approved table and the fragment filter still refuses it."""
    rogue = pf.Endpoint("rogue", "GET", "aiplatform.googleapis.com", "/v1/projects/{project}:predict", "x", "x")
    monkeypatch.setitem(pf.BY_ID, "rogue", rogue)
    guard = pf.Guard(httpx.Client(transport=httpx.MockTransport(lambda r: pytest.fail("sent"))), {})
    with pytest.raises(pf.GuardError, match="forbidden"):
        guard.send(rogue, "https://aiplatform.googleapis.com/v1/projects/abcde1:predict", variables=("abcde1",))
