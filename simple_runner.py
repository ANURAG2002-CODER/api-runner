#!/usr/bin/env python3
"""
Simple UAM Bulk API Runner
"""

import http.client
import json
import csv
import time
import sys
from datetime import datetime

# Load configuration from file
def load_config():
    """Load configuration from runner_config.json"""
    try:
        with open('runner_config.json', 'r') as f:
            return json.load(f)
    except FileNotFoundError:
        print("ERROR: runner_config.json not found!")
        print("Please create runner_config.json with your configuration.")
        sys.exit(1)
    except json.JSONDecodeError as e:
        print(f"ERROR: Invalid JSON in runner_config.json: {e}")
        sys.exit(1)

# Load config
CONFIG = load_config()

# Configuration from file - strip scheme if present, strack protocol
_raw_url = CONFIG['base_url']
USE_HTTPS = not _raw_url.startswith('http://')
BASE_URL = _raw_url.replace('https://', '').replace('http://', '').rstrip('/')

def _make_connection():
    """Return the appropriate HTTP(S) connection based on config"""
    if USE_HTTPS:
        return http.client.HTTPSConnection(BASE_URL)
    return http.client.HTTPConnection(BASE_URL)

SCHEME = "https" if USE_HTTPS else "http"
LOGIN_EMAIL = CONFIG['login']['email']
LOGIN_PASSWORD = CONFIG['login']['password']
DELAY_SECONDS = CONFIG['delay_seconds']

# CSV Files from config
ROLES_CSV = CONFIG['csv_files']['roles']
TERRITORIES_CSV = CONFIG['csv_files']['territories']
USERS_CSV = CONFIG['csv_files']['users']
HIERARCHIES_CSV = CONFIG['csv_files']['hierarchies']

# Global token and results tracking
TOKEN = None
ALL_RESULTS = []
EXECUTION_START_TIME = None


def login():
    """Login and get token"""
    global TOKEN
    print("\n" + "="*80)
    print("LOGGING IN...")
    print("="*80)
    
    conn = _make_connection()
    payload = json.dumps({
        "email": LOGIN_EMAIL,
        "password": LOGIN_PASSWORD
    })
    headers = {
        'realmName': 'incred',
        'Content-Type': 'application/json'
    }
    
    url = "/uam/auth/login"
    
    print(f"\n📤 REQUEST:")
    print(f"   URL: {SCHEME}://{BASE_URL}{url}")
    print(f"   Method: POST")
    print(f"   Headers: {json.dumps(headers, indent=6)}")
    print(f"   Payload: {json.dumps(json.loads(payload), indent=6)}")
    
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
        print(f"   {response_text}")
    
    # Extract token from response - try common token paths
    response_json = json.loads(response_text)
    if 'data' in response_json and isinstance(response_json['data'], dict):
        token_data = response_json['data']
        TOKEN = token_data.get('access_token') or token_data.get('token') or token_data.get('accessToken')
    elif 'access_token' in response_json:
        TOKEN = response_json['access_token']
    elif 'token' in response_json:
        TOKEN = response_json['token']
    else:
        print(f"\n❌ Could not extract token. Full response:\n{json.dumps(response_json, indent=2)}")
        raise KeyError(f"Token not found in response. Keys available: {list(response_json.keys())}")
    
    # Track result
    ALL_RESULTS.append({
        'operation': 'LOGIN',
        'api': 'POST /uam/auth/login',
        'request_time': request_time.isoformat(),
        'response_time': response_time.isoformat(),
        'request': {
            'url': f"{SCHEME}://{BASE_URL}{url}",
            'method': 'POST',
            'headers': headers,
            'payload': json.loads(payload)
        },
        'response': {
            'status': res.status,
            'reason': res.reason,
            'body': response_json
        },
        'success': res.status in [200, 201]
    })
    
    print(f"\n✓ Login successful!")
    print(f"   Token: {TOKEN[:50]}...")
    return TOKEN


def create_role(role_data):
    """Create a single role"""
    conn = _make_connection()
    
    payload_dict = {
        "roleName": role_data['roleName'],
        "roleLabel": role_data['roleLabel'],
        "roleShortName": role_data['roleShortName'],
        "accessLevel": 1,
        "attributes": {}
    }
    payload = json.dumps(payload_dict)
    
    headers = {
        'Authorization': TOKEN[:50] + "...",
        'Content-Type': 'application/json'
    }
    
    url = "/uam/roles/create"
    
    print(f"\n📤 REQUEST:")
    print(f"   URL: {SCHEME}://{BASE_URL}{url}")
    print(f"   Method: POST")
    print(f"   Headers: {json.dumps(headers, indent=6)}")
    print(f"   Payload: {json.dumps(payload_dict, indent=6)}")
    
    headers['Authorization'] = TOKEN  # Use full token for actual request
    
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
        'operation': 'CREATE_ROLE',
        'api': f'POST {url}',
        'request_time': request_time.isoformat(),
        'response_time': response_time.isoformat(),
        'request': {
            'url': f"{SCHEME}://{BASE_URL}{url}",
            'method': 'POST',
            'headers': {'Authorization': TOKEN[:50] + "...", 'Content-Type': 'application/json'},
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


def create_territory(territory_data):
    """Create a single territory"""
    conn = _make_connection()
    
    # Build payload with prescript logic
    payload_dict = {
        "territoryName": territory_data['territoryName'],
        "territoryLabel": territory_data['territoryLabel'],
        "territoryType": territory_data['territoryType']
    }
    
    # Prescript logic: Only add parentTerritory if it has a valid value
    parent_territory = territory_data.get('parentTerritory', '').strip()
    
    # Check if parentTerritory is null, empty, or unresolved
    is_null_like = (
        not parent_territory or 
        parent_territory.lower() == 'null' or
        parent_territory.lower() == 'none' or
        parent_territory == ''
    )
    
    # Only add parentTerritory to payload if it has a valid value
    if not is_null_like:
        payload_dict['parentTerritory'] = parent_territory
    else:
        # If it's "null" string, convert to actual null (None in Python)
        if parent_territory.lower() == 'null':
            payload_dict['parentTerritory'] = None
    # If empty string, the key is omitted from the JSON body
    
    payload = json.dumps(payload_dict)
    
    headers = {
        'Authorization': TOKEN[:50] + "...",
        'Content-Type': 'application/json'
    }
    
    url = "/uam/territories/create?productName=educationLoan&organizationName=incred"
    
    print(f"\n📤 REQUEST:")
    print(f"   URL: {SCHEME}://{BASE_URL}{url}")
    print(f"   Method: POST")
    print(f"   Headers: {json.dumps(headers, indent=6)}")
    print(f"   Payload: {json.dumps(payload_dict, indent=6)}")
    
    headers['Authorization'] = TOKEN  # Use full token for actual request
    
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
        'operation': 'CREATE_TERRITORY',
        'api': f'POST {url}',
        'request_time': request_time.isoformat(),
        'response_time': response_time.isoformat(),
        'request': {
            'url': f"{SCHEME}://{BASE_URL}{url}",
            'method': 'POST',
            'headers': {'Authorization': TOKEN[:50] + "...", 'Content-Type': 'application/json'},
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


def build_user_attributes(role, app_roles=""):
    """Build user attributes based on role and APP_ROLES"""
    attributes = {
        "IB_ROLES": ["superadmin"],
        "UAM_ROLES": ["VIEW"],
        "APP_ROLES": ["WORKSPACE_ADMIN"],
        "USER_ACCESS_ROLES": {
            "workspace": {
                "applications": {
                    "dashboard": [{"key": "myApplications"}]
                },
                "search": [{"key": "quickSearch"}]
            }
        },
        "isMastersAllowed": False
    }
    
    # Role mappings
    roles_to_app_map = {
        "RO": "SalesRoApplication",
        "RM": "SalesRmApplication",
        "NSM": "SalesNsmApplication",
        "ELOpsManager": "ElOpsApplication",
        "BranchOpsManager": "BranchOpsApplication",
        "TeleCallerManager": "SalesTelecallerManagerApplication",
        "RiskManager": "RiskManagerApplication",
        "CollectionsManager": "RiskManagerApplication"
    }
    
    # Process APP_ROLES
    if app_roles:
        if "All Applications" in app_roles:
            all_app_obj = {"key": "allApplications"}
            if role in roles_to_app_map:
                all_app_obj["accessFilters"] = roles_to_app_map[role]
            attributes["USER_ACCESS_ROLES"]["workspace"]["applications"]["dashboard"].append(all_app_obj)
        
        if "Queue" in app_roles:
            attributes["APP_ROLES"].append("SUPPORT_ADMIN")
        
        if "UAM" in app_roles:
            attributes["UAM_ROLES"].append("ADMIN")
            attributes["UAM_ROLES"].append("SUPERADMIN")
        
        if "Masters" in app_roles:
            attributes["isMastersAllowed"] = True
    
    # Advanced search
    no_advanced_search = ["ExternalRCU", "FIVendor", "FIManager", "ForexVendor", "Partner", "Student"]
    if role not in no_advanced_search:
        attributes["USER_ACCESS_ROLES"]["workspace"]["search"].append({"key": "advancedSearch"})
    
    return attributes


def create_user(user_data):
    """Create a single user"""
    conn = _make_connection()
    
    # Build attributes
    role = user_data.get('Role', '')
    app_roles = user_data.get('APP_ROLES', '')
    attributes = build_user_attributes(role, app_roles)
    
    email_id = user_data['emailId']
    password = user_data.get('password', 'Finvolv@123').strip()
    # password = 'Finvolv@123'
    first_name = user_data.get('firstName', '').strip()
    last_name = user_data.get('lastName', '').strip()
    mobile_number = user_data.get('mobileNumber', '').strip() or email_id
    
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
    
    # Only add firstName/lastName if firstName has a value
    if first_name:
        payload_dict["firstName"] = first_name
        payload_dict["lastName"] = last_name  # send empty string if lastName is missing
    payload = json.dumps(payload_dict)
    
    headers = {
        'Authorization': TOKEN[:50] + "...",
        'Content-Type': 'application/json'
    }
    
    url = "/uam/users/create"
    
    print(f"\n📤 REQUEST:")
    print(f"   URL: {SCHEME}://{BASE_URL}{url}")
    print(f"   Method: POST")
    print(f"   Headers: {json.dumps(headers, indent=6)}")
    print(f"   Payload: {json.dumps(payload_dict, indent=6)}")
    
    headers['Authorization'] = TOKEN  # Use full token for actual request
    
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
        'operation': 'CREATE_USER',
        'api': f'POST {url}',
        'request_time': request_time.isoformat(),
        'response_time': response_time.isoformat(),
        'request': {
            'url': f"{SCHEME}://{BASE_URL}{url}",
            'method': 'POST',
            'headers': {'Authorization': TOKEN[:50] + "...", 'Content-Type': 'application/json'},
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


def create_user_hierarchy(hierarchy_data):
    """Create a single user hierarchy"""
    conn = _make_connection()
    
    payload_dict = {
        "user": {
            "userName": hierarchy_data['userName']
        },
        "role": {
            "roleName": hierarchy_data['roleName']
        },
        "territory": {
            "territoryName": hierarchy_data['territoryName']
        }
    }
    payload = json.dumps(payload_dict)
    
    headers = {
        'Authorization': TOKEN[:50] + "...",
        'Content-Type': 'application/json'
    }
    
    url = "/uam/userHierarchies/create?productName=educationLoan&organizationName=incred"
    
    print(f"\n📤 REQUEST:")
    print(f"   URL: {SCHEME}://{BASE_URL}{url}")
    print(f"   Method: POST")
    print(f"   Headers: {json.dumps(headers, indent=6)}")
    print(f"   Payload: {json.dumps(payload_dict, indent=6)}")
    
    headers['Authorization'] = TOKEN  # Use full token for actual request
    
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
        'operation': 'CREATE_USER_HIERARCHY',
        'api': f'POST {url}',
        'request_time': request_time.isoformat(),
        'response_time': response_time.isoformat(),
        'request': {
            'url': f"{SCHEME}://{BASE_URL}{url}",
            'method': 'POST',
            'headers': {'Authorization': TOKEN[:50] + "...", 'Content-Type': 'application/json'},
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


def read_csv(filepath):
    """Read CSV file"""
    data = []
    with open(filepath, 'r', encoding='utf-8') as f:
        reader = csv.DictReader(f)
        for row in reader:
            cleaned = {k: v for k, v in row.items() if v and v.strip()}
            if cleaned:
                data.append(cleaned)
    return data


def generate_markdown_report():
    """Generate detailed markdown report of all API calls"""
    global EXECUTION_START_TIME
    
    execution_end_time = datetime.now()
    duration = (execution_end_time - EXECUTION_START_TIME).total_seconds()
    
    # Calculate statistics
    total_calls = len(ALL_RESULTS)
    successful = sum(1 for r in ALL_RESULTS if r['success'])
    failed = total_calls - successful
    
    # Group by operation
    operations = {}
    for result in ALL_RESULTS:
        op = result['operation']
        if op not in operations:
            operations[op] = {'total': 0, 'success': 0, 'failed': 0}
        operations[op]['total'] += 1
        if result['success']:
            operations[op]['success'] += 1
        else:
            operations[op]['failed'] += 1
    
    success_rate_str = f"{(successful/total_calls*100):.1f}%" if total_calls > 0 else "N/A"

    # Generate markdown
    md_content = f"""# UAM API Execution Report

**Generated:** {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}  
**Execution Time:** {duration:.2f} seconds  
**Base URL:** {BASE_URL}

---

## 📊 Summary

| Metric | Count |
|--------|-------|
| **Total API Calls** | {total_calls} |
| **✅ Successful** | {successful} |
| **❌ Failed** | {failed} |
| **Success Rate** | {success_rate_str} |

---

## 📈 Operations Breakdown

"""
    
    for op_name, stats in operations.items():
        success_rate = (stats['success'] / stats['total'] * 100) if stats['total'] > 0 else 0
        md_content += f"""### {op_name.replace('_', ' ').title()}

| Metric | Count |
|--------|-------|
| Total | {stats['total']} |
| ✅ Success | {stats['success']} |
| ❌ Failed | {stats['failed']} |
| Success Rate | {success_rate:.1f}% |

"""
    
    md_content += "\n---\n\n## 📝 Detailed API Calls\n\n"
    
    # Add detailed results
    for idx, result in enumerate(ALL_RESULTS, 1):
        status_icon = "✅" if result['success'] else "❌"
        
        md_content += f"""### {status_icon} Call #{idx}: {result['operation'].replace('_', ' ').title()}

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
    
    # Write to file
    report_filename = f"api_execution_report_{datetime.now().strftime('%Y%m%d_%H%M%S')}.md"
    with open(report_filename, 'w', encoding='utf-8') as f:
        f.write(md_content)
    
    print(f"\n📄 Detailed report saved to: {report_filename}")
    return report_filename


def run_bulk(operation_name, csv_file, api_function):
    """Run bulk operation"""
    print("\n" + "="*80)
    print(f"RUNNING: {operation_name}")
    print("="*80)
    
    data = read_csv(csv_file)
    print(f"Found {len(data)} records in {csv_file}")
    
    success = 0
    errors = 0
    
    for idx, record in enumerate(data, 1):
        print(f"\n{'─'*80}")
        print(f"[{idx}/{len(data)}] Processing Record")
        print(f"{'─'*80}")
        
        try:
            status, response = api_function(record)
            
            if status in [200, 201]:
                print(f"\n✅ SUCCESS")
                success += 1
            else:
                print(f"\n❌ ERROR")
                errors += 1
            
            # Delay between requests
            if idx < len(data) and DELAY_SECONDS > 0:
                print(f"\n⏳ Waiting {DELAY_SECONDS} seconds before next request...")
                time.sleep(DELAY_SECONDS)
                
        except Exception as e:
            print(f"\n❌ EXCEPTION: {str(e)}")
            errors += 1
    
    print(f"\n{'='*80}")
    print(f"{operation_name} SUMMARY: ✅ {success} success | ❌ {errors} errors")
    print(f"{'='*80}")


def main():
    """Main function"""
    global EXECUTION_START_TIME
    
    EXECUTION_START_TIME = datetime.now()
    
    print("="*80)
    print("UAM BULK API RUNNER")
    print("="*80)
    print(f"Configuration loaded from: runner_config.json")
    print(f"Base URL: {BASE_URL}")
    print(f"Login Email: {LOGIN_EMAIL}")
    print(f"Delay: {DELAY_SECONDS} seconds")
    print("="*80)
    
    try:
        # Login
        login()
        
        # # Run operations
        # try:
        #     run_bulk("CREATE ROLES", ROLES_CSV, create_role)
        # except Exception as e:
        #     print(f"\n❌ ERROR in CREATE ROLES: {str(e)}")
        
        # try:
        #     run_bulk("CREATE TERRITORIES", TERRITORIES_CSV, create_territory)
        # except Exception as e:
        #     print(f"\n❌ ERROR in CREATE TERRITORIES: {str(e)}")
        
        try:
            run_bulk("CREATE USERS", USERS_CSV, create_user)
        except Exception as e:
            print(f"\n❌ ERROR in CREATE USERS: {str(e)}")
        
        try:
            run_bulk("CREATE USER HIERARCHIES", HIERARCHIES_CSV, create_user_hierarchy)
        except Exception as e:
            print(f"\n❌ ERROR in CREATE USER HIERARCHIES: {str(e)}")
        
        print("\n" + "="*80)
        print("ALL OPERATIONS COMPLETE!")
        print("="*80)
        
    except Exception as e:
        print(f"\n❌ CRITICAL ERROR: {str(e)}")
        print("Generating report with available data...")
    
    finally:
        # Always generate markdown report, even if there were errors
        print("\n" + "="*80)
        print("GENERATING DETAILED REPORT...")
        print("="*80)
        
        try:
            report_file = generate_markdown_report()
            
            print("\n" + "="*80)
            print("EXECUTION SUMMARY")
            print("="*80)
            total = len(ALL_RESULTS)
            if total > 0:
                success = sum(1 for r in ALL_RESULTS if r['success'])
                failed = total - success
                print(f"Total API Calls: {total}")
                print(f"✅ Successful: {success}")
                print(f"❌ Failed: {failed}")
                print(f"Success Rate: {(success/total*100):.1f}%")
                print(f"\n📄 Detailed report: {report_file}")
            else:
                print("No API calls were made.")
            print("="*80)
        except Exception as e:
            print(f"❌ ERROR generating report: {str(e)}")
    print("="*80)
    
    # Generate markdown report
    print("\n" + "="*80)
    print("GENERATING DETAILED REPORT...")
    print("="*80)
    report_file = generate_markdown_report()
    
    print("\n" + "="*80)
    print("EXECUTION SUMMARY")
    print("="*80)
    total = len(ALL_RESULTS)
    success = sum(1 for r in ALL_RESULTS if r['success'])
    failed = total - success
    print(f"Total API Calls: {total}")
    print(f"✅ Successful: {success}")
    print(f"❌ Failed: {failed}")
    print(f"Success Rate: {(success/total*100):.1f}%")
    print(f"\n📄 Detailed report: {report_file}")
    print("="*80)


if __name__ == "__main__":
    main()
