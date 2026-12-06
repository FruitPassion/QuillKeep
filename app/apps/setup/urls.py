from django.urls import path

from . import views

app_name = "setup"

urlpatterns = [
    path("", views.welcome, name="welcome"),
    path("configure/", views.configure, name="configure"),
    path("discord/", views.discord, name="discord"),
]
