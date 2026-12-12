
"""
Shared import logic used by:
- Web upload view
- CLI engineer import command
- Folder auto-sync command

Supports engineer account creation and profile repair.
"""

import pandas as pd

from django.contrib.auth.models import User
from django.db import transaction

from .models import Case, CaseUpload, EngineerProfile
from .parsing import dataframe_to_case_rows, read_uploaded_file


# ==========================================================
# CASE FILE IMPORT
# ==========================================================

def import_case_file(file_obj, filename, uploaded_by=None):
    """
    Reads an uploaded case file and saves CaseUpload
    and Case records.

    Returns:
        upload, total_rows, valid_coordinate_rows
    """

    df = read_uploaded_file(file_obj, filename)

    rows = dataframe_to_case_rows(df)

    valid_coord_rows = [
        row for row in rows
        if row["lat"] is not None
        and row["long"] is not None
    ]

    with transaction.atomic():

        upload = CaseUpload.objects.create(
            uploaded_by=uploaded_by,
            original_filename=filename,
            row_count=len(rows),
            valid_coordinate_count=len(valid_coord_rows),
        )

        Case.objects.bulk_create([
            Case(upload=upload, **row)
            for row in valid_coord_rows
        ])

    return upload, len(rows), len(valid_coord_rows)


# ==========================================================
# ENGINEER IMPORT
# ==========================================================

def import_engineers_dataframe(df):
    """
    Creates engineer accounts and repairs existing profiles.

    Supported formats:

    Format 1:
        engineer_name, Emp Id, password

    Format 2:
        username, password, engineer_username,
        engineer_name, phone

    Existing user passwords are preserved.

    Returns:
        created_count, skipped_count, log_lines
    """

    df = df.copy()

    # Normalize column names
    df.columns = [
        str(column).strip().lower()
        for column in df.columns
    ]

    # Identify available username columns
    identity_columns = [
        column
        for column in ["username", "engineer_name"]
        if column in df.columns
    ]

    if not identity_columns:
        raise ValueError(
            "Excel file must contain "
            "'username' or 'engineer_name'."
        )

    # Keep only relevant columns
    supported_columns = [
        "username",
        "engineer_name",
        "engineer_username",
        "emp id",
        "emp_id",
        "password",
        "phone",
    ]

    df = df[
        [
            column for column in supported_columns
            if column in df.columns
        ]
    ].copy()

    original_count = len(df)

    # Remove rows without an engineer identity
    df = df.dropna(
        subset=identity_columns,
        how="all"
    )

    # Convert whitespace-only cells to missing values
    df = df.replace(
        r"^\s*$",
        pd.NA,
        regex=True
    )

    df = df.dropna(
        subset=identity_columns,
        how="all"
    ).reset_index(drop=True)

    removed_rows = original_count - len(df)

    created = 0
    updated = 0
    skipped = 0

    log_lines = [
        f"Removed {removed_rows} empty/invalid rows.",
        f"Processing {len(df)} engineer rows.",
    ]

    # Clean Excel values
    def clean(value):

        if pd.isna(value):
            return ""

        if isinstance(value, float) and value.is_integer():
            value = int(value)

        return str(value).strip()

    # Process each engineer
    for _, row in df.iterrows():

        engineer_name = clean(
            row.get("engineer_name", "")
        )

        username = (
            clean(row.get("username", ""))
            or engineer_name
        )

        engineer_username = (
            clean(row.get("engineer_username", ""))
            or clean(row.get("emp id", ""))
            or clean(row.get("emp_id", ""))
        )

        password = clean(
            row.get("password", "")
        )

        phone = clean(
            row.get("phone", "")
        )

        # Skip invalid identities
        if not username:
            skipped += 1
            continue

        # Find existing user, ignoring capitalization
        matches = User.objects.filter(
            username__iexact=username
        )

        # Avoid ambiguous accounts
        if matches.count() > 1:

            skipped += 1

            log_lines.append(
                f"Skipped ambiguous username: {username}"
            )

            continue

        user = matches.first()

        # Protect admin and staff accounts
        if user is not None and (
            user.is_superuser or user.is_staff
        ):

            skipped += 1

            log_lines.append(
                f"Skipped administrator/staff: {username}"
            )

            continue

        # New accounts require passwords
        if user is None and not password:

            skipped += 1

            log_lines.append(
                f"Skipped {username}: missing password"
            )

            continue

        with transaction.atomic():

            is_new_user = user is None

            # Create new account if required
            if is_new_user:

                user = User.objects.create_user(
                    username=username,
                    password=password,
                )

            # Find or create engineer profile
            profile, profile_created = (
                EngineerProfile.objects.get_or_create(
                    user=user
                )
            )

            changed_fields = []

            # Update employee ID
            if engineer_username:

                if (
                    profile.engineer_username
                    != engineer_username
                ):

                    profile.engineer_username = (
                        engineer_username
                    )

                    changed_fields.append(
                        "engineer_username"
                    )

            # Update engineer name
            if engineer_name:

                if profile.engineer_name != engineer_name:

                    profile.engineer_name = engineer_name

                    changed_fields.append(
                        "engineer_name"
                    )

            elif not profile.engineer_name:

                profile.engineer_name = user.username

                changed_fields.append(
                    "engineer_name"
                )

            # Update phone number
            if phone and profile.phone != phone:

                profile.phone = phone

                changed_fields.append("phone")

            # Save modified fields
            if changed_fields:

                profile.save(
                    update_fields=changed_fields
                )

            # Generate import statistics
            if is_new_user:

                created += 1

                log_lines.append(
                    f"Created: {username} | "
                    f"ID: {engineer_username}"
                )

            elif changed_fields or profile_created:

                updated += 1

                log_lines.append(
                    f"Updated: {username} | "
                    f"ID: {engineer_username}"
                )

            else:

                skipped += 1

                log_lines.append(
                    f"Unchanged: {username}"
                )

    # Final summary
    log_lines.append(
        f"Summary: Created {created}, "
        f"Updated {updated}, "
        f"Skipped {skipped}"
    )

    return created, skipped, log_lines
