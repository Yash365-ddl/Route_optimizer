from django.urls import path
from . import views

urlpatterns = [
    path("", views.case_list, name="case_list"),
    path("cases.geojson", views.cases_geojson, name="cases_geojson"),

    path("upload/", views.upload_cases, name="upload_cases"),

    path("route/today/", views.today_route, name="today_route"),
    path("route/today/add/", views.add_case_to_route, name="add_case_to_route"),
    path("route/today/remove/<int:stop_id>/", views.remove_case_from_route, name="remove_case_from_route"),
    path("route/today/clear/", views.clear_route, name="clear_route"),
    path("route/today/optimize/", views.optimize_route, name="optimize_route"),
    path("route/today.geojson", views.today_route_geojson, name="today_route_geojson"),

    path("route/suggest/", views.suggest_route, name="suggest_route"),
    path("route/suggest/use/", views.use_suggested_route, name="use_suggested_route"),
]
