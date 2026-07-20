#!/usr/bin/env python3
"""
Verify user logins from users CSV
Attempts login for each user and generates a markdown report
"""

import http.client
import json
import csv
import sys
from datetime import datetime

# Reuse config loader from simple_runner
def load_config():
    try:
        with open('runner_config.json', 'r') as f:
            return json.load(f)
    except FileNotFoundError:
        print("ERROR: runner_config.json not found!")
        sys.exit(1)
    except json.JSONDecodeError as e:
        print(f"ERROR: Invalid JSON in runner_config.json: {e}")
        sys.exit(1)

# Reuse CSV reader from simple_runner
def read_csv(filepath):
    data = []
    with open(filepath, 'r', encoding='utf-8') as f:
        reader = csv.DictReader(f)
        for row in reader:
            cleaned = {k: v for k, v in row.items() if k and k.strip()}
            if cleaned:
                data.append(cleaned)
    return data

CONFIG = load_config()
BASE_URL = CONFIG['base_url']
USERS_CSV = CONFIG['csv_files']['users']

ALL_RESULTS = []
EXECUTION_START_TIME = None


def login_user(email, password):
    """Attempt login for a single user"""
    # Detect HTTP vs HTTPS from base_url
    if BASE_URL.startswith("https://"):
        conn = http.client.HTTPSConnection(BASE_URL.replace("https://", ""))
    elif BASE_URL.startswith("http://"):
        conn = http.client.HTTPConnection(BASE_URL.replace("http://", ""))
    else:
        conn = http.client.HTTPSConnection(BASE_URL)

    payload = json.dumps({
        "email": email,
        "password": password
    })
    headers = {
        'realmName': 'incred',
        'Content-Type': 'application/json'
    }
    url = "/uam/auth/login"

    print(f"\n{'─'*80}")
    print(f"👤 User: {email}")
    print(f"{'─'*80}")
    print(f"\n📤 REQUEST:")
    print(f"   URL: {BASE_URL}{url}")
    print(f"   Payload: {{ \"email\": \"{email}\", \"password\": \"{password}\" }}")

    request_time = datetime.now()
    try:
        conn.request("POST", url, payload, headers)
        res = conn.getresponse()
        data = res.read()
        response_text = data.decode("utf-8")
        response_time = datetime.now()

        print(f"\n📥 RESPONSE:")
        print(f"   Status: {res.status} {res.reason}")
        try:
            response_json = json.loads(response_text)
            print(f"   Body: {json.dumps(response_json, indent=6)}")
        except:
            response_json = response_text
            print(f"   Body: {response_text}")

        success = res.status in [200, 201]
        print(f"\n{'✅ LOGIN SUCCESS' if success else '❌ LOGIN FAILED'}")

        return {
            'email': email,
            'request_time': request_time.isoformat(),
            'response_time': response_time.isoformat(),
            'request': {
                'url': f"{BASE_URL}{url}",
                'method': 'POST',
                'payload': {"email": email, "password": password}
            },
            'response': {
                'status': res.status,
                'reason': res.reason,
                'body': response_json
            },
            'success': success,
            'error': None
        }

    except Exception as e:
        print(f"\n❌ EXCEPTION: {str(e)}")
        return {
            'email': email,
            'request_time': request_time.isoformat(),
            'response_time': datetime.now().isoformat(),
            'request': {
                'url': f"{BASE_URL}{url}",
                'method': 'POST',
                'payload': {"email": email, "password": password}
            },
            'response': None,
            'success': False,
            'error': str(e)
        }


def generate_report(results):
    """Generate markdown report of all login attempts"""
    execution_end_time = datetime.now()
    duration = (execution_end_time - EXECUTION_START_TIME).total_seconds()

    total = len(results)
    successful = sum(1 for r in results if r['success'])
    failed = total - successful

    md = f"""# User Login Verification Report

**Generated:** {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}
**Execution Time:** {duration:.2f} seconds
**Base URL:** {BASE_URL}
**Users CSV:** {USERS_CSV}

---

## 📊 Summary

| Metric | Count |
|--------|-------|
| **Total Users** | {total} |
| **✅ Login Success** | {successful} |
| **❌ Login Failed** | {failed} |
| **Success Rate** | {(successful/total*100):.1f}% |

---

## 🔍 Results Overview

| # | Email | Status | HTTP Code |
|---|-------|--------|-----------|
"""

    for idx, r in enumerate(results, 1):
        status_icon = "✅" if r['success'] else "❌"
        http_code = r['response']['status'] if r['response'] else "ERROR"
        md += f"| {idx} | `{r['email']}` | {status_icon} {'Success' if r['success'] else 'Failed'} | {http_code} |\n"

    md += "\n---\n\n## 📝 Detailed Results\n\n"

    for idx, r in enumerate(results, 1):
        status_icon = "✅" if r['success'] else "❌"

        md += f"""### {status_icon} #{idx}: {r['email']}

**Status:** {'✅ Login Successful' if r['success'] else '❌ Login Failed'}
**Request Time:** {r['request_time']}
**Response Time:** {r['response_time']}

#### 📤 Request

**URL:** `{r['request']['url']}`

**Payload:**
```json
{json.dumps(r['request']['payload'], indent=2)}
```

#### 📥 Response

"""
        if r['error']:
            md += f"**Error:** `{r['error']}`\n\n"
        elif r['response']:
            md += f"**Status Code:** `{r['response']['status']} {r['response']['reason']}`\n\n"
            md += "**Body:**\n```json\n"
            md += json.dumps(r['response']['body'], indent=2) if isinstance(r['response']['body'], dict) else str(r['response']['body'])
            md += "\n```\n\n"

        md += "---\n\n"

    filename = f"login_verification_report_{datetime.now().strftime('%Y%m%d_%H%M%S')}.md"
    with open(filename, 'w', encoding='utf-8') as f:
        f.write(md)

    print(f"\n📄 Report saved to: {filename}")
    return filename


def main():
    global EXECUTION_START_TIME
    EXECUTION_START_TIME = datetime.now()

    print("="*80)
    print("USER LOGIN VERIFICATION")
    print("="*80)
    print(f"Base URL: {BASE_URL}")
    print(f"Users CSV: {USERS_CSV}")
    print("="*80)

    try:
        users = read_csv(USERS_CSV)
        print(f"\nFound {len(users)} users to verify")

        for idx, user in enumerate(users, 1):
            email = user.get('emailId', '').strip()
            password = user.get('password', '').strip()

            if not email or not password:
                print(f"\n⚠️  Skipping row {idx}: missing emailId or password")
                continue

            print(f"\n[{idx}/{len(users)}]")
            result = login_user(email, password)
            ALL_RESULTS.append(result)

    except Exception as e:
        print(f"\n❌ ERROR: {str(e)}")

    finally:
        print("\n" + "="*80)
        print("GENERATING REPORT...")
        print("="*80)

        try:
            report_file = generate_report(ALL_RESULTS)

            total = len(ALL_RESULTS)
            success = sum(1 for r in ALL_RESULTS if r['success'])
            failed = total - success

            print("\n" + "="*80)
            print("SUMMARY")
            print("="*80)
            print(f"Total Users: {total}")
            print(f"✅ Success: {success}")
            print(f"❌ Failed: {failed}")
            print(f"Success Rate: {(success/total*100):.1f}%" if total > 0 else "No results")
            print(f"\n📄 Report: {report_file}")
            print("="*80)
        except Exception as e:
            print(f"❌ ERROR generating report: {str(e)}")


if __name__ == "__main__":
    main()
