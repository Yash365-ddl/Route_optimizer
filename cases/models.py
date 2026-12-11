from django.conf import settings
from django.db import models


class CaseUpload(models.Model):
    """One record per file uploaded (admin/dispatcher uploads the master list)."""
    uploaded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True
    )
    original_filename = models.CharField(max_length=255)
    uploaded_at = models.DateTimeField(auto_now_add=True)
    row_count = models.IntegerField(default=0)
    valid_coordinate_count = models.IntegerField(default=0)
    notes = models.TextField(blank=True)  # e.g. parsing warnings, skipped rows

    def __str__(self):
        return f"{self.original_filename} ({self.uploaded_at:%Y-%m-%d %H:%M})"


class EngineerProfile(models.Model):
    """
    Links a Django auth User to the 'engineer' identity used in the
    uploaded case data (the 'engineer' / 'engineer_name' columns).
    This is what makes an engineer only ever see their own cases.
    """
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    engineer_username = models.CharField(
        max_length=100, blank=True,
        help_text="Value matching the 'engineer' column in uploads (e.g. employee code)."
    )
    engineer_name = models.CharField(
        max_length=150, blank=True,
        help_text="Value matching the 'engineer_name' column in uploads."
    )
    phone = models.CharField(max_length=20, blank=True)

    def __str__(self):
        return self.engineer_name or self.user.username


class Case(models.Model):
    """One field case/notification, parsed out of an uploaded Excel/CSV file."""

    upload = models.ForeignKey(CaseUpload, on_delete=models.CASCADE, related_name="cases")

    # Identifiers (any of these can be used to search/add a case to a route)
    ca_no = models.CharField(max_length=50, blank=True, db_index=True)
    notification_no = models.CharField(max_length=50, blank=True, db_index=True)
    srv_ord_no = models.CharField(max_length=50, blank=True, db_index=True)
    installation_no = models.CharField(max_length=50, blank=True, db_index=True)
    gisid = models.CharField(max_length=50, blank=True, db_index=True)
    pole = models.CharField(max_length=50, blank=True, db_index=True)

    # Case details
    notif_type_desc = models.CharField(max_length=100, blank=True)
    notif_priority_desc = models.CharField(max_length=100, blank=True)
    zone_code = models.CharField(max_length=50, blank=True)
    vendor_name = models.CharField(max_length=150, blank=True)
    allocation_date = models.CharField(max_length=50, blank=True)
    allocation_time = models.CharField(max_length=50, blank=True)

    # Assignment - stored as raw strings from the file. Matched to an
    # EngineerProfile at query time via engineer_username/engineer_name,
    # so re-uploading a file never silently reassigns anyone.
    engineer_username = models.CharField(max_length=100, blank=True, db_index=True)
    engineer_name = models.CharField(max_length=150, blank=True, db_index=True)

    # Location
    lat = models.FloatField(null=True, blank=True)
    long = models.FloatField(null=True, blank=True)

    # Lifecycle
    is_urgent = models.BooleanField(default=False)  # derived from priority keywords at import time

    def __str__(self):
        return self.notification_no or f"Case {self.pk}"

    @property
    def has_coordinates(self):
        return self.lat is not None and self.long is not None

    class Meta:
        indexes = [
            models.Index(fields=["engineer_username"]),
            models.Index(fields=["engineer_name"]),
        ]


class DailyRoute(models.Model):
    """
    An engineer's selected set of cases for a given day, plus the
    optimized visit order once 'Optimize My Route' has been run.
    """
    engineer = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="routes")
    date = models.DateField()
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    # Distances recorded the last time "Optimize My Route" ran, for the
    # before/after comparison (same thing the Streamlit version printed).
    original_distance_km = models.FloatField(null=True, blank=True)
    optimized_distance_km = models.FloatField(null=True, blank=True)

    class Meta:
        unique_together = ("engineer", "date")

    def __str__(self):
        return f"{self.engineer} - {self.date}"


class RouteStop(models.Model):
    """One case within a DailyRoute, with its position in the optimized order."""
    route = models.ForeignKey(DailyRoute, on_delete=models.CASCADE, related_name="stops")
    case = models.ForeignKey(Case, on_delete=models.CASCADE)
    order = models.IntegerField(default=0)  # 0 = not yet optimized / manual add order
    added_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["order"]
        unique_together = ("route", "case")
