"""
Diagnostic command: shows exactly what engineer_name/engineer_username
values exist in imported Case rows, next to what every EngineerProfile
is currently configured to match against. Use this to spot a mismatch
that's causing an engineer to see zero cases.

Usage:
    python manage.py check_engineers
"""

from django.core.management.base import BaseCommand
from cases.models import Case, EngineerProfile


class Command(BaseCommand):
    help = "Show engineer_name/engineer_username values in Case data vs configured EngineerProfiles."

    def handle(self, *args, **options):
        self.stdout.write(self.style.SUCCESS("=== Distinct engineer_name values actually in Case rows ==="))
        names = Case.objects.values_list("engineer_name", flat=True).distinct()
        if not names:
            self.stdout.write("  (no cases in the database at all)")
        for name in names:
            self.stdout.write(f"  {name!r}")

        self.stdout.write("")
        self.stdout.write(self.style.SUCCESS("=== Distinct engineer_username values actually in Case rows ==="))
        usernames = Case.objects.values_list("engineer_username", flat=True).distinct()
        for u in usernames:
            self.stdout.write(f"  {u!r}")

        self.stdout.write("")
        self.stdout.write(self.style.SUCCESS("=== Configured EngineerProfiles (login -> what they're matched against) ==="))
        profiles = EngineerProfile.objects.select_related("user")
        if not profiles:
            self.stdout.write("  (no engineer profiles exist yet)")
        for p in profiles:
            case_count = Case.objects.filter(
                engineer_username=p.engineer_username
            ).count() if p.engineer_username else 0
            case_count_by_name = Case.objects.filter(
                engineer_name=p.engineer_name
            ).count() if p.engineer_name else 0
            self.stdout.write(
                f"  login={p.user.username!r:20} "
                f"engineer_username={p.engineer_username!r:15} (matches {case_count} cases)  "
                f"engineer_name={p.engineer_name!r:20} (matches {case_count_by_name} cases)"
            )