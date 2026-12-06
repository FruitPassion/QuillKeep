from django.db import migrations

# Frozen here on purpose: a migration must not follow the application code.
CREATE_SQL = (
    "CREATE VIRTUAL TABLE pages_search USING fts5("
    "title, body, tokenize='unicode61 remove_diacritics 2', prefix='2 3 4')"
)
DROP_SQL = "DROP TABLE IF EXISTS pages_search"


def fill_index(apps, schema_editor):
    from core.utils.markdown import plain_text

    Page = apps.get_model("pages", "Page")
    rows = [
        (page.pk, page.title, plain_text(page.content_md))
        for page in Page.objects.filter(is_published=True, show_in_nav=True)
    ]
    with schema_editor.connection.cursor() as cursor:
        cursor.executemany(
            "INSERT INTO pages_search(rowid, title, body) VALUES (%s, %s, %s)",
            rows,
        )


class Migration(migrations.Migration):
    dependencies = [
        ("pages", "0004_page_cover_image"),
    ]

    operations = [
        migrations.RunSQL(CREATE_SQL, DROP_SQL),
        migrations.RunPython(fill_index, migrations.RunPython.noop),
    ]
