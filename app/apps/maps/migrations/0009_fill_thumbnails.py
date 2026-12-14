"""The thumbnails of the maps that already exist: the next ones are made as a map is saved."""

from django.db import migrations


def fill(apps, schema_editor):
    from maps import thumbnails

    Map = apps.get_model("maps", "Map")
    for map_ in Map.objects.filter(thumbnail="").exclude(image="").iterator():
        thumbnails.refresh(map_)


class Migration(migrations.Migration):
    dependencies = [
        ("maps", "0008_map_thumbnail"),
    ]

    operations = [
        migrations.RunPython(fill, migrations.RunPython.noop),
    ]
