#!/usr/bin/env python3
"""
UAM Update User Runner - reuses login and run_bulk from simple_runner
"""

import sys
import json
from datetime import datetime

# Import shared utilities from simple_runner
from simple_runner import (
    login,
    run_bulk,
    build_user_attributes,
    read_csv,
    generate_markdown_report,
    _make_connection,
    BASE_URL,
    SCHEME,
    LOGIN_EMAIL,
    DELAY_SECONDS,
    USERS_CSV,
    ALL_RESULTS,
)
import http.client
import simple_runner


def update_user(user_data):
    """Update a single user"""
    conn = _make_connection()

    # Build attributes
    role = user_data.get('Role', '')
    app_roles = user_data.get('APP_ROLES', '')
    attributes = build_user_attributes(role, app_roles)

    email_id = user_data['emailId']
    # password = user_data.get('password', 'Finvolv@123').strip()
    password = 'Finvolv@123'
    first_name = user_data.get('firstName', '').strip()
    last_name = user_data.get('lastName', '').strip()

    mobile_number = user_data.get('mobileNumber', '').strip() or email_id

    # Add firstName/lastName into attributes if present
    if first_name:
        attributes['firstName'] = first_name
        attributes['lastName'] = last_name

    payload_dict = {
        "user": {
            "userName": email_id,
            "emailId": email_id,
            "mobileNumber": mobile_number,
            "attributes": attributes
        },
        "password": password,
        "encoded": False,
        "enableMFA": False
    }

    payload = json.dumps(payload_dict)

    headers = {
        'Authorization': simple_runner.TOKEN[:50] + "...",
        'Content-Type': 'application/json'
    }

    url = "/uam/users/update"

    print(f"\n📤 REQUEST:")
    print(f"   URL: {SCHEME}://{BASE_URL}{url}")
    print(f"   Method: POST")
    print(f"   Headers: {json.dumps(headers, indent=6)}")
    print(f"   Payload: {json.dumps(payload_dict, indent=6)}")

    headers['Authorization'] = simple_runner.TOKEN  # Use full token for actual request

    request_time = datetime.now()
    conn.request("POST", url, payload, headers)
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
    except:
        response_json = response_text
        print(f"   {response_text}")

    # Track result
    ALL_RESULTS.append({
        'operation': 'UPDATE_USER',
        'api': f'POST {url}',
        'request_time': request_time.isoformat(),
        'response_time': response_time.isoformat(),
        'request': {
            'url': f"{SCHEME}://{BASE_URL}{url}",
            'method': 'POST',
            'headers': {'Authorization': simple_runner.TOKEN[:50] + "...", 'Content-Type': 'application/json'},
            'payload': payload_dict
        },
        'response': {
            'status': res.status,
            'reason': res.reason,
            'body': response_json
        },
        'success': res.status in [200, 201]
    })

    return res.status, response_text


def main():
    """Main function"""
    simple_runner.EXECUTION_START_TIME = datetime.now()

    print("=" * 80)
    print("UAM UPDATE USER RUNNER")
    print("=" * 80)
    print(f"Configuration loaded from: runner_config.json")
    print(f"Base URL: {BASE_URL}")
    print(f"Login Email: {LOGIN_EMAIL}")
    print(f"Delay: {DELAY_SECONDS} seconds")
    print("=" * 80)

    try:
        # Admin login
        login()

        # Run bulk update
        try:
            run_bulk("UPDATE USERS", USERS_CSV, update_user)
        except Exception as e:
            print(f"\n❌ ERROR in UPDATE USERS: {str(e)}")

        print("\n" + "=" * 80)
        print("ALL OPERATIONS COMPLETE!")
        print("=" * 80)

    except Exception as e:
        print(f"\n❌ FATAL ERROR: {str(e)}")
        import traceback
        traceback.print_exc()

    finally:
        generate_markdown_report()


if __name__ == "__main__":
    main()
