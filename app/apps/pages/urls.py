from django.urls import path, re_path

from pages import views

urlpatterns = [
    path("tags/", views.tags_index, name="tags-index"),
    path("tags/<slug:slug>/", views.tag_detail, name="tag-detail"),
    path("search/", views.search, name="search"),
    path("favourites/", views.my_flags, name="my-flags"),
    path(
        "favourites/toggle/<int:pk>/<str:kind>/",
        views.toggle_flag,
        name="toggle-flag",
    ),
    re_path(r"^(?P<path>.*)/$", views.page_detail, name="page-detail"),
]
