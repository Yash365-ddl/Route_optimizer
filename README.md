# MMG Route Optimizer (Django)

A Django port of the Streamlit prototype. Same logic (file parsing,
TSP route optimization, per-engineer case filtering, suggest-a-route),
rebuilt as a proper multi-user web app with a real database instead
of session-only state.

## What changed vs. the Streamlit version

| Streamlit prototype | Django version |
|---|---|
| Upload file every time you open the app | Upload once (staff), data persists in a database |
| Engineer picked from a dropdown (no security) | Real login per engineer, enforced in the database query |
| folium map rendered server-side | Leaflet map in the browser, fed by a JSON endpoint |
| Selected cases live in `st.session_state` (lost on refresh) | Selected cases live in the database (`DailyRoute`/`RouteStop`) |
| Single process, single user at a time | Normal web app — many engineers can use it at once |

The file-parsing quirks you hit while testing (HTML tables saved with
a `.xls` extension, `&nbsp;` blank cells, headers not on row 0,
multi-sheet files) are all still handled — that logic moved into
`cases/parsing.py` unchanged in substance.

## Project structure

```
mmg_route_optimizer/
├── manage.py
├── requirements.txt
├── db.sqlite3                  # created after first migrate
│
├── route_optimizer/            # project config
│   ├── settings.py             # DB, column-name mapping, urgent keywords
│   ├── urls.py                 # top-level URL routing
│   ├── wsgi.py / asgi.py
│
├── cases/                      # the actual app
│   ├── models.py               # Case, EngineerProfile, DailyRoute, RouteStop, CaseUpload
│   ├── parsing.py              # file reading (xlsx/HTML-as-xls/csv) -> clean DataFrame -> Case rows
│   ├── services.py             # shared import logic (used by web upload, CLI, and auto-sync)
│   ├── routing.py              # haversine + OR-Tools TSP solver (unchanged from prototype)
│   ├── views.py                # upload, case list, today's route, optimize, suggest route
│   ├── urls.py                 # app-level URL routing
│   ├── admin.py                # manage uploads/engineers/cases from /admin/
│   ├── management/commands/
│   │   ├── create_engineer.py  # CLI: create one engineer login + profile
│   │   ├── import_engineers.py # CLI: bulk-create engineers from a CSV/Excel file
│   │   └── sync_data.py        # CLI: auto-import anything sitting in data/cases/ and data/engineers/
│   ├── migrations/
│   └── templates/cases/        # upload.html, case_list.html, today_route.html, suggest_route.html
│
├── templates/
│   └── base.html                # shared layout, nav, styling
│
├── data/                        # <-- DROP FILES HERE for automatic import, see "Automatic data import" below
│   ├── cases/                   # drop case-list exports here
│   ├── engineers/                # drop the engineer master list here
│   ├── processed/                # files are moved here after a successful import
│   │   ├── cases/
│   │   └── engineers/
│   └── failed/                   # files that failed to parse land here, with a .error.txt explaining why
│
└── media/uploads/                # (reserved; files uploaded via the web form are parsed in-memory, not stored here by default)
```

## How the per-engineer isolation works

Each Django `User` can have one `EngineerProfile`, which stores the
`engineer` (employee code) and/or `engineer_name` value that appears
in the uploaded case file. Every case-list query filters on that
profile — an engineer can never see another engineer's cases just by
knowing their name, because the filter runs server-side against the
*logged-in user's own profile*, not a value picked from a dropdown.

This was tested directly: a second engineer account with a different
profile returns **zero** cases, confirming no cross-engineer leakage.

## Setup

```bash
cd mmg_route_optimizer
python -m venv venv
source venv/bin/activate        # Windows: venv\Scripts\activate

pip install -r requirements.txt

python manage.py migrate
python manage.py createsuperuser   # this is your dispatcher/admin login
```

### Create engineer logins

Either via `/admin/` (Engineer Profiles section) after logging in as
the superuser, or from the command line:

```bash
python manage.py create_engineer \
    --username anmol.sahota \
    --password changeme123 \
    --engineer-username 93967 \
    --engineer-name anmol.sahota
```

`--engineer-username` and `--engineer-name` must match the values in
your uploaded file's `engineer` and `engineer_name` columns exactly
(the app strips whitespace automatically, but the text itself must
match).

### Run it

```bash
python manage.py runserver
```

Open `http://127.0.0.1:8000/`.

- Log in as the **superuser** → go to **Upload Master List** → upload
  the Excel/CSV export.
- Log in as an **engineer** → they see only their own cases, can
  build Today's Route, click **Optimize My Route**, or use
  **Suggest a Route**.

## Automatic data import (drop-folder sync)

You don't have to use the web upload form every time. Drop files into
these two folders and run one command to import everything sitting
in them:

```
mmg_route_optimizer/data/
├── cases/          <- drop case-list exports here (.xlsx, .xls, .csv)
└── engineers/       <- drop the engineer master list here (.xlsx, .csv)
```

Then run:

```bash
python manage.py sync_data
```

What happens:
- Every file in `data/cases/` is parsed the same way the web upload
  does (same HTML-as-xls / header-detection / coordinate-cleaning
  logic), and the cases are loaded into the database.
- Every file in `data/engineers/` is bulk-imported the same way
  `import_engineers` works (columns: `username, password,
  engineer_username, engineer_name, phone`). Usernames that already
  exist are skipped, so you can keep adding new engineers to the
  bottom of the same file and re-run safely.
- Successfully imported files are moved to `data/processed/cases/` or
  `data/processed/engineers/`, so they're never imported twice.
- A file that fails to parse is moved to `data/failed/` along with a
  `<filename>.error.txt` explaining what went wrong, instead of being
  retried forever or silently skipped.

### Running it automatically on a schedule

So you never have to remember to run it by hand, schedule it to run
every few minutes.

**Linux/Mac (cron):**
```bash
crontab -e
# add this line (runs every 5 minutes):
*/5 * * * * cd /path/to/mmg_route_optimizer && /path/to/venv/bin/python manage.py sync_data >> data/sync.log 2>&1
```

**Windows (Task Scheduler):**
1. Open Task Scheduler → Create Basic Task
2. Trigger: Daily, repeat every 5-15 minutes
3. Action: Start a program
   - Program: `C:\path\to\venv\Scripts\python.exe`
   - Arguments: `manage.py sync_data`
   - Start in: `C:\path\to\mmg_route_optimizer`

With that running, your workflow becomes: export the case list from
your source system (or the engineer master list) straight into
`data/cases/` (or `data/engineers/`) — on the server itself, or into
a synced folder (OneDrive/Google Drive/network share) that lands in
that path — and within a few minutes it shows up in the app with no
one needing to log in and click upload.

## Column name mapping

If the export format changes (new column names), you don't need to
touch the code — update `CASE_COLUMN_MAP` in `route_optimizer/settings.py`.
Each field accepts a list of possible column names, in priority order
(this is why both `ZONECODE` and `ZZ_ZONE` work, since your two real
exports used different names for the same thing).

## Next steps (not included yet)

- **Road-distance routing**: currently uses straight-line (haversine)
  distance, same as the prototype. Swapping in OSRM (self-hosted) for
  real road distances is a contained change inside `cases/routing.py`.
- **File storage**: uploaded files are parsed in-memory and discarded;
  only the parsed rows are kept. If you want to keep the original
  files for audit purposes, wire up `CaseUpload` to save to
  `media/uploads/` (the folder already exists).
- **Deployment**: `DEBUG=True` and SQLite are fine for an internal
  pilot. Before a real rollout: set `DJANGO_SECRET_KEY` and
  `DJANGO_DEBUG=False` as environment variables, move to PostgreSQL,
  and put this behind your organization's proper access control
  given it handles utility infrastructure data.
