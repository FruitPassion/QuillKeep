from django.urls import path

from timeline import views

urlpatterns = [
    path("", views.calendar, name="calendar"),
    path("timeline/", views.calendar_timeline, name="calendar-timeline"),
    path("overview/", views.calendar_overview, name="calendar-overview"),
]
