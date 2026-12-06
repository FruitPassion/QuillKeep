from django.conf import settings
from django.db import migrations

# Frozen here on purpose: a migration must not follow the application code.
DROP_SQL = "DROP TABLE IF EXISTS pages_search"
CREATE_SQL = (
    "CREATE VIRTUAL TABLE pages_search USING fts5("
    "title, body, page_id UNINDEXED, lang UNINDEXED, "
    "tokenize='unicode61 remove_diacritics 2', prefix='2 3 4')"
)
# What it was before this migration, to go back.
OLD_CREATE_SQL = (
    "CREATE VIRTUAL TABLE pages_search USING fts5("
    "title, body, tokenize='unicode61 remove_diacritics 2', prefix='2 3 4')"
)


def site_language(schema_editor) -> str:
    """The main language of the site: the environment, else the instance settings, else Django's."""
    forced = getattr(settings, "INSTANCE_OVERRIDES", {}).get("default_language")
    if forced:
        return forced
    try:
        with schema_editor.connection.cursor() as cursor:
            cursor.execute("SELECT default_language FROM setup_instancesettings LIMIT 1")
            row = cursor.fetchone()
    except Exception:  # the settings do not exist yet (a new database): nothing to index anyway
        row = None
    return (row[0] if row and row[0] else None) or settings.LANGUAGE_CODE


def one_row_per_page(apps, schema_editor):
    """The pages again, one row each, in the main language (the multilingual module is off)."""
    from core.utils.markdown import plain_text

    Page = apps.get_model("pages", "Page")
    language = site_language(schema_editor)
    rows = [
        (page.pk, language, page.title, plain_text(page.content_md))
        for page in Page.objects.filter(is_published=True, show_in_nav=True)
    ]
    with schema_editor.connection.cursor() as cursor:
        cursor.executemany(
            "INSERT INTO pages_search(page_id, lang, title, body) VALUES (%s, %s, %s, %s)",
            rows,
        )


class Migration(migrations.Migration):
    dependencies = [
        ("pages", "0006_translatable_managers"),
    ]

    # Going back leaves the old table empty: ``manage.py rebuild_index`` fills it.
    operations = [
        migrations.RunSQL(DROP_SQL, OLD_CREATE_SQL),
        migrations.RunSQL(CREATE_SQL, DROP_SQL),
        migrations.RunPython(one_row_per_page, migrations.RunPython.noop),
    ]
