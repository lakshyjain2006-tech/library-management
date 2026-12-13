# Acropolis Library Management System

A Flask application for managing a library catalogue, member loans and staff-verified returns. SQLite is the local default. PostgreSQL is supported through SQLAlchemy and psycopg.

## Local setup on Windows

Use Python 3.13. From PowerShell in the project directory, create the environment if needed.

```powershell
py -3.13 -m venv venv
.\venv\Scripts\python.exe -m pip install -r requirements.txt
```

For a fresh library, set an initial admin password before the first launch. Choose a long, unique password. The bootstrap runs only when no administrator exists. Optional ADMIN_USERNAME and ADMIN_EMAIL default to admin and admin@library.com.

```powershell
$env:ADMIN_PASSWORD = (Get-Credential -UserName admin -Message 'Choose initial admin password').GetNetworkCredential().Password
.\venv\Scripts\python.exe app.py
```

Open http://127.0.0.1:5000 and select Admin. After stopping the server, clear the bootstrap value with `Remove-Item Env:ADMIN_PASSWORD`. Subsequent launches only need the Python command.

Existing installations retain their accounts. Rotate any old default password using the interactive prompt, replacing admin with the existing administrator username.

```powershell
.\venv\Scripts\python.exe -m flask --app app set-admin-password admin
```

## Library workflow

1. Members register through the login page. Staff add titles with unique ISBNs and positive copy counts.
2. Staff issue available books to registered members. A member can hold one active loan per title.
3. A member requests a return from their dashboard or My Issues. The copy stays checked out until staff confirm receipt. Rejection restores the issued status.
4. The loan period is 14 days. A fine of ₹5 accrues per complete 24 hours overdue until confirmation. Timestamps use UTC. Adjust these defaults in config.py.
5. Editing a title also changes its display in past loans. Staff can adjust total stock while preserving outstanding loans. Only titles without borrowing or request history can be deleted.

## Book requests

Members select **Request Book** in Books and track or cancel pending requests in **My Requests**. Requests do not reserve stock. Staff open **Book Requests** to decline a request or choose **Approve & Issue** to start the loan immediately. Issuing directly also approves a matching pending request. If stock runs out, outstanding requests stay pending.

## Data and deployment

For a professor-facing demo, deploy one Linux instance behind HTTPS. Install with
`pip install -r requirements.txt` and use the start command in Procfile (omit the
`web:` prefix in a hosting dashboard). Set `ENVIRONMENT=production` and a unique
`SECRET_KEY` in the hosting dashboard. The host must supply `PORT`. Keep instance/
and local database files out of the upload. No ADMIN_PASSWORD is needed for the demo.

Both login tabs offer clickable sample credentials on the public site. All visitors
share the same temporary demo library. Use one worker and one thread so it stays
consistent. Restarting resets demo changes, even when DATABASE_URL is configured.
For a quick walkthrough, request Clean Code as a demo member, log out, then approve
the request under Book Requests as the demo admin.

To show the same usernames as the local login cards, set these hosting variables
before starting the app. Each value is displayed in plain text on the login page.

| Public variable | Clickable account |
| --- | --- |
| PUBLIC_MEMBER_PASSWORD | Lakshy_001 |
| PUBLIC_ADMIN_PASSWORD | admin |

Choose passwords used only for this public project. Leave a variable unset to keep
the corresponding generic demo card. Public logins use the shared sample database.
Keep ADMIN_PASSWORD private and distinct from PUBLIC_ADMIN_PASSWORD. Never upload
instance/member.json or your local database.

- The app creates missing tables automatically. Back up database/library.db before upgrading. The optional database/library.sql is a SQLite reference with sample books. It is unnecessary for normal startup.
- Local sessions use a generated key in instance/secret. Keep it private. Changing the key signs users out.
- For HTTPS deployment set ENVIRONMENT=production, a private random SECRET_KEY shared across workers, and DATABASE_URL for persistent storage. Use a production WSGI server with app:app. Initialize the first administrator in a single process before starting multiple workers.
- The app creates tables but does not migrate existing schemas. Test upgrades against a copy of your database.

## Tests

```powershell
.\venv\Scripts\python.exe -m unittest -v test_library
```

Tests create independent in-memory SQLite databases. They exercise authentication, CSRF protection, role restrictions, checkout, return verification, fines, inventory edits and deletion rules.
