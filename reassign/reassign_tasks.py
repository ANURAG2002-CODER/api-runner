#!/usr/bin/env python3
"""
Reassign Runner
Logs in, then calls:
  PUT /workflow/api/tasks/education-loan/{appId}/{taskId}/reassign
for each row in the CSV file.

Expected CSV columns:
  appId, taskId, user, role
"""

import http.client
import json
import csv
import time
import sys
from datetime import datetime

# ── Config ────────────────────────────────────────────────────────────────────

def load_config():
    """Load configuration from reassign_config.json"""
    config_path = "reassign_config.json"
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

LOGIN_EMAIL    = CONFIG['login']['email']
LOGIN_PASSWORD = CONFIG['login']['password']
DELAY_SECONDS  = CONFIG.get('delay_seconds', 0.5)
CSV_FILE       = CONFIG.get('csv_file', 'reassign_tasks.csv')

# Globals
TOKEN = None
ALL_RESULTS = []
EXECUTION_START_TIME = None


# ── HTTP helper ───────────────────────────────────────────────────────────────

def _make_connection():
    if USE_HTTPS:
        return http.client.HTTPSConnection(BASE_URL)
    return http.client.HTTPConnection(BASE_URL)


# ── Login ─────────────────────────────────────────────────────────────────────

def login():
    """Login and store bearer token"""
    global TOKEN
    print("\n" + "=" * 80)
    print("LOGGING IN...")
    print("=" * 80)

    conn = _make_connection()
    payload_dict = {
        "email": LOGIN_EMAIL,
        "password": LOGIN_PASSWORD
    }
    payload = json.dumps(payload_dict)
    headers = {
        'realmName': 'incred',
        'Content-Type': 'application/json'
    }
    url = "/uam/auth/login"

    print(f"\n📤 REQUEST:")
    print(f"   URL: {SCHEME}://{BASE_URL}{url}")
    print(f"   Method: POST")
    print(f"   Payload: {json.dumps({'email': LOGIN_EMAIL, 'password': '***'}, indent=6)}")

    request_time = datetime.now()
    conn.request("POST", url, payload, headers)
    res = conn.getresponse()
    data = res.read()
    response_text = data.decode("utf-8")
    response_time = datetime.now()

    print(f"\n📥 RESPONSE:")
    print(f"   Status: {res.status} {res.reason}")

    try:
        response_json = json.loads(response_text)
        print(json.dumps(response_json, indent=6))
    except Exception:
        response_json = response_text
        print(f"   {response_text}")

    # Extract token — try common paths
    if isinstance(response_json, dict):
        if 'data' in response_json and isinstance(response_json['data'], dict):
            token_data = response_json['data']
            TOKEN = (token_data.get('access_token')
                     or token_data.get('token')
                     or token_data.get('accessToken'))
        elif 'access_token' in response_json:
            TOKEN = response_json['access_token']
        elif 'token' in response_json:
            TOKEN = response_json['token']

    if not TOKEN:
        raise KeyError(
            f"Token not found in login response. Keys: {list(response_json.keys()) if isinstance(response_json, dict) else 'N/A'}"
        )

    ALL_RESULTS.append({
        'operation': 'LOGIN',
        'api': f'POST {url}',
        'application_id': None,
        'task_id': None,
        'request_time': request_time.isoformat(),
        'response_time': response_time.isoformat(),
        'request': {
            'url': f"{SCHEME}://{BASE_URL}{url}",
            'method': 'POST',
            'headers': headers,
            'payload': {'email': LOGIN_EMAIL, 'password': '***'}
        },
        'response': {
            'status': res.status,
            'reason': res.reason,
            'body': response_json
        },
        'success': res.status in [200, 201]
    })

    print(f"\n✅ Login successful! Token: {TOKEN[:50]}...")
    return TOKEN


# ── Reassign ──────────────────────────────────────────────────────────────────

def reassign_task(row):
    """
    PUT /workflow/api/tasks/education-loan/{appId}/{taskId}/reassign
    Row fields: appId, taskId, user, role
    """
    conn = _make_connection()

    app_id  = row['appId'].strip()
    task_id = row['taskId'].strip()
    user    = row['user'].strip()
    role    = row['role'].strip()

    url = f"/workflow/api/tasks/education-loan/{app_id}/{task_id}/reassign"

    payload_dict = {
        "user": user,
        "role": role
    }
    payload = json.dumps(payload_dict)

    origin = f"{SCHEME}://{BASE_URL}"

    headers = {
        'accept': 'application/json',
        'accept-language': 'en-GB,en-US;q=0.9,en;q=0.8',
        'authorization': f'Bearer {TOKEN}',
        'content-type': 'application/json',
        'lang': 'en',
        'origin': origin,
        'referer': f'{origin}/support/queues'
    }

    # Print with truncated token
    display_headers = {**headers, 'authorization': f'Bearer {TOKEN[:50]}...'}
    print(f"\n📤 REQUEST:")
    print(f"   URL: {SCHEME}://{BASE_URL}{url}")
    print(f"   Method: POST")
    print(f"   Headers: {json.dumps(display_headers, indent=6)}")
    print(f"   Payload: {json.dumps(payload_dict, indent=6)}")

    request_time = datetime.now()
    conn.request("POST", url, payload, headers)
    res = conn.getresponse()
    data = res.read()
    response_text = data.decode("utf-8")
    response_time = datetime.now()

    print(f"\n📥 RESPONSE:")
    print(f"   Status: {res.status} {res.reason}")
    try:
        response_json = json.loads(response_text)
        print(json.dumps(response_json, indent=6))
    except Exception:
        response_json = response_text
        print(f"   {response_text}")

    ALL_RESULTS.append({
        'operation': 'REASSIGN_TASK',
        'api': f'POST {url}',
        'application_id': app_id,
        'task_id': task_id,
        'request_time': request_time.isoformat(),
        'response_time': response_time.isoformat(),
        'request': {
            'url': f"{SCHEME}://{BASE_URL}{url}",
            'method': 'POST',
            'headers': display_headers,
            'payload': payload_dict
        },
        'response': {
            'status': res.status,
            'reason': res.reason,
            'body': response_json
        },
        'success': res.status in [200, 201, 202, 204]
    })

    return res.status, response_text


# ── CSV ───────────────────────────────────────────────────────────────────────

def read_csv(filepath):
    """Read CSV and return list of dicts, skipping empty rows"""
    data = []
    with open(filepath, 'r', encoding='utf-8') as f:
        reader = csv.DictReader(f)
        for row in reader:
            cleaned = {k.strip(): v.strip() for k, v in row.items() if k}
            if any(cleaned.values()):
                data.append(cleaned)
    return data


# ── Report ────────────────────────────────────────────────────────────────────

def generate_markdown_report():
    """Generate detailed markdown report of all API calls"""
    execution_end_time = datetime.now()
    duration = (execution_end_time - EXECUTION_START_TIME).total_seconds()

    total_calls = len(ALL_RESULTS)
    successful  = sum(1 for r in ALL_RESULTS if r['success'])
    failed      = total_calls - successful
    success_rate_str = f"{(successful / total_calls * 100):.1f}%" if total_calls > 0 else "N/A"

    md_content = f"""# Reassign Tasks Execution Report

**Generated:** {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}  
**Execution Time:** {duration:.2f} seconds  
**Base URL:** {SCHEME}://{BASE_URL}  
**Operator:** {LOGIN_EMAIL}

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
        app_label  = f"`{result['application_id']}`" if result['application_id'] else "N/A"
        task_label = f"`{result['task_id']}`"        if result['task_id']        else "N/A"

        md_content += f"""### {status_icon} Call #{idx}: {result['operation'].replace('_', ' ').title()}

**Application ID:** {app_label}  
**Task ID:** {task_label}  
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

**Payload:**
```json
{json.dumps(result['request']['payload'], indent=2)}
```

#### 📥 Response

**Status Code:** `{result['response']['status']} {result['response']['reason']}`

**Body:**
```json
{json.dumps(result['response']['body'], indent=2) if isinstance(result['response']['body'], dict) else result['response']['body']}
```

---

"""

    report_filename = f"reassign_report_{datetime.now().strftime('%Y%m%d_%H%M%S')}.md"
    with open(report_filename, 'w', encoding='utf-8') as f:
        f.write(md_content)

    print(f"\n📄 Report saved to: reassign/{report_filename}")
    return report_filename


# ── Main ──────────────────────────────────────────────────────────────────────

def main():
    global EXECUTION_START_TIME
    EXECUTION_START_TIME = datetime.now()

    print("=" * 80)
    print("REASSIGN TASKS RUNNER")
    print("=" * 80)
    print(f"Base URL  : {SCHEME}://{BASE_URL}")
    print(f"Operator  : {LOGIN_EMAIL}")
    print(f"CSV File  : {CSV_FILE}")
    print(f"Delay     : {DELAY_SECONDS}s")
    print("=" * 80)

    try:
        login()
    except Exception as e:
        print(f"\n❌ LOGIN FAILED: {e}")
        sys.exit(1)

    try:
        rows = read_csv(CSV_FILE)
    except FileNotFoundError:
        print(f"\n❌ CSV file not found: {CSV_FILE}")
        print("Create the file with columns: appId, taskId, user, role")
        sys.exit(1)

    print(f"\nFound {len(rows)} rows in {CSV_FILE}")

    success_count = 0
    error_count   = 0

    for idx, row in enumerate(rows, 1):
        print(f"\n{'─' * 80}")
        print(f"[{idx}/{len(rows)}] appId={row.get('appId')}  taskId={row.get('taskId')}  user={row.get('user')}  role={row.get('role')}")
        print(f"{'─' * 80}")

        try:
            status, _ = reassign_task(row)
            if status in [200, 201, 202, 204]:
                print(f"\n✅ SUCCESS")
                success_count += 1
            else:
                print(f"\n❌ ERROR (HTTP {status})")
                error_count += 1
        except Exception as e:
            print(f"\n❌ EXCEPTION: {e}")
            error_count += 1

        if idx < len(rows) and DELAY_SECONDS > 0:
            print(f"\n⏳ Waiting {DELAY_SECONDS}s...")
            time.sleep(DELAY_SECONDS)

    print(f"\n{'=' * 80}")
    print(f"REASSIGN SUMMARY: ✅ {success_count} success | ❌ {error_count} errors")
    print(f"{'=' * 80}")

    report_file = generate_markdown_report()
    print(f"\n📄 Detailed report: {report_file}")
    print("=" * 80)


if __name__ == "__main__":
    main()
