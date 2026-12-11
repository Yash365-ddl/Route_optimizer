"""
Django settings for the MMG Route Optimizer project.
"""

from pathlib import Path
import os

BASE_DIR = Path(__file__).resolve().parent.parent

# ------------------------------------------------------------------
# SECURITY
# ------------------------------------------------------------------
# For local/internal use only. Before any real deployment:
# - move SECRET_KEY to an environment variable
# - set DEBUG = False
# - set ALLOWED_HOSTS to your actual internal server hostname/IP
SECRET_KEY = os.environ.get("DJANGO_SECRET_KEY", "dev-only-change-me-before-deploying")
DEBUG = os.environ.get("DJANGO_DEBUG", "True") == "True"
ALLOWED_HOSTS = os.environ.get("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1").split(",")

# ------------------------------------------------------------------
# APPLICATIONS
# ------------------------------------------------------------------
INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "cases",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "route_optimizer.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.debug",
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

WSGI_APPLICATION = "route_optimizer.wsgi.application"

# ------------------------------------------------------------------
# DATABASE
# ------------------------------------------------------------------
# SQLite is fine to start. Swap to PostgreSQL for real deployment
# (utility/consumer data should sit behind proper access control).
DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": BASE_DIR / "db.sqlite3",
    }
}

# ------------------------------------------------------------------
# PASSWORD VALIDATION
# ------------------------------------------------------------------
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

# ------------------------------------------------------------------
# INTERNATIONALIZATION
# ------------------------------------------------------------------
LANGUAGE_CODE = "en-us"
TIME_ZONE = "Asia/Kolkata"
USE_I18N = True
USE_TZ = True

# ------------------------------------------------------------------
# STATIC & MEDIA FILES
# ------------------------------------------------------------------
STATIC_URL = "static/"
STATICFILES_DIRS = [BASE_DIR / "static"] if (BASE_DIR / "static").exists() else []
STATIC_ROOT = BASE_DIR / "staticfiles"

MEDIA_URL = "media/"
MEDIA_ROOT = BASE_DIR / "media"

# Uploaded case files (xlsx/xls/csv) land here before being parsed into the DB
UPLOADS_DIR = MEDIA_ROOT / "uploads"
UPLOADS_DIR.mkdir(parents=True, exist_ok=True)

# ------------------------------------------------------------------
# AUTO-SYNC "DROP FOLDER" DATA FOLDERS
# ------------------------------------------------------------------
# Drop files into these folders and run `python manage.py sync_data`
# (or schedule it, see README) to import them automatically - no need
# to use the web upload form every time.
#
#   data/
#   ├── cases/        <- drop daily/weekly case-list exports here (.xlsx/.xls/.csv)
#   ├── engineers/     <- drop engineer master list here (.xlsx/.csv)
#   └── processed/     <- files are moved here after a successful import
#       ├── cases/
#       └── engineers/
DATA_DIR = BASE_DIR / "data"
CASES_INBOX_DIR = DATA_DIR / "cases"
ENGINEERS_INBOX_DIR = DATA_DIR / "engineers"
PROCESSED_CASES_DIR = DATA_DIR / "processed" / "cases"
PROCESSED_ENGINEERS_DIR = DATA_DIR / "processed" / "engineers"
FAILED_DIR = DATA_DIR / "failed"

for _dir in [CASES_INBOX_DIR, ENGINEERS_INBOX_DIR, PROCESSED_CASES_DIR, PROCESSED_ENGINEERS_DIR, FAILED_DIR]:
    _dir.mkdir(parents=True, exist_ok=True)

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# ------------------------------------------------------------------
# AUTH / LOGIN
# ------------------------------------------------------------------
LOGIN_URL = "login"
LOGIN_REDIRECT_URL = "case_list"
LOGOUT_REDIRECT_URL = "login"

# ------------------------------------------------------------------
# APP-SPECIFIC SETTINGS
# ------------------------------------------------------------------
# Column names this app looks for in uploaded case files. Matches the
# TPDDL MMG export format; edit here if the export format changes
# rather than hunting through the parsing code.
CASE_COLUMN_MAP = {
    "ca_no": ["CA_NO"],
    "notification_no": ["NOTIFICATION_NO"],
    "srv_ord_no": ["SRV_ORD_NO"],
    "installation_no": ["INSTALLATION_NO"],
    "notif_type_desc": ["NOTIF_TYPE_DESC"],
    "notif_priority_desc": ["NOTIF_PRIORITY_DESC"],
    "zone_code": ["ZONECODE", "ZZ_ZONE"],
    "pole": ["POLE"],
    "gisid": ["GISID"],
    "engineer_username": ["engineer"],
    "engineer_name": ["engineer_name"],
    "vendor_name": ["vendorname"],
    "allocation_date": ["Allocation_date", "APP_ACTIVITY_DATE"],
    "allocation_time": ["Allocation_time"],
    "lat": ["APP_LAT"],
    "long": ["APP_LONG"],
}

URGENT_PRIORITY_KEYWORDS = ["urgent", "safety", "priority", "emergency"]
