#!/usr/bin/env python3
"""
Migration Runner - Retry Workflow Migration
POST /migration-service/api/v1/internal/retryWorkflowMigration/education-loan/{applicationId}
"""

import http.client
import json
import time
import sys
from datetime import datetime

# ── Config ────────────────────────────────────────────────────────────────────

def load_config():
    """Load configuration from migration_config.json"""
    config_path = "migration_config.json"
    try:
        with open(config_path, 'r') as f:
            return json.load(f)
    except FileNotFoundError:
        print(f"ERROR: {config_path} not found!")
        sys.exit(1)
    except json.JSONDecodeError as e:
        print(f"ERROR: Invalid JSON in {config_path}: {e}")
        sys.exit(1)

CONFIG = load_config()

_raw_url = CONFIG['base_url']
USE_HTTPS = not _raw_url.startswith('http://')
BASE_URL = _raw_url.replace('https://', '').replace('http://', '').rstrip('/')
SCHEME = "https" if USE_HTTPS else "http"
DELAY_SECONDS = CONFIG.get('delay_seconds', 0.5)
APPLICATION_IDS = CONFIG.get('application_ids', [])

# Global results tracking
ALL_RESULTS = []
EXECUTION_START_TIME = None


# ── HTTP helper ───────────────────────────────────────────────────────────────

def _make_connection():
    if USE_HTTPS:
        return http.client.HTTPSConnection(BASE_URL)
    return http.client.HTTPConnection(BASE_URL)


# ── API call ──────────────────────────────────────────────────────────────────

def retry_workflow_migration(application_id):
    """
    POST /migration-service/api/v1/internal/retryWorkflowMigration/education-loan/{applicationId}
    """
    conn = _make_connection()

    url = f"/migration-service/api/v1/internal/retryWorkflowMigration/education-loan/{application_id}"

    headers = {
        'Content-Type': 'application/json'
    }

    print(f"\n📤 REQUEST:")
    print(f"   URL: {SCHEME}://{BASE_URL}{url}")
    print(f"   Method: POST")
    print(f"   Headers: {json.dumps(headers, indent=6)}")

    request_time = datetime.now()
    conn.request("POST", url, None, headers)
    res = conn.getresponse()
    data = res.read()
    response_text = data.decode("utf-8")
    response_time = datetime.now()

    print(f"\n📥 RESPONSE:")
    print(f"   Status: {res.status} {res.reason}")
    print(f"   Body:")
    try:
        response_json = json.loads(response_text)
        print(json.dumps(response_json, indent=6))
    except Exception:
        response_json = response_text
        print(f"   {response_text}")

    ALL_RESULTS.append({
        'operation': 'RETRY_WORKFLOW_MIGRATION',
        'api': f'POST {url}',
        'application_id': application_id,
        'request_time': request_time.isoformat(),
        'response_time': response_time.isoformat(),
        'request': {
            'url': f"{SCHEME}://{BASE_URL}{url}",
            'method': 'POST',
            'headers': headers,
            'payload': None
        },
        'response': {
            'status': res.status,
            'reason': res.reason,
            'body': response_json
        },
        'success': res.status in [200, 201, 202, 204]
    })

    return res.status, response_text


# ── Report ────────────────────────────────────────────────────────────────────

def generate_markdown_report():
    """Generate detailed markdown report of all API calls"""
    execution_end_time = datetime.now()
    duration = (execution_end_time - EXECUTION_START_TIME).total_seconds()

    total_calls = len(ALL_RESULTS)
    successful = sum(1 for r in ALL_RESULTS if r['success'])
    failed = total_calls - successful
    success_rate_str = f"{(successful / total_calls * 100):.1f}%" if total_calls > 0 else "N/A"

    md_content = f"""# Migration Retry Execution Report

**Generated:** {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}  
**Execution Time:** {duration:.2f} seconds  
**Base URL:** {SCHEME}://{BASE_URL}

---

## 📊 Summary

| Metric | Count |
|--------|-------|
| **Total API Calls** | {total_calls} |
| **✅ Successful** | {successful} |
| **❌ Failed** | {failed} |
| **Success Rate** | {success_rate_str} |

---

## 📝 Detailed API Calls

"""

    for idx, result in enumerate(ALL_RESULTS, 1):
        status_icon = "✅" if result['success'] else "❌"
        md_content += f"""### {status_icon} Call #{idx}: {result['operation'].replace('_', ' ').title()}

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

#### 📥 Response

**Status Code:** `{result['response']['status']} {result['response']['reason']}`

**Body:**
```json
{json.dumps(result['response']['body'], indent=2) if isinstance(result['response']['body'], dict) else result['response']['body']}
```

---

"""

    report_filename = f"migration_retry_report_{datetime.now().strftime('%Y%m%d_%H%M%S')}.md"
    with open(report_filename, 'w', encoding='utf-8') as f:
        f.write(md_content)

    print(f"\n📄 Report saved to: migration-1/{report_filename}")
    return report_filename


# ── Main ──────────────────────────────────────────────────────────────────────

def main():
    global EXECUTION_START_TIME
    EXECUTION_START_TIME = datetime.now()

    print("=" * 80)
    print("MIGRATION RETRY RUNNER")
    print("=" * 80)
    print(f"Base URL : {SCHEME}://{BASE_URL}")
    print(f"Application IDs : {APPLICATION_IDS}")
    print(f"Delay    : {DELAY_SECONDS}s")
    print("=" * 80)

    if not APPLICATION_IDS:
        print("❌ No application_ids found in migration_config.json. Exiting.")
        sys.exit(1)

    success_count = 0
    error_count = 0

    for idx, app_id in enumerate(APPLICATION_IDS, 1):
        print(f"\n{'─' * 80}")
        print(f"[{idx}/{len(APPLICATION_IDS)}] Retrying migration for: {app_id}")
        print(f"{'─' * 80}")

        try:
            status, _ = retry_workflow_migration(app_id)
            if status in [200, 201, 202, 204]:
                print(f"\n✅ SUCCESS")
                success_count += 1
            else:
                print(f"\n❌ ERROR (HTTP {status})")
                error_count += 1
        except Exception as e:
            print(f"\n❌ EXCEPTION: {str(e)}")
            error_count += 1

        if idx < len(APPLICATION_IDS) and DELAY_SECONDS > 0:
            print(f"\n⏳ Waiting {DELAY_SECONDS}s before next request...")
            time.sleep(DELAY_SECONDS)

    print(f"\n{'=' * 80}")
    print(f"RETRY MIGRATION SUMMARY: ✅ {success_count} success | ❌ {error_count} errors")
    print(f"{'=' * 80}")

    report_file = generate_markdown_report()

    print(f"\n📄 Detailed report: {report_file}")
    print("=" * 80)


if __name__ == "__main__":
    main()
