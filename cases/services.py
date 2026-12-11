"""
Shared import logic used by:
- the web upload view (cases/views.py -> upload_cases)
- the CLI command (manage.py import_engineers)
- the folder auto-sync command (manage.py sync_data)

Keeping this in one place means a fix here fixes all three entry
points at once, instead of three copies drifting apart.
"""

import pandas as pd
from django.contrib.auth.models import User
from django.db import transaction

from .models import Case, CaseUpload, EngineerProfile
from .parsing import dataframe_to_case_rows, read_uploaded_file


def import_case_file(file_obj, filename, uploaded_by=None):
    """
    Reads an uploaded/dropped case file and saves it as a CaseUpload +
    Case rows. file_obj must be a file-like object opened for reading
    bytes (a Django UploadedFile, or a plain `open(path, "rb")`).

    Returns (CaseUpload, total_rows, valid_coordinate_rows).
    """
    df = read_uploaded_file(file_obj, filename)
    rows = dataframe_to_case_rows(df)
    valid_coord_rows = [r for r in rows if r["lat"] is not None and r["long"] is not None]

    with transaction.atomic():
        upload = CaseUpload.objects.create(
            uploaded_by=uploaded_by,
            original_filename=filename,
            row_count=len(rows),
            valid_coordinate_count=len(valid_coord_rows),
        )
        Case.objects.bulk_create([
            Case(upload=upload, **r) for r in valid_coord_rows
        ])

    return upload, len(rows), len(valid_coord_rows)


def import_engineers_dataframe(df):
    """
    Creates engineer logins + profiles from a DataFrame with columns
    (case-insensitive): username, password, engineer_username,
    engineer_name, phone. Skips usernames that already exist.

    Returns (created_count, skipped_count, log_lines).
    """
    df = df.copy()
    df.columns = [str(c).strip().lower() for c in df.columns]

    if "username" not in df.columns or "password" not in df.columns:
        raise ValueError("File must have 'username' and 'password' columns.")

    created, skipped = 0, 0
    log_lines = []

    def clean(val):
        val = str(val).strip()
        return "" if val.lower() == "nan" else val

    for _, row in df.iterrows():
        username = clean(row.get("username", ""))
        password = clean(row.get("password", ""))

        if not username or not password:
            log_lines.append(f"Skipped row with missing username/password: {row.to_dict()}")
            continue

        if User.objects.filter(username=username).exists():
            log_lines.append(f"Skipped (already exists): {username}")
            skipped += 1
            continue

        engineer_username = clean(row.get("engineer_username", ""))
        engineer_name = clean(row.get("engineer_name", ""))
        phone = clean(row.get("phone", ""))

        with transaction.atomic():
            user = User.objects.create_user(username=username, password=password)
            EngineerProfile.objects.create(
                user=user,
                engineer_username=engineer_username,
                engineer_name=engineer_name,
                phone=phone,
            )
        created += 1
        log_lines.append(f"Created: {username} (engineer_name={engineer_name!r})")

    return created, skipped, log_lines
