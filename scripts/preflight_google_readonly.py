"""Read-only Google Cloud preflight for the intermittent-403 investigation.

    python -m scripts.preflight_google_readonly --project MY_PROJECT_ID            # dry-run: prints the plan only
    python -m scripts.preflight_google_readonly --project MY_PROJECT_ID --execute  # performs the read-only calls

Safety properties (each is enforced in code and covered by tests/test_preflight_readonly.py):
- Dry-run is the default. It loads no credentials and opens no network connection.
- Only the endpoints listed in ENDPOINTS can be called, through one guard. At most MAX_REQUESTS data requests,
  no retries, no redirects. Every call is a GET except one non-mutating ``testIamPermissions`` POST.
- No ``generateContent`` / ``predict`` / ``countTokens`` or any other generation, billing-changing or
  mutating method exists in the table, and the guard rejects such paths even if one were added by mistake.
- Credentials come from the user's existing Application Default Credentials in the normal way. Tokens,
  credential files and response bodies are never printed or stored. The report contains only validated,
  minimal facts: booleans, enum states, dates, counts, a hash of the project id and the last four characters
  of a billing account id.
- Nothing is enabled, disabled, linked, granted or changed. If an API is disabled for the quota project the
  step is reported as ``api_disabled`` and left alone.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import dataclass
from typing import Callable
from urllib.parse import quote, urlsplit

from vto import diagnostics

MAX_REQUESTS = 10
QUOTA_PAGE_LIMIT = 4
TIMEOUT_S = 20.0
DEFAULT_MODEL = "gemini-3.1-flash-image"
SCOPE = "https://www.googleapis.com/auth/cloud-platform"
PROJECT_ID = re.compile(r"[a-z][a-z0-9-]{4,28}[a-z0-9]")
BILLING_ACCOUNT = re.compile(r"billingAccounts/[0-9A-Fa-f]{6}-[0-9A-Fa-f]{6}-[0-9A-Fa-f]{6}")
MODEL_ID = re.compile(r"[a-z0-9][a-z0-9.-]{2,60}")
HOSTS = {"cloudresourcemanager.googleapis.com", "cloudbilling.googleapis.com",
         "serviceusage.googleapis.com", "aiplatform.googleapis.com"}
# Any of these anywhere in a path or query is refused, whatever the endpoint table says.
FORBIDDEN_FRAGMENTS = ("generatecontent", "predict", "counttokens", "computetokens", "cachedcontents",
                       "batchprediction", "tuningjobs", "operations", ":enable", ":disable", ":setiampolicy",
                       "updatebillinginfo", ":move", "delete", "patch", ":batchenable", "overrides", "adminoverrides")
# Permissions asked of testIamPermissions: it only reports what the caller already has.
IAM_PERMISSIONS = ["resourcemanager.projects.get", "serviceusage.services.use", "serviceusage.services.get",
                   "serviceusage.quotas.get", "aiplatform.endpoints.predict"]
QUOTA_NAME_HINT = re.compile(r"generate_?content|gemini|image", re.I)


@dataclass(frozen=True)
class Endpoint:
    id: str
    method: str
    host: str
    path: str  # template; {project}, {billing_account}, {model} are validated before substitution
    permission: str
    purpose: str
    query: str = ""
    max_calls: int = 1


ENDPOINTS = [
    Endpoint("project", "GET", "cloudresourcemanager.googleapis.com", "/v1/projects/{project}",
             "resourcemanager.projects.get", "Project lifecycle state, creation date, parent type"),
    Endpoint("iam_test", "POST", "cloudresourcemanager.googleapis.com", "/v1/projects/{project}:testIamPermissions",
             "none required; only reports the caller's own permissions", "Which of a fixed permission list the caller holds"),
    Endpoint("billing_info", "GET", "cloudbilling.googleapis.com", "/v1/projects/{project}/billingInfo",
             "resourcemanager.projects.get", "billingEnabled and which billing account the project is linked to"),
    Endpoint("billing_account", "GET", "cloudbilling.googleapis.com", "/v1/{billing_account}",
             "billing account viewer", "Whether that linked account is open; consistency of the link"),
    Endpoint("service_state", "GET", "serviceusage.googleapis.com", "/v1/projects/{project}/services/aiplatform.googleapis.com",
             "serviceusage.services.get", "Whether aiplatform.googleapis.com is ENABLED"),
    Endpoint("quota_metrics", "GET", "serviceusage.googleapis.com",
             "/v1beta1/projects/{project}/services/aiplatform.googleapis.com/consumerQuotaMetrics",
             "serviceusage.quotas.get", "Effective quota limits for generate-content/Gemini/image metrics",
             query="pageSize=100", max_calls=QUOTA_PAGE_LIMIT),
    Endpoint("publisher_model", "GET", "aiplatform.googleapis.com", "/v1/publishers/google/models/{model}",
             "aiplatform.publisherModels.get", "Model metadata visible to this project (not a generation call)",
             query="view=PUBLISHER_MODEL_VIEW_BASIC"),
]
BY_ID = {e.id: e for e in ENDPOINTS}

NOT_CHECKED = [
    "Free Trial status, start date, credit balance and which products credits can pay for (console only)",
    "Billing account country/currency and whether Google applied an account-level model restriction",
    "Organization policy, VPC Service Controls, IAM deny policies and IAM conditions",
    "Cloud Audit Logs (policy-denied entries)",
    "Which serving location handled each request, and the proxy's exit address",
]


class GuardError(RuntimeError):
    pass


_VARIABLE_PATTERNS = {"project": PROJECT_ID.pattern, "billing_account": r"billingAccounts/[0-9A-Fa-f]{6}-[0-9A-Fa-f]{6}-[0-9A-Fa-f]{6}",
                      "model": MODEL_ID.pattern}


def _path_regex(endpoint: Endpoint) -> re.Pattern:
    escaped = re.escape(endpoint.path)
    for name, pattern in _VARIABLE_PATTERNS.items():
        escaped = escaped.replace(re.escape("{" + name + "}"), pattern)
    return re.compile(escaped)


class Guard:
    """Single choke point for every network request this script makes."""

    def __init__(self, http, headers: dict[str, str]):
        self.http, self.headers, self.count = http, headers, 0
        self._calls: dict[str, int] = {}

    def send(self, endpoint: Endpoint, url: str, body: dict | None = None, variables: tuple[str, ...] = ()):
        parts = urlsplit(url)
        target = (parts.path + "?" + parts.query).lower()
        for value in variables:  # validated identifiers may legitimately contain words such as "predict"
            target = target.replace(value.lower(), "")
        if endpoint.id not in BY_ID or BY_ID[endpoint.id] != endpoint:
            raise GuardError("endpoint is not in the approved table")
        if endpoint.method not in ("GET", "POST") or (endpoint.method == "POST" and endpoint.id != "iam_test"):
            raise GuardError("method not allowed for this endpoint")
        if parts.scheme != "https" or parts.hostname != endpoint.host or endpoint.host not in HOSTS or parts.port not in (None, 443):
            raise GuardError("host or scheme not allowed")
        if parts.username or parts.password or not _path_regex(endpoint).fullmatch(parts.path):
            raise GuardError("path does not match the approved template")
        if any(fragment in target for fragment in FORBIDDEN_FRAGMENTS):
            raise GuardError("path contains a forbidden fragment")
        if any(fragment in (endpoint.path + endpoint.query).lower() for fragment in FORBIDDEN_FRAGMENTS):
            raise GuardError("endpoint template contains a forbidden fragment")
        if endpoint.method == "POST" and body != {"permissions": IAM_PERMISSIONS}:
            raise GuardError("unexpected request body")
        if self.count >= MAX_REQUESTS or self._calls.get(endpoint.id, 0) >= endpoint.max_calls:
            raise GuardError("request cap reached")
        self.count += 1
        self._calls[endpoint.id] = self._calls.get(endpoint.id, 0) + 1
        kwargs = {"json": body} if body is not None else {}
        return self.http.request(endpoint.method, url, headers=self.headers, timeout=TIMEOUT_S,
                                 follow_redirects=False, **kwargs)


def plan(project: str, model: str) -> list[dict]:
    rows = []
    for e in ENDPOINTS:
        rows.append({"id": e.id, "method": e.method, "url": f"https://{e.host}{e.path}" + (f"?{e.query}" if e.query else ""),
                     "needs": e.permission, "purpose": e.purpose, "max_calls": e.max_calls})
    return rows


def mask_account(name: str | None) -> dict | None:
    if not isinstance(name, str) or not BILLING_ACCOUNT.fullmatch(name):
        return None
    return {"last4": name[-4:].upper(), "hash": diagnostics.short_hash(name, 8)}


def _result(status: str, http_status=None, **facts) -> dict:
    return {"status": status, "http": http_status, **facts}


def _failure(resp) -> dict:
    """Map an error response to a status plus validated reason, never any message text."""
    try:
        payload = resp.json()
    except ValueError:
        payload = {}
    err = diagnostics.error_facts(payload, resp.status_code)
    reasons = [d["reason"] for d in err["details"] if d.get("reason")]
    if resp.status_code == 401:
        status = "unauthenticated"
    elif "SERVICE_DISABLED" in reasons or err["message_class"] == "api_disabled_or_unused":
        status = "api_disabled"
    elif resp.status_code == 403:
        status = "denied"
    elif resp.status_code == 404:
        status = "not_found"
    elif 300 <= resp.status_code < 400:
        status = "redirect_refused"
    else:
        status = "error"
    return _result(status, resp.status_code, rpc_status=err["rpc_status"], reasons=reasons[:3],
                   message_class=err["message_class"])


def _json(resp) -> dict:
    try:
        data = resp.json()
        return data if isinstance(data, dict) else {}
    except ValueError:
        return {}


def _check_project(guard, project):
    resp = guard.send(BY_ID["project"], f"https://cloudresourcemanager.googleapis.com/v1/projects/{project}", variables=(project,))
    if resp.status_code != 200:
        return _failure(resp)
    data = _json(resp)
    parent = data.get("parent") if isinstance(data.get("parent"), dict) else {}
    created = diagnostics._valid(data.get("createTime", "")[:10] if isinstance(data.get("createTime"), str) else None,
                                 r"\d{4}-\d{2}-\d{2}", 10)
    return _result("ok", 200, lifecycle=diagnostics._valid(data.get("lifecycleState"), r"[A-Z_]{3,30}", 30),
                   created_date=created, parent_type=diagnostics._valid(parent.get("type"), r"[a-z]{3,20}", 20) or "none")


def _check_iam(guard, project):
    resp = guard.send(BY_ID["iam_test"], f"https://cloudresourcemanager.googleapis.com/v1/projects/{project}:testIamPermissions",
                      {"permissions": IAM_PERMISSIONS}, variables=(project,))
    if resp.status_code != 200:
        return _failure(resp)
    granted = _json(resp).get("permissions")
    granted = set(granted) if isinstance(granted, list) else set()
    return _result("ok", 200, permissions={p: p in granted for p in IAM_PERMISSIONS})


def _check_billing_info(guard, project):
    resp = guard.send(BY_ID["billing_info"], f"https://cloudbilling.googleapis.com/v1/projects/{project}/billingInfo", variables=(project,))
    if resp.status_code != 200:
        return _failure(resp)
    data = _json(resp)
    account = data.get("billingAccountName")
    return _result("ok", 200, billing_enabled=data.get("billingEnabled") is True, linked_account=mask_account(account),
                   has_link=bool(account)), (account if isinstance(account, str) and BILLING_ACCOUNT.fullmatch(account) else None)


def _check_billing_account(guard, account_name):
    resp = guard.send(BY_ID["billing_account"], f"https://cloudbilling.googleapis.com/v1/{account_name}", variables=(account_name,))
    if resp.status_code != 200:
        return _failure(resp)
    data = _json(resp)
    returned = data.get("name")
    return _result("ok", 200, open=data.get("open") is True, account=mask_account(returned),
                   link_consistent=(returned == account_name), is_sub_account=bool(data.get("masterBillingAccount")))


def _check_service(guard, project):
    resp = guard.send(BY_ID["service_state"], f"https://serviceusage.googleapis.com/v1/projects/{project}/services/aiplatform.googleapis.com", variables=(project,))
    if resp.status_code != 200:
        return _failure(resp)
    return _result("ok", 200, state=diagnostics._valid(_json(resp).get("state"), r"[A-Z_]{3,30}", 30))


def _int_or_none(value):
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _check_quota(guard, project):
    endpoint = BY_ID["quota_metrics"]
    base = f"https://serviceusage.googleapis.com/v1beta1/projects/{project}/services/aiplatform.googleapis.com/consumerQuotaMetrics"
    token, matched, total, pages = None, [], 0, 0
    while pages < QUOTA_PAGE_LIMIT:
        url = f"{base}?pageSize=100" + (f"&pageToken={quote(token, safe='')}" if token else "")
        resp = guard.send(endpoint, url, variables=(project,))
        pages += 1
        if resp.status_code != 200:
            return _failure(resp) if pages == 1 else _result("partial", resp.status_code, pages=pages)
        data = _json(resp)
        for metric in data.get("metrics") or []:
            if not isinstance(metric, dict):
                continue
            total += 1
            name = metric.get("metric") or metric.get("name") or ""
            if not isinstance(name, str) or not QUOTA_NAME_HINT.search(name):
                continue
            limits = []
            for limit in metric.get("consumerQuotaLimits") or []:
                for bucket in (limit.get("quotaBuckets") or []) if isinstance(limit, dict) else []:
                    if isinstance(bucket, dict) and not bucket.get("dimensions"):  # the unscoped (global) bucket
                        limits.append({"unit": diagnostics._valid(limit.get("unit"), r"[A-Za-z0-9/{}._-]{1,80}", 80),
                                       "effective": _int_or_none(bucket.get("effectiveLimit")),
                                       "default": _int_or_none(bucket.get("defaultLimit"))})
            short = diagnostics._valid(name.rsplit("/", 1)[-1], r"[A-Za-z0-9_.-]{3,120}", 120)
            if short:
                matched.append({"metric": short, "limits": limits[:4]})
        token = data.get("nextPageToken")
        token = token if isinstance(token, str) and re.fullmatch(r"[A-Za-z0-9_=+/-]{1,400}", token) else None
        if not token:
            break
    zero = [m["metric"] for m in matched if any(l["effective"] == 0 for l in m["limits"])]
    return _result("ok", 200, metrics_scanned=total, matched=len(matched), zero_effective_limit=zero[:10],
                   sample=matched[:6], truncated=bool(token))


def _check_model(guard, model):
    resp = guard.send(BY_ID["publisher_model"],
                      f"https://aiplatform.googleapis.com/v1/publishers/google/models/{model}?view=PUBLISHER_MODEL_VIEW_BASIC",
                      variables=(model,))
    if resp.status_code != 200:
        return _failure(resp)
    data = _json(resp)
    return _result("ok", 200, launch_stage=diagnostics._valid(data.get("launchStage"), r"[A-Z_]{3,40}", 40),
                   version_id=diagnostics._valid(data.get("versionId"), r"[A-Za-z0-9._-]{1,40}", 40))


def findings(report: dict) -> list[str]:
    c = report.get("checks", {})
    out = []
    iam = c.get("iam_test", {}).get("permissions")
    if iam:
        for perm in ("serviceusage.services.use", "aiplatform.endpoints.predict"):
            if iam.get(perm) is False:
                out.append(f"Caller lacks {perm} at project level: an IAM-type 403 is possible (it would be deterministic, not intermittent).")
    bi = c.get("billing_info", {})
    if bi.get("status") == "ok" and not bi.get("billing_enabled"):
        out.append("Project billing is NOT enabled: matches a billing-eligibility 403; fix is a user decision, not made here.")
    ba = c.get("billing_account", {})
    if ba.get("status") == "ok" and (not ba.get("open") or ba.get("link_consistent") is False):
        out.append("Linked billing account is closed or the link is inconsistent.")
    if c.get("service_state", {}).get("state") not in (None, "ENABLED") and c.get("service_state", {}).get("status") == "ok":
        out.append("aiplatform.googleapis.com is not ENABLED for the project.")
    if c.get("quota_metrics", {}).get("zero_effective_limit"):
        out.append("A matching quota metric has effective limit 0; compare with the console Quotas page.")
    for step, r in c.items():
        if r.get("status") == "api_disabled":
            out.append(f"Step {step}: the API it needs is disabled for the quota project. Left untouched; use the gcloud fallback in docs/preflight-readonly.md.")
    return out or ["No definite problem found by the checks that ran. This does not clear billing or Free Trial eligibility."]


def run(project: str, *, execute: bool, http=None, token_provider: Callable | None = None, model: str = DEFAULT_MODEL,
        quota_project: str | None = None, expect_last4: str | None = None) -> dict:
    if not PROJECT_ID.fullmatch(project or ""):
        raise SystemExit("--project must be a Google Cloud project ID (lowercase letters, digits, hyphens)")
    if not MODEL_ID.fullmatch(model):
        raise SystemExit("invalid --model")
    report = {"mode": "executed" if execute else "dry-run", "project_hash": diagnostics.short_hash(project, 8),
              "plan": plan(project, model), "max_requests": MAX_REQUESTS, "not_checked": NOT_CHECKED}
    if not execute:
        return report
    qp = quota_project or project
    if not PROJECT_ID.fullmatch(qp):
        raise SystemExit("--quota-project must be a project ID")
    token, creds = (token_provider or _adc_token)()
    creds_facts = {"credential_class": diagnostics._valid(type(creds).__name__, r"[A-Za-z_][A-Za-z0-9_]{0,60}", 60) if creds is not None else None,
                   "credential_has_quota_project": bool(getattr(creds, "quota_project_id", None)),
                   "quota_project_matches_target": (getattr(creds, "quota_project_id", None) == project) if getattr(creds, "quota_project_id", None) else None,
                   "user_project_header": diagnostics.short_hash(qp, 8)}
    if http is None:
        import httpx
        http = httpx.Client(trust_env=True)
    guard = Guard(http, {"Authorization": f"Bearer {token}", "x-goog-user-project": qp, "Accept": "application/json"})
    checks: dict[str, dict] = {}
    account_name = None

    def step(name, fn):
        """Run one check. A guard violation stops everything; any other failure is recorded by class only."""
        nonlocal account_name
        try:
            result = fn()
        except GuardError as exc:
            checks[name] = _result("blocked", None, reason=str(exc))
            raise
        except Exception as exc:
            checks[name] = _result("error", None, exception=diagnostics._valid(type(exc).__name__, r"[A-Za-z_][A-Za-z0-9_]{0,60}", 60))
            return
        if name == "billing_info" and isinstance(result, tuple):
            result, account_name = result
        checks[name] = result

    try:
        step("project", lambda: _check_project(guard, project))
        step("iam_test", lambda: _check_iam(guard, project))
        step("billing_info", lambda: _check_billing_info(guard, project))
        if account_name:
            step("billing_account", lambda: _check_billing_account(guard, account_name))
        else:
            checks["billing_account"] = _result("skipped", None, reason="no linked account")
        step("service_state", lambda: _check_service(guard, project))
        step("quota_metrics", lambda: _check_quota(guard, project))
        step("publisher_model", lambda: _check_model(guard, model))
    except GuardError:
        pass
    if expect_last4 and checks.get("billing_account", {}).get("status") == "ok":
        checks["billing_account"]["matches_expected_last4"] = (
            (checks["billing_account"].get("account") or {}).get("last4") == expect_last4.upper())
    report.update(credentials=creds_facts, checks=checks, requests_made=guard.count)
    report["findings"] = findings(report)
    return report


def _adc_token():
    """Normal ADC login, as the app does. Returns (token, credentials); the token is never printed."""
    import google.auth
    import google.auth.transport.requests
    creds, _ = google.auth.default(scopes=[SCOPE])
    creds.refresh(google.auth.transport.requests.Request())
    return creds.token, creds


def render(report: dict) -> str:
    lines = [f"READ-ONLY PREFLIGHT  mode={report['mode']}  project#{report['project_hash']}  request cap={report['max_requests']}"]
    if report["mode"] == "dry-run":
        lines.append("Dry-run: no credentials loaded, no network used. Endpoints that --execute would call:")
        for row in report["plan"]:
            lines.append(f"  {row['id']:<16} {row['method']:<4} {row['url']}  [needs: {row['needs']}; max {row['max_calls']}]")
        lines.append("Never called: generateContent, predict, countTokens, any POST/PATCH/DELETE other than testIamPermissions.")
    else:
        lines.append(f"credentials: {json.dumps(report['credentials'], sort_keys=True)}  requests made: {report['requests_made']}")
        for name, result in report["checks"].items():
            lines.append(f"  [{result['status']}] {name}: {json.dumps({k: v for k, v in result.items() if k != 'status'}, sort_keys=True)}")
        lines.append("Findings:")
        lines += [f"  - {f}" for f in report["findings"]]
    lines.append("Not checked by this script:")
    lines += [f"  - {item}" for item in report["not_checked"]]
    return "\n".join(lines)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--project", help="Google Cloud project ID (defaults to GOOGLE_CLOUD_PROJECT)")
    ap.add_argument("--execute", action="store_true", help="perform the read-only requests (default is a dry-run)")
    ap.add_argument("--model", default=DEFAULT_MODEL)
    ap.add_argument("--quota-project", help="project for the x-goog-user-project header (defaults to --project)")
    ap.add_argument("--expect-last4", help="last 4 characters of the billing account id shown in the console, for a yes/no match")
    ap.add_argument("--json", action="store_true", help="print the report as JSON")
    args = ap.parse_args(argv)
    import os
    project = args.project or os.getenv("GOOGLE_CLOUD_PROJECT") or ""
    report = run(project, execute=args.execute, model=args.model, quota_project=args.quota_project, expect_last4=args.expect_last4)
    print(json.dumps(report, indent=1, sort_keys=True) if args.json else render(report))
    return 0


if __name__ == "__main__":
    sys.exit(main())
