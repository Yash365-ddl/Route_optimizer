from django.contrib import admin
from .models import Case, CaseUpload, DailyRoute, EngineerProfile, RouteStop


@admin.register(CaseUpload)
class CaseUploadAdmin(admin.ModelAdmin):
    list_display = ("original_filename", "uploaded_by", "uploaded_at", "row_count", "valid_coordinate_count")
    readonly_fields = ("uploaded_at",)


@admin.register(EngineerProfile)
class EngineerProfileAdmin(admin.ModelAdmin):
    list_display = ("user", "engineer_username", "engineer_name", "phone")
    search_fields = ("engineer_username", "engineer_name", "user__username")


@admin.register(Case)
class CaseAdmin(admin.ModelAdmin):
    list_display = (
        "notification_no", "engineer_name", "notif_type_desc",
        "notif_priority_desc", "zone_code", "lat", "long",
    )
    list_filter = ("engineer_name", "notif_type_desc", "notif_priority_desc", "zone_code")
    search_fields = ("notification_no", "srv_ord_no", "ca_no", "pole", "gisid")


class RouteStopInline(admin.TabularInline):
    model = RouteStop
    extra = 0


@admin.register(DailyRoute)
class DailyRouteAdmin(admin.ModelAdmin):
    list_display = ("engineer", "date", "original_distance_km", "optimized_distance_km")
    list_filter = ("date",)
    inlines = [RouteStopInline]
