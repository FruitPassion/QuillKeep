"""The pages of the maps. In ``localized()``, unlike the JSON of ``maps.urls``."""

from django.urls import path

from maps import views

urlpatterns = [
    path("", views.map_list, name="map-list"),
    path("<slug:slug>/", views.map_detail, name="map-detail"),
]
