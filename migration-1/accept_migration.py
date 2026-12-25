#!/usr/bin/env python3
"""
Migration Runner - Accept Migration (Full Pipeline)

For each application ID in migration_config.json:
  1. Convert data/{appID}.txt  → convert_json.py
  2. POST  /migration-service/api/v1/internal/migrate/education-loan/{appID}
  3. DELETE /migration-service/api/v1/internal/rollback/education-loan/{appID}
  4. POST  /migration-service/api/v1/internal/retryWorkflowMigration/education-loan/{appID}

Produces a single combined markdown report.
"""

import http.client
import json
import os
import sys
import time
import tempfile
from datetime import datetime
from pathlib import Path

# ── import convert_json ───────────────────────────────────────────────────────
# convert_json.py lives alongside this file; import directly.
sys.path.insert(0, str(Path(__file__).parent))
from convert_json import convert_invalid_json

# ── Config ────────────────────────────────────────────────────────────────────

def load_config():
    config_path = Path(__file__).parent / "migration_config.json"
    try:
        with open(config_path, "r") as f:
            return json.load(f)
    except FileNotFoundError:
        print(f"ERROR: {config_path} not found!")
        sys.exit(1)
    except json.JSONDecodeError as e:
        print(f"ERROR: Invalid JSON in migration_config.json: {e}")
        sys.exit(1)

CONFIG = load_config()

_raw_url = CONFIG["base_url"]
USE_HTTPS = not _raw_url.startswith("http://")
BASE_URL  = _raw_url.replace("https://", "").replace("http://", "").rstrip("/")
SCHEME    = "https" if USE_HTTPS else "http"
DELAY_SECONDS    = CONFIG.get("delay_seconds", 0.5)
APPLICATION_IDS  = CONFIG.get("application_ids", [])
DATA_DIR = Path(__file__).parent / "data"

# ── State ─────────────────────────────────────────────────────────────────────

ALL_RESULTS: list[dict] = []          # one entry per (app_id, step)
EXECUTION_START_TIME: datetime | None = None

# ── HTTP helpers ──────────────────────────────────────────────────────────────

def _make_connection():
    if USE_HTTPS:
        return http.client.HTTPSConnection(BASE_URL)
    return http.client.HTTPConnection(BASE_URL)


def _call(method: str, path: str, body: str | None, app_id: str, operation: str) -> tuple[int, str]:
    """Make one HTTP call, print it, and append to ALL_RESULTS."""
    conn = _make_connection()
    headers = {"Content-Type": "application/json"}

    print(f"\n  📤 REQUEST:")
    print(f"     {method} {SCHEME}://{BASE_URL}{path}")
    if body:
        preview = body[:200] + ("…" if len(body) > 200 else "")
        print(f"     Body (preview): {preview}")

    request_time = datetime.now()
    encoded_body = body.encode("utf-8") if isinstance(body, str) else body
    if encoded_body is not None:
        headers["Content-Length"] = str(len(encoded_body))
    conn.request(method, path, encoded_body, headers)
    res = conn.getresponse()
    raw = res.read().decode("utf-8")
    response_time = datetime.now()

    print(f"\n  📥 RESPONSE: {res.status} {res.reason}")
    try:
        response_json = json.loads(raw)
        print(json.dumps(response_json, indent=6)[:500])
    except Exception:
        response_json = raw
        print(f"     {raw[:500]}")

    ALL_RESULTS.append({
        "operation":     operation,
        "api":           f"{method} {path}",
        "application_id": app_id,
        "request_time":  request_time.isoformat(),
        "response_time": response_time.isoformat(),
        "request": {
            "url":     f"{SCHEME}://{BASE_URL}{path}",
            "method":  method,
            "headers": headers,
            "payload": body,
        },
        "response": {
            "status": res.status,
            "reason": res.reason,
            "body":   response_json,
        },
        "success": res.status in [200, 201, 202, 204],
    })

    return res.status, raw


# ── Step functions ────────────────────────────────────────────────────────────

def step_convert(app_id: str) -> tuple[bool, str | None]:
    """
    Run convert_json on data/{appID}.txt or data/{appID}.json (whichever exists).
    Returns (success, converted_json_string_or_None).
    """
    src = None
    for ext in (".txt", ".json"):
        candidate = DATA_DIR / f"{app_id}{ext}"
        if candidate.exists():
            src = candidate
            break

    if src is None:
        msg = f"data/{app_id}.txt / .json not found — skipping accept migration"
        print(f"  ⚠️  {msg}")
        ALL_RESULTS.append({
            "operation":      "CONVERT_JSON",
            "api":            "LOCAL",
            "application_id": app_id,
            "request_time":   datetime.now().isoformat(),
            "response_time":  datetime.now().isoformat(),
            "request":        {"url": str(src), "method": "LOCAL", "headers": {}, "payload": None},
            "response":       {"status": 0, "reason": "FILE_NOT_FOUND", "body": msg},
            "success":        False,
        })
        return False, None

    # Write to a temp file so convert_invalid_json can read/write paths
    with tempfile.NamedTemporaryFile(suffix=".json", delete=False, mode="w") as tmp:
        tmp_path = tmp.name

    try:
        t0 = datetime.now()
        convert_invalid_json(str(src), tmp_path)
        converted = Path(tmp_path).read_text(encoding="utf-8")
        # Quick sanity-check: must be valid JSON
        json.loads(converted)
        t1 = datetime.now()

        ALL_RESULTS.append({
            "operation":      "CONVERT_JSON",
            "api":            "LOCAL",
            "application_id": app_id,
            "request_time":   t0.isoformat(),
            "response_time":  t1.isoformat(),
            "request":        {"url": str(src), "method": "LOCAL", "headers": {}, "payload": None},
            "response":       {"status": 200, "reason": "OK", "body": "Converted successfully"},
            "success":        True,
        })
        print(f"  ✅ convert_json OK ({len(converted)} bytes)")
        return True, converted

    except ValueError as e:
        msg = str(e)
        print(f"  ❌ VALIDATION ERROR:\n{msg}")
        ALL_RESULTS.append({
            "operation":      "CONVERT_JSON",
            "api":            "LOCAL",
            "application_id": app_id,
            "request_time":   datetime.now().isoformat(),
            "response_time":  datetime.now().isoformat(),
            "request":        {"url": str(src), "method": "LOCAL", "headers": {}, "payload": None},
            "response":       {"status": 0, "reason": "VALIDATION_ERROR", "body": msg},
            "success":        False,
        })
        return False, None
    except Exception as e:
        msg = str(e)
        print(f"  ❌ convert_json FAILED: {msg}")
        ALL_RESULTS.append({
            "operation":      "CONVERT_JSON",
            "api":            "LOCAL",
            "application_id": app_id,
            "request_time":   datetime.now().isoformat(),
            "response_time":  datetime.now().isoformat(),
            "request":        {"url": str(src), "method": "LOCAL", "headers": {}, "payload": None},
            "response":       {"status": 0, "reason": "CONVERT_ERROR", "body": msg},
            "success":        False,
        })
        return False, None
    finally:
        try:
            os.unlink(tmp_path)
        except OSError:
            pass


def step_accept(app_id: str, payload: str) -> bool:
    path   = f"/migration-service/api/v1/internal/migrate/education-loan/{app_id}"
    status, _ = _call("POST", path, payload, app_id, "ACCEPT_MIGRATION")
    return status in [200, 201, 202, 204]


def step_rollback(app_id: str) -> bool:
    path   = f"/migration-service/api/v1/internal/rollback/education-loan/{app_id}"
    status, _ = _call("DELETE", path, None, app_id, "ROLLBACK_MIGRATION")
    return status in [200, 201, 202, 204]


def step_retry(app_id: str) -> bool:
    path   = f"/migration-service/api/v1/internal/retryWorkflowMigration/education-loan/{app_id}"
    status, _ = _call("POST", path, None, app_id, "RETRY_WORKFLOW_MIGRATION")
    return status in [200, 201, 202, 204]


# ── Report ────────────────────────────────────────────────────────────────────

def generate_report(per_app_summary: list[dict]) -> str:
    execution_end_time = datetime.now()
    duration = (execution_end_time - EXECUTION_START_TIME).total_seconds()

    total_apps  = len(per_app_summary)
    fully_ok    = sum(1 for s in per_app_summary if s["all_ok"])
    partial     = sum(1 for s in per_app_summary if not s["all_ok"] and any(s["steps"].values()))
    all_failed  = sum(1 for s in per_app_summary if not any(s["steps"].values()))

    total_calls = len(ALL_RESULTS)
    successful  = sum(1 for r in ALL_RESULTS if r["success"])
    failed      = total_calls - successful
    rate_str    = f"{successful / total_calls * 100:.1f}%" if total_calls else "N/A"

    md = f"""# Accept Migration – Combined Execution Report

**Generated:** {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}  
**Execution Time:** {duration:.2f} seconds  
**Base URL:** {SCHEME}://{BASE_URL}

---

## 📊 Summary

### Application-level

| Metric | Count |
|--------|-------|
| **Total Applications** | {total_apps} |
| **✅ All Steps Passed** | {fully_ok} |
| **⚠️ Partial Success** | {partial} |
| **❌ All Steps Failed** | {all_failed} |

### API-call-level

| Metric | Count |
|--------|-------|
| **Total API Calls** | {total_calls} |
| **✅ Successful** | {successful} |
| **❌ Failed** | {failed} |
| **Success Rate** | {rate_str} |

---

## 🗂️ Per-Application Summary

| # | App ID | Convert | Accept | Rollback | Retry | Overall |
|---|--------|---------|--------|----------|-------|---------|
"""

    STEP_KEYS = ["convert", "accept", "rollback", "retry"]
    for i, s in enumerate(per_app_summary, 1):
        icons = {k: ("✅" if s["steps"].get(k) else ("⚠️" if s["steps"].get(k) is None else "❌"))
                 for k in STEP_KEYS}
        overall = "✅" if s["all_ok"] else "❌"
        md += (f"| {i} | `{s['app_id']}` "
               f"| {icons['convert']} | {icons['accept']} "
               f"| {icons['rollback']} | {icons['retry']} | {overall} |\n")

    md += "\n---\n\n## 📝 Detailed API Calls\n\n"

    for idx, result in enumerate(ALL_RESULTS, 1):
        icon = "✅" if result["success"] else "❌"
        payload_preview = ""
        if result["request"].get("payload"):
            p = result["request"]["payload"]
            payload_preview = f"\n**Payload (first 500 chars):**\n```json\n{p[:500]}{'…' if len(p) > 500 else ''}\n```\n"

        md += f"""### {icon} Call #{idx}: {result['operation'].replace('_', ' ').title()}

**Application ID:** `{result['application_id']}`  
**API:** `{result['api']}`  
**Status:** {result['response']['status']} {result['response']['reason']}  
**Request Time:** {result['request_time']}  
**Response Time:** {result['response_time']}

#### 📤 Request

**URL:** `{result['request']['url']}`  
**Method:** `{result['request']['method']}`

**Headers:**
```json
{json.dumps(result['request']['headers'], indent=2)}
```
{payload_preview}
#### 📥 Response

**Status Code:** `{result['response']['status']} {result['response']['reason']}`

**Body:**
```json
{json.dumps(result['response']['body'], indent=2) if isinstance(result['response']['body'], (dict, list)) else result['response']['body']}
```

---

"""

    report_name = f"migration_accept_report_{datetime.now().strftime('%Y%m%d_%H%M%S')}.md"
    report_path = Path(__file__).parent / report_name
    report_path.write_text(md, encoding="utf-8")
    print(f"\n📄 Report saved to: migration-1/{report_name}")
    return report_name


# ── Main ──────────────────────────────────────────────────────────────────────

def main():
    global EXECUTION_START_TIME
    EXECUTION_START_TIME = datetime.now()

    print("=" * 80)
    print("ACCEPT MIGRATION PIPELINE RUNNER")
    print("=" * 80)
    print(f"Base URL        : {SCHEME}://{BASE_URL}")
    print(f"Application IDs : {APPLICATION_IDS}")
    print(f"Delay           : {DELAY_SECONDS}s")
    print(f"Steps           : convert → accept → rollback → retry")
    print("=" * 80)

    if not APPLICATION_IDS:
        print("❌ No application_ids found in migration_config.json. Exiting.")
        sys.exit(1)

    per_app_summary: list[dict] = []

    for idx, app_id in enumerate(APPLICATION_IDS, 1):
        print(f"\n{'─' * 80}")
        print(f"[{idx}/{len(APPLICATION_IDS)}] Processing: {app_id}")
        print(f"{'─' * 80}")

        steps: dict[str, bool | None] = {
            "convert":  None,
            "accept":   None,
            "rollback": None,
            "retry":    None,
        }

        # ── Step 1: convert ───────────────────────────────────────────────────
        print(f"\n[1/4] Convert JSON  ({app_id})")
        ok, payload = step_convert(app_id)
        steps["convert"] = ok

        # ── Step 2: accept migration ──────────────────────────────────────────
        if ok:
            print(f"\n[2/4] Accept Migration  ({app_id})")
            try:
                steps["accept"] = step_accept(app_id, payload)
            except Exception as e:
                print(f"  ❌ EXCEPTION: {e}")
                steps["accept"] = False
        else:
            print(f"\n[2/4] Accept Migration  ({app_id})  ⏭  skipped (convert failed)")

        # ── Step 3: rollback ──────────────────────────────────────────────────
        if steps["convert"] is False:
            print(f"\n[3/4] Rollback Migration  ({app_id})  ⏭  skipped (validation failed)")
            print(f"\n[4/4] Retry Workflow Migration  ({app_id})  ⏭  skipped (validation failed)")
        else:
            # ── Step 3: rollback ──────────────────────────────────────────────
            print(f"\n[3/4] Rollback Migration  ({app_id})")
            try:
                steps["rollback"] = step_rollback(app_id)
            except Exception as e:
                print(f"  ❌ EXCEPTION: {e}")
                steps["rollback"] = False

            # ── Step 4: retry workflow ────────────────────────────────────────
            print(f"\n[4/4] Retry Workflow Migration  ({app_id})")
            try:
                steps["retry"] = step_retry(app_id)
            except Exception as e:
                print(f"  ❌ EXCEPTION: {e}")
                steps["retry"] = False

        all_ok = all(v is True for v in steps.values())
        per_app_summary.append({"app_id": app_id, "steps": steps, "all_ok": all_ok})

        status_line = "  ".join(
            f"{k}={'✅' if v else ('⏭' if v is None else '❌')}"
            for k, v in steps.items()
        )
        print(f"\n  {'✅' if all_ok else '❌'} {app_id}:  {status_line}")

        if idx < len(APPLICATION_IDS) and DELAY_SECONDS > 0:
            print(f"\n⏳ Waiting {DELAY_SECONDS}s…")
            time.sleep(DELAY_SECONDS)

    # ── Final summary ─────────────────────────────────────────────────────────
    fully_ok   = sum(1 for s in per_app_summary if s["all_ok"])
    total_apps = len(per_app_summary)

    print(f"\n{'=' * 80}")
    print(f"PIPELINE SUMMARY: ✅ {fully_ok}/{total_apps} applications fully successful")
    print(f"{'=' * 80}")

    report_file = generate_report(per_app_summary)
    print(f"\n📄 Detailed report: migration-1/{report_file}")
    print("=" * 80)


if __name__ == "__main__":
    main()
