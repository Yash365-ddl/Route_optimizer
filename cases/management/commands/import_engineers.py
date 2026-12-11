"""
Bulk-create engineer logins + profiles from a CSV/Excel file.

Expected columns (header row required), case-insensitive:
    username, password, engineer_username, engineer_name, phone

Usage:
    python manage.py import_engineers engineers.xlsx
    python manage.py import_engineers engineers.csv
"""

import pandas as pd
from django.core.management.base import BaseCommand

from cases.services import import_engineers_dataframe


class Command(BaseCommand):
    help = "Bulk-create engineer logins + profiles from a CSV/Excel file."

    def add_arguments(self, parser):
        parser.add_argument("file_path", help="Path to the engineers CSV/Excel file")

    def handle(self, *args, **options):
        path = options["file_path"]

        if path.lower().endswith(".csv"):
            df = pd.read_csv(path)
        else:
            df = pd.read_excel(path)

        created, skipped, log_lines = import_engineers_dataframe(df)

        for line in log_lines:
            if line.startswith("Created"):
                self.stdout.write(self.style.SUCCESS(line))
            else:
                self.stdout.write(self.style.WARNING(line))

        self.stdout.write(self.style.SUCCESS(f"\nDone. Created {created}, skipped {skipped} (already existed)."))
