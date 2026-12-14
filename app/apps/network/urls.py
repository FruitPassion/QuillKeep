from django.urls import path

from network import views

urlpatterns = [
    path("", views.graph_page, name="graph"),
    path("data.json", views.graph_data, name="graph-data"),
]
