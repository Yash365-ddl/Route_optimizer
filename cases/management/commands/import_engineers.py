
"""
Bulk import engineer accounts and profiles
from CSV or Excel files.

Supported columns:

Format 1:
    engineer_name, Emp Id, password

Format 2:
    username, password, engineer_username,
    engineer_name, phone

Usage:
    python manage.py import_engineers engineers.xlsx
    python manage.py import_engineers engineers.csv
"""

from pathlib import Path

import pandas as pd

from django.core.management.base import (
    BaseCommand,
    CommandError,
)

from cases.services import import_engineers_dataframe


class Command(BaseCommand):

    help = (
        "Import engineer accounts and repair "
        "existing engineer profiles."
    )

    def add_arguments(self, parser):

        parser.add_argument(
            "file_path",
            help="Path to the engineers CSV/Excel file",
        )

    def handle(self, *args, **options):

        path = Path(options["file_path"])

        # Validate file location
        if not path.is_file():

            raise CommandError(
                f"File not found: {path.resolve()}"
            )

        self.stdout.write(
            self.style.SUCCESS(
                f"Reading file: {path.resolve()}"
            )
        )

        supported_columns = {
            "username",
            "engineer_name",
            "engineer_username",
            "emp id",
            "emp_id",
            "password",
            "phone",
        }

        def select_column(column):

            return (
                str(column).strip().lower()
                in supported_columns
            )

        # Read CSV or Excel file
        try:

            if path.suffix.lower() == ".csv":

                df = pd.read_csv(
                    path,
                    usecols=select_column,
                    dtype=object,
                )

            elif path.suffix.lower() in [
                ".xlsx",
                ".xls",
            ]:

                df = pd.read_excel(
                    path,
                    usecols=select_column,
                    dtype=object,
                )

            else:

                raise CommandError(
                    "Unsupported file format. "
                    "Use CSV, XLS or XLSX."
                )

        except CommandError:

            raise

        except Exception as error:

            raise CommandError(
                f"Unable to read engineer file: {error}"
            ) from error

        self.stdout.write(
            f"Rows read: {len(df)}"
        )

        self.stdout.write(
            f"Columns detected: {df.columns.tolist()}"
        )

        # Import engineers
        try:

            created, skipped, log_lines = (
                import_engineers_dataframe(df)
            )

        except Exception as error:

            raise CommandError(
                f"Engineer import failed: {error}"
            ) from error

        # Display results
        for line in log_lines:

            if line.startswith(
                ("Created:", "Updated:", "Summary:")
            ):

                self.stdout.write(
                    self.style.SUCCESS(line)
                )

            elif line.startswith("Skipped"):

                self.stdout.write(
                    self.style.WARNING(line)
                )

            else:

                self.stdout.write(line)

        self.stdout.write(
            self.style.SUCCESS(
                "\nEngineer import completed."
            )
        )
