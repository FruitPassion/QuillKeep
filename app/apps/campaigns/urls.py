from django.urls import path

from campaigns import views

urlpatterns = [
    path("", views.campaign_list, name="campaign-list"),
    path("<slug:slug>/", views.campaign_detail, name="campaign-detail"),
    path(
        "<slug:slug>/session/<int:session_id>/",
        views.session_detail,
        name="session-detail",
    ),
]
