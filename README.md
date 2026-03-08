# 🗂️ ID Management System
### Python 3.14 Compatible

A professional Flask web application for managing user identities across enterprise systems: **SAP, WindChill, Box, PMS, and MES**.

---

## ✅ Python 3.14 Compatibility Changes

| Area | Old (Python 3.x) | New (Python 3.14) |
|---|---|---|
| DB driver | `psycopg2-binary` | `psycopg[binary]` (psycopg3) |
| Type hints | `Optional[str]` | `str \| None` (PEP 604) |
| Datetime | `datetime.utcnow()` ❌ removed | `datetime.now(timezone.utc)` |
| DB timestamps | `TIMESTAMP` | `TIMESTAMPTZ` (timezone-aware) |
| Conditionals | `if/elif chains` | `match/case` for system colors |
| Imports | `from __future__ import annotations` added | Forward-ref support |
| DB columns | `database=` kwarg | `dbname=` kwarg (psycopg3) |
| Row access | Tuple index `row[0]` | Dict key `row["id"]` (dict_row) |

---

## 📁 Project Structure
```
id_management/
├── app.py                 ← Main Flask app (Python 3.14 compatible)
├── requirements.txt       ← Updated dependencies
├── setup_database.sql     ← PostgreSQL setup (TIMESTAMPTZ columns)
├── uploads/               ← Temp upload folder (auto-created)
└── templates/
    ├── base.html
    ├── login.html
    ├── dashboard.html
    ├── users.html
    ├── add_user.html
    ├── edit_user.html
    ├── user_detail.html
    ├── system_view.html
    └── upload.html
```

---

## ⚙️ Setup

### 1 — Install Python 3.14 & Dependencies
```bash
# In PyCharm terminal or any shell:
pip install -r requirements.txt
```

> **Note:** `psycopg[binary]` is psycopg **version 3** — a complete rewrite with native async support and Python 3.14 compatibility. It is **not** the same as `psycopg2`.

### 2 — PostgreSQL Setup via pgAdmin

1. Open **pgAdmin 4**
2. Right-click **Databases → Create → Database** → name it `id_management_db`
3. Click on `id_management_db` → **Tools → Query Tool**
4. Open and run `setup_database.sql`
5. You'll see confirmation: `admins: 1`, `users: 4`, `user_ids: 11`

### 3 — Configure DB Connection

In `app.py`, update `DB_CONFIG`:
```python
DB_CONFIG = {
    "host":     "localhost",
    "port":     5432,
    "dbname":   "id_management_db",   # ← psycopg3 uses "dbname" not "database"
    "user":     "postgres",
    "password": "your_pg_password",
}
```

### 4 — Run in PyCharm

- Open the `id_management/` folder in PyCharm
- Set Python interpreter to **Python 3.14** (File → Settings → Project → Python Interpreter)
- Run `app.py` → open **http://localhost:5000**

---

## 🔐 Admin Login

| Field    | Value      |
|----------|------------|
| Username | `admin`    |
| Password | `Admin@123`|

### Generate a New Password Hash (Python 3.14):
```python
import hashlib
print(hashlib.sha256("YourNewPassword".encode()).hexdigest())
```
Then in pgAdmin Query Tool:
```sql
UPDATE admins SET password_hash = '<paste hash>' WHERE username = 'admin';
```

---

## 📊 Excel Import Format

| Column       | Required | Example                  |
|--------------|----------|--------------------------|
| `full_name`  | ✅       | John Smith               |
| `employee_id`| ✅       | EMP001                   |
| `email`      | Optional | john@company.com         |
| `department` | Optional | Engineering              |
| `sap`        | Optional | SAP-JSmith-001           |
| `windchill`  | Optional | WC-JSmith-001            |
| `box`        | Optional | BOX-001-JS               |
| `pms`        | Optional | PMS-MG-002               |
| `mes`        | Optional | MES-AB-004               |

A **Download Template** button is available on the Upload page.

---

## ✨ Features
- ✅ Admin login with SHA-256 password hashing
- ✅ Dashboard with live counts per system
- ✅ Full CRUD for users and system IDs
- ✅ Per-system ID views (SAP, WindChill, Box, PMS, MES)
- ✅ Search across all views
- ✅ Drag-and-drop Excel/CSV batch import
- ✅ Fully responsive (desktop, tablet, mobile)
- ✅ Audit trail (who assigned which ID)
- ✅ Soft delete (deactivate without data loss)
- ✅ Python 3.14 fully compatible
