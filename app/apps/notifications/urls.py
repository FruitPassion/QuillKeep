from django.urls import path

from notifications import views

urlpatterns = [
    path("", views.my_notifications, name="my-notifications"),
    path("<int:notif_id>/read/", views.notif_mark_read, name="notif-read"),
    path(
        "mark-all-read/",
        views.notif_mark_all_read,
        name="notif-mark-all-read",
    ),
]
