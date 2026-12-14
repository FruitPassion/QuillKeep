from django.contrib.contenttypes.models import ContentType

from core.models import MarkdownImage, MarkdownImageUsage
from core.utils.markdown_images import extract_storage_names
from core.utils.signal_helper import revision_markdown


def list_storage_files(storage, base_path):
    files = []

    def walk(path):
        try:
            dirs, filenames = storage.listdir(path)
        except Exception:
            return
        for name in filenames:
            files.append(f"{path.rstrip('/')}/{name}" if path else name)
        for d in dirs:
            walk(f"{path.rstrip('/')}/{d}" if path else d)

    walk(base_path.rstrip("/"))
    return files


def sanitize_selected(selected, upload_dir, allowed_list):
    allowed = set(allowed_list)
    prefix = upload_dir.rstrip("/") + "/"
    out = []
    for f in selected:
        if f in allowed and f.startswith(prefix):
            out.append(f)
    return out


def delete_storage_files(storage, files):
    deleted = 0
    errors = []
    for f in files:
        try:
            storage.delete(f)
            deleted += 1
        except Exception as e:
            errors.append(f"{f} ({e})")
    return deleted, errors


def scan_model_markdown(model, fields):
    """
    Goes through every object of the model, extracts the markdown_images/... images and creates
    their usages. Returns the number of usages created.
    """
    ct = ContentType.objects.get_for_model(model)
    total_created = 0

    # load only the fields we need
    qs = model.objects.all().only("id", *fields)

    # map file.name -> id up front to avoid N queries with many images
    # (names are collected as we go; simple approach: by batch)
    batch_size = 500

    buffer = []
    for obj in qs.iterator(chunk_size=2000):
        for field_name in fields:
            md = getattr(obj, field_name, "") or ""
            names = extract_storage_names(md)
            for n in names:
                buffer.append((obj.id, field_name, n))

        if len(buffer) >= batch_size:
            total_created += flush_usage_buffer(ct, buffer)
            buffer.clear()

    if buffer:
        total_created += flush_usage_buffer(ct, buffer)
    return total_created


def scan_translations():
    """The same for the Markdown texts of the translations. Returns the usages created."""
    from multilingual.models import Translation

    ct = ContentType.objects.get_for_model(Translation)
    buffer, created = [], 0
    for row in Translation.objects.iterator(chunk_size=2000):
        for field_name, md in row.data.items():
            if field_name.endswith("_md"):
                buffer.extend(
                    (row.pk, field_name, n) for n in extract_storage_names(md)
                )
        if len(buffer) >= 500:
            created += flush_usage_buffer(ct, buffer)
            buffer.clear()
    if buffer:
        created += flush_usage_buffer(ct, buffer)
    return created


def scan_revisions():
    """The same for the past versions of the pages. Returns the usages created."""
    from pages.models import PageRevision

    ct = ContentType.objects.get_for_model(PageRevision)
    buffer, created = [], 0
    rows = PageRevision.objects.values_list("pk", "content_md", "translations")
    for pk, content_md, translations in rows.iterator(chunk_size=500):
        md = revision_markdown(content_md, translations)
        buffer.extend((pk, "content_md", n) for n in extract_storage_names(md))
        if len(buffer) >= 500:
            created += flush_usage_buffer(ct, buffer)
            buffer.clear()
    if buffer:
        created += flush_usage_buffer(ct, buffer)
    return created


def flush_usage_buffer(ct, buffer):
    """
    buffer: list[(object_id, field_name, file_name)]
    """
    file_names = {n for _, _, n in buffer}
    img_map = dict(
        MarkdownImage.objects.filter(file__in=file_names).values_list("file", "id")
    )

    to_create = []
    for object_id, field_name, file_name in buffer:
        image_id = img_map.get(file_name)
        if not image_id:
            continue
        to_create.append(
            MarkdownImageUsage(
                image_id=image_id,
                content_type=ct,
                object_id=object_id,
                field_name=field_name,
            )
        )

    # ignore_conflicts, thanks to the unique constraint
    MarkdownImageUsage.objects.bulk_create(to_create, ignore_conflicts=True)
    return len(to_create)
