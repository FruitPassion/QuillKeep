"""
URL configuration for quillkeep project.

The `urlpatterns` list routes URLs to views. For more information please see:
    https://docs.djangoproject.com/en/5.2/topics/http/urls/
Examples:
Function views
    1. Add an import:  from my_app import views
    2. Add a URL to urlpatterns:  path('', views.home, name='home')
Class-based views
    1. Add an import:  from other_app.views import Home
    2. Add a URL to urlpatterns:  path('', Home.as_view(), name='home')
Including another URLconf
    1. Import the include() function: from django.urls import include, path
from django.views.i18n import JavaScriptCatalog
    2. Add a URL to urlpatterns:  path('blog/', include('blog.urls'))
"""

from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.shortcuts import redirect
from django.urls import include, path
from django.views.i18n import JavaScriptCatalog

from accounts.invitations import accept_invitation
from core import views
from exchange import views as exchange_views
from health import views as health_views
from pages import views as pages_views
from setup.views import healthz


def redirect_to_allauth_login(request):
    return redirect("account_login")


def shared():
    """Routes that have no language in their address, whatever the instance's mode."""
    return [
        path("i18n/lang/<str:code>/", views.switch_language, name="switch-language"),
        path("i18n/", include("django.conf.urls.i18n")),
        # Texts of the admin scripts (frontend/admin/*.js): domain "djangojs" of locale/.
        path(
            "i18n/catalog/",
            JavaScriptCatalog.as_view(domain="djangojs"),
            name="js-catalog",
        ),
        path("healthz", healthz, name="healthz"),
        path("setup/", include("setup.urls")),
        path(
            "admin/easymde/upload-image/",
            views.easymde_image_upload,
            name="easymde-image-upload",
        ),
        path("admin/easymde/preview/", views.easymde_preview, name="easymde-preview"),
        path("admin/easymde/targets/", views.easymde_targets, name="easymde-targets"),
        path(
            "admin/health/wanted-pages/",
            admin.site.admin_view(health_views.wanted_pages),
            name="health-wanted-pages",
        ),
        path(
            "admin/health/orphan-pages/",
            admin.site.admin_view(health_views.orphan_pages),
            name="health-orphan-pages",
        ),
        path(
            "admin/health/unlinked-mentions/",
            admin.site.admin_view(health_views.unlinked_mentions),
            name="health-unlinked-mentions",
        ),
        path(
            "admin/health/unlinked-mentions/ignore/",
            admin.site.admin_view(health_views.ignore_title),
            name="health-ignore-title",
        ),
        path(
            "admin/health/unlinked-mentions/citing/<int:pk>/",
            admin.site.admin_view(health_views.citing_texts),
            name="health-citing",
        ),
        path(
            "admin/exchange/import/",
            admin.site.admin_view(exchange_views.import_pages),
            name="exchange-import",
        ),
        path("admin/login/", redirect_to_allauth_login),
        path("admin/", admin.site.urls),
        path(
            "accounts/invite/<str:token>/",
            accept_invitation,
            name="invitation_accept",
        ),
        path("accounts/", include("allauth.urls")),
        # JSON endpoints called by static JS with fixed paths: language-independent,
        # so they live outside i18n_patterns (no /fr/ or /en/ prefix to guess).
        path(
            "api/page/preview/<int:pk>/",
            pages_views.page_preview,
            name="page-preview",
        ),
        path("maps/", include("maps.urls")),
    ]


def localized():
    """The public pages. Last is the catch-all of the pages: it must come after everything else."""
    return [
        path("campaigns/", include("campaigns.urls")),
        path("maps/", include("maps.urls_public")),
        path("calendar/", include("timeline.urls")),
        path("graph/", include("network.urls")),
        path("notifications/", include("notifications.urls")),
        path("", include("core.urls")),
        path("", include("pages.urls")),
    ]


def media():
    return static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)


# One language: no prefix in the addresses. This is the default (``ROOT_URLCONF``): addresses
# built outside a request (commands, signals) are the plain ones. ``quillkeep.urls_multilingual``
# is the one used, per request, when the multilingual module is on (see setup.middleware).
# The media come before the catch-all of the pages, which now sits at the root.
urlpatterns = shared() + media() + localized()
