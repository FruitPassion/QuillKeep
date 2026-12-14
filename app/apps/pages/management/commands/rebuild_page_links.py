from django.core.management.base import BaseCommand
from django.utils.translation import gettext_lazy as _

from campaigns.links import rebuild_session_links
from campaigns.models import Session
from pages import access
from pages.models import Page
from pages.utils import rebuild_page_links_for


class Command(BaseCommand):
    help = _("Rebuild internal links (PageLink) from contents.")

    def handle(self, *args, **options):
        access.bump()  # the pages may have changed without their signals (import, restore)
        total = Page.objects.count()
        self.stdout.write(
            _("Rebuilding links for {total} pages...").format(total=total)
        )
        for i, page in enumerate(Page.objects.iterator(), start=1):
            rebuild_page_links_for(page)
            if i % 50 == 0:
                self.stdout.write(
                    _("  - {i}/{total} pages processed").format(i=i, total=total)
                )
        self.stdout.write(
            _("Rebuilding links for {total} sessions...").format(
                total=Session.objects.count()
            )
        )
        for session in Session.objects.iterator():
            rebuild_session_links(session)
        self.stdout.write(self.style.SUCCESS(_("Done.")))
