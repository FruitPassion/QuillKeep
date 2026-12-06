from django.db import migrations, models


def to_plain_text(apps, schema_editor):
    """Turns the Markdown of the descriptions (and of their translations) into plain text."""
    from core.utils.markdown import plain_text

    Campaign = apps.get_model("campaigns", "Campaign")
    Translation = apps.get_model("multilingual", "Translation")
    MarkdownImageUsage = apps.get_model("core", "MarkdownImageUsage")
    ContentType = apps.get_model("contenttypes", "ContentType")

    for campaign in Campaign.objects.exclude(description=""):
        text = plain_text(campaign.description).strip()
        if text != campaign.description:
            Campaign.objects.filter(pk=campaign.pk).update(description=text)

    content_type = ContentType.objects.filter(app_label="campaigns", model="campaign").first()
    if content_type is None:
        return
    for translation in Translation.objects.filter(content_type=content_type):
        if "description_md" in translation.data:
            data = dict(translation.data)
            data["description"] = plain_text(data.pop("description_md")).strip()
            Translation.objects.filter(pk=translation.pk).update(data=data)
    MarkdownImageUsage.objects.filter(
        content_type=content_type, field_name="description_md"
    ).delete()


class Migration(migrations.Migration):
    dependencies = [
        ("campaigns", "0005_translatable_managers"),
        ("contenttypes", "0002_remove_content_type_name"),
        ("core", "0002_labels"),
        ("multilingual", "0001_initial"),
    ]

    operations = [
        migrations.RenameField(
            model_name="campaign", old_name="description_md", new_name="description"
        ),
        migrations.AlterField(
            model_name="campaign",
            name="description",
            field=models.TextField(blank=True, default="", verbose_name="Description"),
        ),
        migrations.RunPython(to_plain_text, migrations.RunPython.noop),
    ]
