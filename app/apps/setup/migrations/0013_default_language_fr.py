from django.db import migrations


def keep_the_old_default(apps, schema_editor):
    """Instances already set up with no language ran in French (the old default of the server).

    The browser's language is no longer consulted unless the multilingual module is on, so the
    language they had is written down instead of silently becoming English.
    """
    InstanceSettings = apps.get_model("setup", "InstanceSettings")
    InstanceSettings.objects.filter(
        setup_completed_at__isnull=False, default_language=""
    ).update(default_language="fr")


class Migration(migrations.Migration):

    dependencies = [
        ("setup", "0012_customfont"),
    ]

    operations = [
        migrations.RunPython(keep_the_old_default, migrations.RunPython.noop),
    ]
