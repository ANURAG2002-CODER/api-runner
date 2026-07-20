# InCred UAM Bulk API Runner

A set of Python scripts for bulk UAM (User Access Management) operations — creating users, roles, territories, and hierarchies — against the InCred platform via its REST API.

---

## Scripts Overview

| Script | Purpose |
|---|---|
| `simple_runner.py` | Main runner: creates roles, users, and user hierarchies in bulk |
| `update_user.py` | Updates existing users in bulk |
| `verify_logins.py` | Verifies login credentials for all users in a CSV |
| `reassign/reassign_tasks.py` | Reassigns application ownership between users |
| `migration-1/retry_migration.py` | Retries failed migration tasks |
| `migration-1/rollback_migration.py` | Rolls back migrated application assignments |

---

## Prerequisites

- Python 3.6 or higher (no third-party packages required — uses only stdlib)

Verify your Python version:

```bash
python3 --version
```

---

## Setup

### 1. Clone / navigate to the project

```bash
cd "incred-user-creation script"
```

### 2. Create your config file

Copy the template below into a new file called `runner_config.json` in the project root:

```json
{
  "base_url": "https://el.internal-prod.incred.com",
  "login": {
    "email": "admin@uam.com",
    "password": "YOUR_PASSWORD"
  },
  "delay_seconds": 0.5,
  "csv_files": {
    "roles": "New Forex Vendor - roles.csv",
    "territories": "Incred UAM Setup_Prod_16Mar.xlsx - territories.csv",
    "users": "New Forex Vendor - users.csv",
    "hierarchies": "New Forex Vendor - userHierarchies.csv"
  }
}
```

- `base_url` — target environment URL (prod / UAT / local)
- `login` — admin credentials used to obtain a bearer token
- `delay_seconds` — pause between consecutive API calls (use `0.5` for prod to avoid rate limiting)
- `csv_files` — paths to your input CSV files (relative to the project root)

> **Note:** `runner_config.json` is git-ignored and should never be committed. It contains credentials.

---

## CSV File Formats

### roles CSV
| Column | Required | Description |
|---|---|---|
| `roleName` | yes | Unique role identifier |
| `roleLabel` | yes | Human-readable label |
| `roleShortName` | yes | Short abbreviation |

### territories CSV
| Column | Required | Description |
|---|---|---|
| `territoryName` | yes | Unique territory identifier |
| `territoryLabel` | yes | Human-readable label |
| `territoryType` | yes | Type of territory |
| `parentTerritory` | no | Name of parent territory (leave blank for root) |

### users CSV
| Column | Required | Description |
|---|---|---|
| `emailId` | yes | User email — also used as username |
| `password` | yes | Initial password |
| `Role` | yes | Role name (drives attribute prescript logic) |
| `firstName` | no | First name |
| `lastName` | no | Last name |
| `mobileNumber` | no | Mobile number (defaults to email if blank) |
| `APP_ROLES` | no | Comma-separated app roles: `All Applications`, `Queue`, `UAM`, `Masters` |

### userHierarchies CSV
| Column | Required | Description |
|---|---|---|
| `userName` | yes | User email |
| `roleName` | yes | Role to assign |
| `territoryName` | yes | Territory to assign |

---

## Running the Scripts

### Create roles + users + hierarchies (most common)

```bash
python3 simple_runner.py
```

This runs three steps in order:
1. Login → obtain token
2. Create roles (from `csv_files.roles`)
3. Create users (from `csv_files.users`)
4. Create user hierarchies (from `csv_files.hierarchies`)

To also create territories, uncomment the `run_bulk("CREATE TERRITORIES", ...)` block inside `simple_runner.py`.

### Update existing users

```bash
python3 update_user.py
```

Uses the same `runner_config.json`. Point `csv_files.users` at an update CSV.

### Verify user logins

```bash
python3 verify_logins.py
```

Iterates every user in `csv_files.users`, attempts a login, and generates a `login_verification_report_<timestamp>.md`.

---

## Reassign Tasks

The `reassign/` folder has its own config and script for reassigning application ownership.

1. Edit `reassign/reassign_config.json`:

```json
{
  "base_url": "https://el.internal-prod.incred.com",
  "login": {
    "email": "admin@incred.com",
    "password": "YOUR_PASSWORD"
  },
  "delay_seconds": 0.5,
  "csv_file": "Reassign RO(Gopal) - Sheet1.csv"
}
```

2. Run from inside the `reassign/` folder:

```bash
cd reassign
python3 reassign_tasks.py
```

---

## Migration Scripts

The `migration-1/` folder contains scripts for retrying or rolling back application migrations.

1. Edit `migration-1/migration_config.json` with the target environment and application IDs.

2. Run from inside the `migration-1/` folder:

```bash
# Retry failed migrations
cd migration-1
python3 retry_migration.py

# Rollback migrations
python3 rollback_migration.py
```

---

## Output Reports

Every script generates a timestamped Markdown report in its working directory:

| Script | Report pattern |
|---|---|
| `simple_runner.py` / `update_user.py` | `api_execution_report_<YYYYMMDD_HHMMSS>.md` |
| `verify_logins.py` | `login_verification_report_<YYYYMMDD_HHMMSS>.md` |
| `reassign/reassign_tasks.py` | `reassign/reassign_report_<YYYYMMDD_HHMMSS>.md` |
| `migration-1/retry_migration.py` | `migration-1/migration_retry_report_<YYYYMMDD_HHMMSS>.md` |
| `migration-1/rollback_migration.py` | `migration-1/migration_rollback_report_<YYYYMMDD_HHMMSS>.md` |

Reports include a summary table (total calls, successes, failures) and full request/response details for every API call.

---

## User Attribute Prescript Logic

`simple_runner.py` automatically builds `attributes` for each user based on their `Role` and `APP_ROLES` columns:

- `All Applications` → adds dashboard access; applies role-specific `accessFilters` for RO, RM, NSM, ELOpsManager, BranchOpsManager, TeleCallerManager
- `Queue` → appends `SUPPORT_ADMIN` to `APP_ROLES`
- `UAM` → appends `ADMIN` and `SUPERADMIN` to `UAM_ROLES`
- `Masters` → sets `isMastersAllowed: true`
- Advanced search is enabled for all roles **except**: `ExternalRCU`, `FIVendor`, `FIManager`, `ForexVendor`, `Partner`, `Student`

---

## Troubleshooting

**`runner_config.json not found`**
Make sure you created the config file in the same directory where you run the script.

**Token extraction fails**
The login response structure changed. Check the raw response printed in the console and update the token extraction block in `login()`.

**CSV file not found**
Paths in `csv_files` are relative to the project root. Ensure the file name (including spaces) matches exactly, or use the full absolute path.

**Rate limiting / 429 errors**
Increase `delay_seconds` to `1` or higher in your config.

**Connection errors on macOS with HTTPS**
The scripts use Python's stdlib `http.client` — no extra SSL config needed. If you hit certificate errors, ensure your system trust store is up to date.
