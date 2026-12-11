"""
Quick way to create a Django login + EngineerProfile for one engineer,
linked to the 'engineer'/'engineer_name' values used in uploaded files.

Usage:
    python manage.py create_engineer \
        --username anmol.sahota \
        --password changeme123 \
        --engineer-username 93967 \
        --engineer-name anmol.sahota
"""

from django.contrib.auth.models import User
from django.core.management.base import BaseCommand, CommandError

from cases.models import EngineerProfile


class Command(BaseCommand):
    help = "Create a login + engineer profile for one engineer."

    def add_arguments(self, parser):
        parser.add_argument("--username", required=True, help="Login username for this engineer")
        parser.add_argument("--password", required=True)
        parser.add_argument("--engineer-username", default="", help="Value matching the 'engineer' column")
        parser.add_argument("--engineer-name", default="", help="Value matching the 'engineer_name' column")
        parser.add_argument("--phone", default="")

    def handle(self, *args, **options):
        username = options["username"]
        if User.objects.filter(username=username).exists():
            raise CommandError(f"User '{username}' already exists.")

        user = User.objects.create_user(username=username, password=options["password"])
        EngineerProfile.objects.create(
            user=user,
            engineer_username=options["engineer_username"],
            engineer_name=options["engineer_name"],
            phone=options["phone"],
        )
        self.stdout.write(self.style.SUCCESS(f"Created engineer login '{username}'."))
