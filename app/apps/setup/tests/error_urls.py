"""URL configuration of the error page tests: the real one, plus views that fail on purpose."""

from django.http import Http404
from django.urls import path

from quillkeep.urls import urlpatterns as project_urlpatterns


def boom(request):
    raise RuntimeError("SECRET-DETAIL of a bug")


def missing(request):
    raise Http404("SECRET-DETAIL of what is missing")


urlpatterns = [
    path("boom/", boom),
    path("missing/", missing),
    *project_urlpatterns,
]
