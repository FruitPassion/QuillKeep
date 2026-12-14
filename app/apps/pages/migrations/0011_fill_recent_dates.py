"""The dates "recent pages" are sorted by, for the pages that already exist.

The day a page was first published was not kept: its creation is the closest to it. The changes of
its text are read from the versions kept in its history.
"""

from django.db import migrations
from django.db.models import F


def fill(apps, schema_editor):
    from pages.history import same, state_of

    Page = apps.get_model("pages", "Page")
    PageRevision = apps.get_model("pages", "PageRevision")
    Page.objects.filter(is_published=True, published_at=None).update(
        published_at=F("created_at")
    )

    changed, previous = {}, None
    for revision in PageRevision.objects.order_by(
        "page_id", "created_at", "pk"
    ).iterator():
        if (
            previous
            and previous.page_id == revision.page_id
            and not same(state_of(previous), state_of(revision), readers_only=True)
        ):
            changed[revision.page_id] = revision.created_at
        previous = revision
    for page_id, changed_at in changed.items():
        Page.objects.filter(pk=page_id).update(text_changed_at=changed_at)


class Migration(migrations.Migration):
    dependencies = [
        ("pages", "0010_page_published_at_page_text_changed_at"),
    ]

    operations = [
        migrations.RunPython(fill, migrations.RunPython.noop),
    ]
