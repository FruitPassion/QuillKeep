from django.urls import path

from timeline import views

urlpatterns = [
    path("", views.calendar, name="calendar"),
    path("overview/", views.calendar_overview, name="calendar-overview"),
]
