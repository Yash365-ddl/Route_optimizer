"""
Auto-import any files sitting in the drop folders:

    data/cases/        -> new case-list exports (.xlsx, .xls, .csv)
    data/engineers/     -> engineer master list (.xlsx, .csv)

Processed files are moved to data/processed/<cases|engineers>/ so
they're never imported twice. Files that fail to parse are moved to
data/failed/ along with a .error.txt explaining why, instead of being
retried forever.

Run manually:
    python manage.py sync_data

Run on a schedule (recommended - see README for cron / Task Scheduler
setup) so new files dropped into the folders get picked up within a
few minutes without anyone needing to open the app.
"""

import shutil
import traceback
from pathlib import Path

import pandas as pd
from django.conf import settings
from django.core.management.base import BaseCommand

from cases.services import import_case_file, import_engineers_dataframe

CASE_FILE_EXTENSIONS = {".xlsx", ".xls", ".csv"}
ENGINEER_FILE_EXTENSIONS = {".xlsx", ".xls", ".csv"}


class Command(BaseCommand):
    help = "Import any new files sitting in data/cases/ and data/engineers/."

    def handle(self, *args, **options):
        case_count = self._sync_cases()
        engineer_count = self._sync_engineers()

        if case_count == 0 and engineer_count == 0:
            self.stdout.write("No new files found in data/cases/ or data/engineers/.")

    # ----------------------------------------------------------------

    def _sync_cases(self):
        inbox = settings.CASES_INBOX_DIR
        files = [p for p in sorted(inbox.iterdir()) if p.is_file() and p.suffix.lower() in CASE_FILE_EXTENSIONS]

        for path in files:
            self.stdout.write(f"Importing case file: {path.name}")
            try:
                with open(path, "rb") as f:
                    upload, total_rows, valid_rows = import_case_file(f, path.name, uploaded_by=None)
                self.stdout.write(self.style.SUCCESS(
                    f"  -> Loaded {valid_rows} of {total_rows} rows with valid coordinates."
                ))
                self._move(path, settings.PROCESSED_CASES_DIR)
            except Exception as exc:
                self._fail(path, exc)

        return len(files)

    def _sync_engineers(self):
        inbox = settings.ENGINEERS_INBOX_DIR
        files = [p for p in sorted(inbox.iterdir()) if p.is_file() and p.suffix.lower() in ENGINEER_FILE_EXTENSIONS]

        for path in files:
            self.stdout.write(f"Importing engineer file: {path.name}")
            try:
                if path.suffix.lower() == ".csv":
                    df = pd.read_csv(path)
                else:
                    df = pd.read_excel(path)

                created, skipped, log_lines = import_engineers_dataframe(df)
                for line in log_lines:
                    self.stdout.write(f"  {line}")
                self.stdout.write(self.style.SUCCESS(
                    f"  -> Created {created}, skipped {skipped} (already existed)."
                ))
                self._move(path, settings.PROCESSED_ENGINEERS_DIR)
            except Exception as exc:
                self._fail(path, exc)

        return len(files)

    # ----------------------------------------------------------------

    def _move(self, path: Path, dest_dir: Path):
        dest = dest_dir / path.name
        if dest.exists():
            # avoid overwriting a same-named file already processed before
            dest = dest_dir / f"{path.stem}__{self._timestamp()}{path.suffix}"
        shutil.move(str(path), str(dest))

    def _fail(self, path: Path, exc: Exception):
        self.stderr.write(self.style.ERROR(f"  FAILED: {path.name}: {exc}"))
        dest = settings.FAILED_DIR / path.name
        if dest.exists():
            dest = settings.FAILED_DIR / f"{path.stem}__{self._timestamp()}{path.suffix}"
        shutil.move(str(path), str(dest))
        error_log = dest.with_suffix(dest.suffix + ".error.txt")
        error_log.write_text(traceback.format_exc())

    @staticmethod
    def _timestamp():
        import datetime
        return datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
