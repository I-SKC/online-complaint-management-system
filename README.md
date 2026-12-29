# Online Complaint Management System (OCMS)

A full-stack web application where users submit and track complaints, and
administrators review, resolve and close them. Built with Flask and MySQL for
the BITS Pilani WILP B.Sc. Design & Computing capstone project.

- **Course:** S1-26_BSDCHZC499T
- **Student:** Kalle Rukmini
- **BITS ID:** 202217B3690
- **Supervisor:** Shashank Mishra
- **Repository:** <https://github.com/I-SKC/online-complaint-management-system>

## Tech stack

| Layer    | Technology |
|----------|------------|
| Frontend | HTML5, CSS3, Vanilla JavaScript, Bootstrap 5 (CDN) |
| Backend  | Python 3, Flask, Flask-WTF (CSRF), Flask sessions, Werkzeug password hashing, python-dotenv |
| Database | MySQL 8 with `PyMySQL`, parameterized SQL only (no ORM) |
| Tests    | pytest |

## Features

### User role

- Register with server-side and client-side validation. Duplicate emails are blocked.
- Login, logout, update profile and change password.
- Dashboard with stat cards (Total, Submitted, Under Review, In Progress, Resolved, Closed) and recent complaints.
- Submit a complaint. OCMS generates a unique reference number `OCMS-YYYY-XXXXXX` and logs the first history entry.
- Track a complaint by reference number, or open it from the user's own complaint list.
- Complaint details show the full lifecycle, admin remarks, resolution details and history.
- A user sees only their own complaints.

### Admin role

- Separate login page at `/admin/login`. Admin accounts are created only with `init_admin.py`.
- Dashboard with complaint statistics, user count, category count and recent complaints.
- Manage complaints: search by reference number, subject, user name or user email; filter by category and status.
- Update status, category, admin remarks and resolution details on any complaint. Every change is saved in `complaint_history`.
- `resolved_at` is set when the status becomes Resolved or Closed, and cleared when the complaint is reopened.
- Manage categories: add, edit and delete. A category that is used by complaints cannot be deleted.

### Complaint lifecycle

```
Submitted  ->  Under Review  ->  In Progress  ->  Resolved  ->  Closed
```

- A new complaint always starts as **Submitted**.
- The admin moves the complaint through the lifecycle and can reopen it (the status can move back).
- **Resolved** and **Closed** set the resolution timestamp.
- Each status, category, remark or resolution change adds one row to `complaint_history`, with the actor, old value and new value.

### Security

- CSRF protection on every form (`Flask-WTF`).
- Role-based access control (RBAC) with decorators: users get `403` on admin pages, admins get `403` on user-only pages.
- Passwords are stored only as Werkzeug hashes (`generate_password_hash` / `check_password_hash`), never as plain text.
- All SQL uses parameterized queries.
- Secrets and database credentials live in `.env`, which is ignored by Git. Only `.env.example` with placeholders is committed.
- Friendly error pages for 400, 403, 404, 405, 500 and database connection failures.

> Note: OCMS does not send email or SMS. Users see updates by logging in and tracking their complaint.

## Project structure

```
online_complaint_management/
├── app.py                  # Flask app factory, error handlers, home route
├── config.py               # Reads settings from .env
├── requirements.txt        # Pinned Python packages
├── database.sql            # Schema + sample categories (run in DBeaver or mysql CLI)
├── init_admin.py           # Creates the first admin account (hashed password)
├── .env.example            # Copy to .env and fill in your values
├── .gitignore              # Keeps secrets, virtual envs and temp files out of Git
├── models/
│   ├── db.py               # PyMySQL connection, query helpers, transactions
│   ├── user.py             # users table + password helpers
│   └── complaint.py        # categories, complaints, history, statistics
├── routes/
│   ├── __init__.py         # Blueprint registration
│   ├── decorators.py       # login_required, user_required, admin_required
│   ├── auth.py             # register, login, logout, admin login/logout
│   ├── user.py             # dashboard, profile, change password
│   ├── complaints.py       # submit, track, view own complaint
│   └── admin.py            # admin dashboard, complaints, categories
├── templates/              # Jinja2 templates (Bootstrap 5 layout)
├── static/
│   ├── css/style.css
│   └── js/script.js
└── tests/
    ├── conftest.py         # Fixtures (test database, app, client, helpers)
    ├── test_auth.py
    └── test_complaints.py
```

The database has four tables: `users`, `categories`, `complaints` and
`complaint_history`, with foreign keys and indexes. `database.sql` creates the
`online_complaint_management` database, the tables and six sample categories
(Technical Support, Billing, Service Quality, Facilities, Security, Other).

## Requirements

- Python 3.9 or newer
- MySQL 8 server running on `localhost:3306`
- A MySQL client such as DBeaver (optional, the `mysql` CLI also works)

## Setup

Pick the macOS/Linux steps or the Windows steps. Both use the same database
and the same `.env` file format.

### 1. Get the code and open the project

```bash
git clone https://github.com/I-SKC/online-complaint-management-system.git
cd online-complaint-management-system
```

Open the `online_complaint_management/` folder in VS Code.

### 2. Create the virtual environment and install packages

**macOS / Linux**

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

**Windows (PowerShell)**

```powershell
py -3 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

In VS Code, press `Cmd+Shift+P` (macOS) or `Ctrl+Shift+P` (Windows), choose
**Python: Select Interpreter**, and select the `.venv` interpreter.

### 3. Create the database

**Option A: DBeaver**

1. Connect to your local MySQL server (host `localhost`, port `3306`, user `root`, your password).
2. Open `database.sql` (File > Open File...) or paste it into a new SQL Editor.
3. Run the whole script: **Alt+X** (Execute SQL Script).

**Option B: terminal**

```bash
mysql -u root -p < database.sql
```

The script is safe to run more than once. It creates or updates only the
`online_complaint_management` database.

### 4. Create the `.env` file

**macOS / Linux**

```bash
cp .env.example .env
```

**Windows (PowerShell)**

```powershell
Copy-Item .env.example .env
```

Generate a session signing key:

```bash
python -c "import secrets; print(secrets.token_hex(32))"
```

Edit `.env` and set these values to match your MySQL connection in DBeaver:

```ini
SECRET_KEY=<paste the generated key here>
FLASK_DEBUG=1
DB_HOST=localhost
DB_PORT=3306
DB_USER=root
DB_PASSWORD=your_mysql_password
DB_NAME=online_complaint_management
```

`.env` holds real secrets. Never commit it, and never paste its values into
issues, chat or screenshots.

### 5. Create the admin account

```bash
python init_admin.py
```

The script asks for the admin name, email, mobile number and password. The
password is typed without echo and must be 8-64 characters with at least one
letter and one number. Only the Werkzeug hash is stored.

You can also pass the values as environment variables (or put them in `.env`):

**macOS / Linux**

```bash
ADMIN_FULL_NAME="OCMS Administrator" ADMIN_EMAIL="admin@example.com" \
ADMIN_MOBILE="9000000000" ADMIN_PASSWORD="ChangeMe123" python init_admin.py
```

**Windows (PowerShell)**

```powershell
$env:ADMIN_FULL_NAME="OCMS Administrator"; $env:ADMIN_EMAIL="admin@example.com"
$env:ADMIN_MOBILE="9000000000"; $env:ADMIN_PASSWORD="ChangeMe123"
python init_admin.py
```

Remove `ADMIN_PASSWORD` from the shell or `.env` after the admin account is
created. Use a strong password, not the example one.

### 6. Run the app

```bash
python app.py
```

Open <http://127.0.0.1:5000> in the browser.

- User login: <http://127.0.0.1:5000/login> (or register at `/register`)
- Admin login: <http://127.0.0.1:5000/admin/login>

Keep the terminal open while you use the app. Press `Ctrl+C` to stop it.

## Testing

The tests use pytest and a real MySQL server. They run against a separate test
database (`online_complaint_management_test`), created and removed automatically,
so the app database is never changed. Connection settings are read from `.env`.

```bash
python -m pytest -v
```

If MySQL is not running or the `DB_*` values are wrong, the tests are skipped
with a message. To use another test database name, set `TEST_DB_NAME` in `.env`
or in the shell.

What the tests cover:

- `tests/test_auth.py`: registration, hashed passwords, duplicate email, field validation,
  login/logout, admin login separation, profile update, password change, CSRF,
  login-required redirects.
- `tests/test_complaints.py`: complaint submission, reference number format and uniqueness
  (including collision retry), validation, tracking, list view, cross-user access blocked,
  admin status updates, history logging, `resolved_at`, reopening, search and filters,
  category add/edit/delete rules, role-based access control.

Quick checks without the database:

```bash
python -m compileall -q app.py config.py init_admin.py models routes tests && echo "syntax OK"
python -c "from app import app; print(sorted(str(r) for r in app.url_map.iter_rules()))"
```

## Common problems

| Problem | Fix |
|---------|-----|
| "Database unavailable" page | Start MySQL, check `DB_HOST`, `DB_PORT`, `DB_USER`, `DB_PASSWORD`, `DB_NAME` in `.env`, and confirm `database.sql` was run. |
| "Access denied for user" | The `DB_PASSWORD` in `.env` does not match your MySQL password (the one you use in DBeaver). |
| Admin login says "Invalid email or password" | Run `python init_admin.py` first, and use the `/admin/login` page. |
| User login says admins must use the Admin Login page | Admin accounts can log in only at `/admin/login`. |
| "The security token for this form is missing or has expired" | Reload the page and submit the form again. |
| Changes not shown | Hard-refresh the browser (`Cmd+Shift+R` on macOS, `Ctrl+Shift+R` on Windows) to reload `style.css` and `script.js`. |
| Port 5000 already in use (macOS) | macOS AirPlay Receiver uses port 5000. Turn it off in System Settings > General > AirDrop & Handoff > AirPlay Receiver, or stop the other process on port 5000. |
| `Activate.ps1` is blocked (Windows) | Run `Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass` in the same PowerShell window, then activate again. |

## License

Created for academic use as part of the BITS Pilani WILP capstone project.
