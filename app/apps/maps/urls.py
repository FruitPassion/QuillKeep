from django.urls import path

from maps import views

urlpatterns = [
    path("<slug:slug>/config.json", views.map_config, name="map-config"),
    path(
        "<slug:slug>/markers.geojson",
        views.map_markers_geojson,
        name="map-markers",
    ),
]
