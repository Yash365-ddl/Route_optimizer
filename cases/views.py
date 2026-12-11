import datetime
import json

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import User
from django.db import transaction
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from .models import Case, CaseUpload, DailyRoute, EngineerProfile, RouteStop
from .routing import route_total_km, solve_tsp
from .services import import_case_file

ID_SEARCH_FIELDS = [
    ("notification_no", "Notification No"),
    ("srv_ord_no", "Service Order No"),
    ("installation_no", "Installation No"),
    ("ca_no", "CA No"),
    ("gisid", "GIS ID"),
    ("pole", "Pole No"),
]


# ------------------------------------------------------------------
# Upload (dispatcher/admin side - equivalent to the Streamlit file_uploader)
# ------------------------------------------------------------------

@login_required
def upload_cases(request):
    """
    Upload the master case list. Any staff user can do this; it's the
    equivalent of the Streamlit app's file_uploader step, but it now
    persists into the database instead of living only in session memory.
    """
    if not request.user.is_staff:
        messages.error(request, "Only staff/dispatchers can upload the master case list.")
        return redirect("case_list")

    if request.method == "POST" and request.FILES.get("case_file"):
        f = request.FILES["case_file"]
        try:
            upload, total_rows, valid_rows = import_case_file(f, f.name, uploaded_by=request.user)
        except Exception as exc:
            messages.error(request, f"Could not read this file: {exc}")
            return redirect("upload_cases")

        messages.success(
            request,
            f"Loaded {valid_rows} of {total_rows} rows with valid coordinates "
            f"(rows missing lat/long were skipped)."
        )
        return redirect("upload_cases")

    recent_uploads = CaseUpload.objects.order_by("-uploaded_at")[:10]
    return render(request, "cases/upload.html", {"recent_uploads": recent_uploads})


# ------------------------------------------------------------------
# Helper: resolve which Case rows belong to the logged-in engineer
# ------------------------------------------------------------------

def _cases_for_user(user):
    """
    Mirrors the Streamlit prototype's engineer-profile filter, but
    based on a real EngineerProfile -> User link instead of a session
    dropdown, so one engineer can never see another's cases just by
    picking a different name.
    """
    try:
        profile = user.engineerprofile
    except EngineerProfile.DoesNotExist:
        return Case.objects.none()

    q = Q()
    if profile.engineer_username:
        q |= Q(engineer_username=profile.engineer_username)
    if profile.engineer_name:
        q |= Q(engineer_name=profile.engineer_name)

    if not q:
        return Case.objects.none()

    return Case.objects.filter(q).order_by("-upload__uploaded_at")


# ------------------------------------------------------------------
# Tab 1 equivalent: All Cases (list + map)
# ------------------------------------------------------------------

@login_required
def case_list(request):
    cases = _cases_for_user(request.user)

    if not hasattr(request.user, "engineerprofile"):
        messages.warning(
            request,
            "Your account has no engineer profile linked yet, so no cases can be "
            "shown. Ask an admin to link your profile to your engineer ID."
        )

    return render(request, "cases/case_list.html", {
        "cases": cases,
        "case_count": cases.count(),
    })


@login_required
def cases_geojson(request):
    """
    Returns the logged-in engineer's cases as GeoJSON for the map.
    Equivalent to what plot_cases_map() did with folium, but now the
    map is drawn client-side in the browser (Leaflet) from this feed.
    """
    cases = _cases_for_user(request.user)
    features = []
    for c in cases:
        features.append({
            "type": "Feature",
            "geometry": {"type": "Point", "coordinates": [c.long, c.lat]},
            "properties": {
                "id": c.id,
                "notification_no": c.notification_no,
                "priority": c.notif_priority_desc,
                "type": c.notif_type_desc,
                "is_urgent": c.is_urgent,
            },
        })
    return _json_response({"type": "FeatureCollection", "features": features})


def _json_response(data):
    from django.http import JsonResponse
    return JsonResponse(data)


# ------------------------------------------------------------------
# Tab 2 equivalent: Build Today's Route (manual add + Optimize My Route)
# ------------------------------------------------------------------

@login_required
def today_route(request):
    today = datetime.date.today()
    route, _ = DailyRoute.objects.get_or_create(engineer=request.user, date=today)
    stops = route.stops.select_related("case").order_by("order")

    saved_km = None
    if route.original_distance_km is not None and route.optimized_distance_km is not None:
        saved_km = route.original_distance_km - route.optimized_distance_km

    return render(request, "cases/today_route.html", {
        "route": route,
        "stops": stops,
        "id_search_fields": ID_SEARCH_FIELDS,
        "saved_km": saved_km,
    })


@login_required
@require_POST
def add_case_to_route(request):
    today = datetime.date.today()
    route, _ = DailyRoute.objects.get_or_create(engineer=request.user, date=today)

    search_field = request.POST.get("search_field", "notification_no")
    search_value = request.POST.get("search_value", "").strip()

    valid_fields = {f for f, _ in ID_SEARCH_FIELDS}
    if search_field not in valid_fields or not search_value:
        messages.error(request, "Enter a value to search by.")
        return redirect("today_route")

    case = _cases_for_user(request.user).filter(**{search_field: search_value}).first()
    if not case:
        messages.error(request, "No case found with that ID among your assigned cases.")
        return redirect("today_route")

    next_order = route.stops.count() + 1
    _, created = RouteStop.objects.get_or_create(
        route=route, case=case, defaults={"order": next_order}
    )
    if created:
        messages.success(request, f"Added case {case.notification_no or case.pk} to today's route.")
    else:
        messages.info(request, "That case is already in today's route.")

    return redirect("today_route")


@login_required
@require_POST
def remove_case_from_route(request, stop_id):
    today = datetime.date.today()
    route = get_object_or_404(DailyRoute, engineer=request.user, date=today)
    stop = get_object_or_404(RouteStop, id=stop_id, route=route)
    stop.delete()
    messages.success(request, "Removed from today's route.")
    return redirect("today_route")


@login_required
@require_POST
def clear_route(request):
    today = datetime.date.today()
    route = DailyRoute.objects.filter(engineer=request.user, date=today).first()
    if route:
        route.stops.all().delete()
        route.original_distance_km = None
        route.optimized_distance_km = None
        route.save()
    messages.success(request, "Today's route cleared.")
    return redirect("today_route")


@login_required
@require_POST
def optimize_route(request):
    """
    Equivalent to the Streamlit "Optimize My Route" button: runs the
    TSP solver over the engineer's selected cases for today and saves
    the resulting visit order + before/after distance.
    """
    today = datetime.date.today()
    route = get_object_or_404(DailyRoute, engineer=request.user, date=today)
    stops = list(route.stops.select_related("case").order_by("order"))

    if len(stops) < 2:
        messages.warning(request, "Add at least 2 cases before optimizing.")
        return redirect("today_route")

    original_coords = [(s.case.lat, s.case.long) for s in stops]
    order = solve_tsp(original_coords)

    ordered_stops = [stops[i] for i in order]
    ordered_coords = [original_coords[i] for i in order]

    original_km = route_total_km(original_coords)
    optimized_km = route_total_km(ordered_coords)

    with transaction.atomic():
        for position, stop in enumerate(ordered_stops, start=1):
            stop.order = position
            stop.save(update_fields=["order"])
        route.original_distance_km = original_km
        route.optimized_distance_km = optimized_km
        route.save(update_fields=["original_distance_km", "optimized_distance_km"])

    saved = original_km - optimized_km
    messages.success(
        request,
        f"Route optimized: {original_km:.2f} km -> {optimized_km:.2f} km "
        f"(saved {saved:.2f} km)."
    )
    return redirect("today_route")


@login_required
def today_route_geojson(request):
    """GeoJSON feed of today's optimized route, for the map + polyline."""
    today = datetime.date.today()
    route = DailyRoute.objects.filter(engineer=request.user, date=today).first()
    if not route:
        return _json_response({"type": "FeatureCollection", "features": []})

    stops = route.stops.select_related("case").order_by("order")
    features = []
    coords_in_order = []
    for stop in stops:
        c = stop.case
        coords_in_order.append([c.long, c.lat])
        features.append({
            "type": "Feature",
            "geometry": {"type": "Point", "coordinates": [c.long, c.lat]},
            "properties": {
                "order": stop.order,
                "notification_no": c.notification_no,
                "priority": c.notif_priority_desc,
            },
        })

    line_feature = None
    if len(coords_in_order) > 1:
        line_feature = {
            "type": "Feature",
            "geometry": {"type": "LineString", "coordinates": coords_in_order},
            "properties": {},
        }

    return _json_response({
        "type": "FeatureCollection",
        "features": features,
        "route_line": line_feature,
        "original_distance_km": route.original_distance_km,
        "optimized_distance_km": route.optimized_distance_km,
    })


# ------------------------------------------------------------------
# Tab 3 equivalent: Suggest a Route
# ------------------------------------------------------------------

@login_required
def suggest_route(request):
    max_cases = int(request.GET.get("max_cases", 15))
    priority_first = request.GET.get("priority_first", "1") == "1"

    cases = list(_cases_for_user(request.user).exclude(lat__isnull=True).exclude(long__isnull=True))
    suggested = []

    if cases:
        if priority_first:
            cases.sort(key=lambda c: not c.is_urgent)

        seed = cases[0]
        from .routing import haversine_km

        def dist_from_seed(c):
            return haversine_km(seed.lat, seed.long, c.lat, c.long)

        if priority_first:
            cases.sort(key=lambda c: (not c.is_urgent, dist_from_seed(c)))
        else:
            cases.sort(key=dist_from_seed)

        suggested = cases[:max_cases]

    return render(request, "cases/suggest_route.html", {
        "suggested": suggested,
        "max_cases": max_cases,
        "priority_first": priority_first,
    })


@login_required
@require_POST
def use_suggested_route(request):
    """Takes the IDs from the suggestion page and adds them all to today's route."""
    today = datetime.date.today()
    route, _ = DailyRoute.objects.get_or_create(engineer=request.user, date=today)

    case_ids = request.POST.getlist("case_ids")
    user_cases = _cases_for_user(request.user).filter(id__in=case_ids)

    with transaction.atomic():
        route.stops.all().delete()
        for position, case in enumerate(user_cases, start=1):
            RouteStop.objects.create(route=route, case=case, order=position)
        route.original_distance_km = None
        route.optimized_distance_km = None
        route.save()

    messages.success(request, f"Added {user_cases.count()} suggested cases to today's route.")
    return redirect("today_route")
