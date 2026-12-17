from django.contrib import admin, messages
from django.db.models import Count
from django.shortcuts import redirect, render
from django.urls import path, reverse
from django.utils.html import format_html
from django.utils.translation import gettext_lazy as _
from unfold.admin import ModelAdmin
from unfold.decorators import action

from campaigns.models import Session
from core.models import MarkdownImage, MarkdownImageUsage
from core.utils.admin_helper import (
    delete_storage_files,
    list_storage_files,
    sanitize_selected,
    scan_model_markdown,
    scan_revisions,
    scan_translations,
)
from core.widgets import MarkdownEditorWidget
from multilingual.models import Translation
from notifications.utils import log_change
from pages.models import Page, PageRevision, PageTemplate
from setup.modules import HEALTH, is_enabled
from timeline.models import CalendarEntry


class MarkdownAdminMixin:
    """Markdown editor (EasyMDE) on every `*_md` text field of the model."""

    # "page" or "session": the editor of "content_md" lists its unlinked mentions.
    unlinked_mentions: str | None = None

    def formfield_for_dbfield(self, db_field, request, **kwargs):
        if (
            db_field.name.endswith("_md")
            and db_field.get_internal_type() == "TextField"
        ):
            kwargs["widget"] = MarkdownEditorWidget
            if (
                self.unlinked_mentions
                and db_field.name == "content_md"
                and is_enabled(HEALTH, request)
            ):
                kwargs["widget"] = MarkdownEditorWidget(
                    {"data-unlinked-mentions": self.unlinked_mentions}
                )
        return super().formfield_for_dbfield(db_field, request, **kwargs)


class LoggedModelAdmin(ModelAdmin):
    def log_url(self, obj, deleted=False) -> str:
        """Where the notification leads: the public page, or else the admin (an object without a
        page of its own, such as a map, would otherwise lead nowhere)."""
        if hasattr(obj, "get_absolute_url"):
            return ""  # log_change asks the object
        opts = self.model._meta
        if deleted:
            return reverse(f"admin:{opts.app_label}_{opts.model_name}_changelist")
        return reverse(
            f"admin:{opts.app_label}_{opts.model_name}_change", args=[obj.pk]
        )

    def save_model(self, request, obj, form, change):
        super().save_model(request, obj, form, change)
        action = "update" if change else "create"
        msg = _(
            f"{request.user} has {'modified' if change else 'created'} {type(obj).__name__} « {getattr(obj, 'title', getattr(obj, 'slug', obj.pk))} »"
        )
        log_change(request.user, obj, action, msg, self.log_url(obj))

    def delete_model(self, request, obj):
        msg = _(
            f"{request.user} has deleted {type(obj).__name__} « {getattr(obj, 'title', getattr(obj, 'slug', obj.pk))} »"
        )
        log_change(request.user, obj, "delete", msg, self.log_url(obj, deleted=True))
        super().delete_model(request, obj)


@admin.register(MarkdownImage)
class MarkdownImageAdmin(ModelAdmin):
    actions_list = ["open_report"]
    list_display = (
        "id",
        "preview",
        "file",
        "uploaded_at",
        "uploaded_by",
    )
    list_filter = ("uploaded_at", "uploaded_by")
    search_fields = ("file", "uploaded_by__username", "uploaded_by__email")
    readonly_fields = ("preview", "uploaded_at", "uploaded_by")

    def get_urls(self):
        urls = super().get_urls()
        custom = [
            path(
                "report/", self.admin_site.admin_view(self.report_view), name="report"
            ),
            path(
                "report/rescan/",
                self.admin_site.admin_view(self.rescan_view),
                name="report_rescan",
            ),
        ]
        return custom + urls

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    @action(description=_("Usage report"), icon="warning")
    def open_report(self, request):
        return redirect(reverse("admin:report"))

    def preview(self, obj):
        if not obj.file:
            return "-"
        return format_html(
            '<img src="{}" class="rounded-default" style="max-height:80px; max-width:160px;" alt="">',
            obj.file.url,
        )

    preview.short_description = _("Preview")

    def report_view(self, request):
        storage, upload_dir = self._get_storage_and_upload_dir()
        disk_files, db_files = self._get_disk_and_db_files(storage, upload_dir)

        fs_orphans = sorted(disk_files - db_files)
        db_unused_qs = self._get_db_unused_qs()

        if request.method == "POST":
            handled = self._handle_report_post(
                request, storage, upload_dir, fs_orphans, db_unused_qs
            )
            if handled:
                return redirect(request.get_full_path())

        context = self._build_report_context(
            request, upload_dir, disk_files, db_files, fs_orphans, db_unused_qs
        )
        return render(request, "admin/markdownimage_report.html", context)

    def _get_storage_and_upload_dir(self):
        field = MarkdownImage._meta.get_field("file")
        return field.storage, field.upload_to

    def _get_disk_and_db_files(self, storage, upload_dir):
        disk_files = set(list_storage_files(storage, upload_dir))
        db_files = set(
            MarkdownImage.objects.exclude(file="")
            .exclude(file__isnull=True)
            .values_list("file", flat=True)
        )
        return disk_files, db_files

    def _get_db_unused_qs(self):
        return (
            MarkdownImage.objects.annotate(u=Count("usages"))
            .filter(u=0)
            .order_by("-uploaded_at")
        )

    def _build_report_context(
        self, request, upload_dir, disk_files, db_files, fs_orphans, db_unused_qs
    ):
        return dict(
            self.admin_site.each_context(request),
            title=_("Report - Markdown images"),
            upload_dir=upload_dir,
            counts={
                "disk": len(disk_files),
                "db": len(db_files),
                "fs_orphans": len(fs_orphans),
                "db_unused": db_unused_qs.count(),
            },
            fs_orphans=fs_orphans,
            db_unused=db_unused_qs[:500],
        )

    def _handle_report_post(
        self, request, storage, upload_dir, fs_orphans, db_unused_qs
    ) -> bool:
        action = request.POST.get("action") or ""
        handlers = {
            "delete_fs_selected": lambda: self._delete_fs_selected(
                request, storage, upload_dir, fs_orphans
            ),
            "delete_fs_all": lambda: self._delete_fs_all(request, storage, fs_orphans),
            "delete_db_unused_selected": lambda: self._delete_db_unused_selected(
                request
            ),
            "delete_db_unused_all": lambda: self._delete_db_unused_all(
                request, db_unused_qs
            ),
        }
        handler = handlers.get(action)
        if not handler:
            return False
        handler()
        return True

    def _delete_fs_all(self, request, storage, fs_orphans):
        deleted, errors = delete_storage_files(storage, fs_orphans)
        self._notify_fs_delete(request, deleted, errors)

    def _delete_fs_selected(self, request, storage, upload_dir, fs_orphans):
        selected = request.POST.getlist("fs_files")
        to_delete = sanitize_selected(selected, upload_dir, fs_orphans)
        deleted, errors = delete_storage_files(storage, to_delete)
        self._notify_fs_delete(request, deleted, errors)

    def _notify_fs_delete(self, request, deleted, errors):
        if deleted:
            self.message_user(
                request,
                _(f"{deleted} file(s) deleted from disk."),
                level=messages.SUCCESS,
            )
        if errors:
            self.message_user(
                request,
                _("Disk deletion errors: ") + self._format_errors(errors),
                level=messages.ERROR,
            )

    def _delete_db_unused_all(self, request, db_unused_qs):
        imgs = list(db_unused_qs.only("id", "file"))
        deleted, errors = self._delete_images_and_files(imgs)
        self._notify_db_delete(request, deleted, errors)

    def _delete_db_unused_selected(self, request):
        ids = request.POST.getlist("db_unused_ids")
        imgs = list(
            MarkdownImage.objects.filter(id__in=ids)
            .annotate(u=Count("usages"))
            .filter(u=0)
        )
        deleted, errors = self._delete_images_and_files(imgs)
        self._notify_db_delete(request, deleted, errors)

    def _delete_images_and_files(self, imgs):
        deleted = 0
        errors = []

        for img in imgs:
            try:
                if img.file:
                    img.file.delete(save=False)
                img.delete()
                deleted += 1
            except Exception as e:
                errors.append(f"{img.id} ({e})")

        return deleted, errors

    def _notify_db_delete(self, request, deleted, errors):
        if deleted:
            self.message_user(
                request,
                _(f"{deleted} unused DB image(s) deleted."),
                level=messages.SUCCESS,
            )
        if errors:
            self.message_user(
                request,
                _("DB deletion errors: ") + self._format_errors(errors),
                level=messages.ERROR,
            )

    def _format_errors(self, errors: list[str], limit: int = 5) -> str:
        head = "; ".join(errors[:limit])
        return head + ("..." if len(errors) > limit else "")

    def rescan_view(self, request):
        if request.method != "POST":
            context = dict(
                self.admin_site.each_context(request),
                title=_("Rescan usages - Markdown images"),
            )
            return render(request, "admin/markdownimage_rescan_confirm.html", context)

        MarkdownImageUsage.objects.all().delete()

        # Re-scan all the Markdown content
        scanned_objects = 0
        created_usages = 0

        created_usages += scan_model_markdown(Page, ["content_md"])
        scanned_objects += Page.objects.count()

        created_usages += scan_model_markdown(PageTemplate, ["content_md"])
        scanned_objects += PageTemplate.objects.count()

        created_usages += scan_model_markdown(Session, ["content_md"])
        scanned_objects += Session.objects.count()

        created_usages += scan_model_markdown(CalendarEntry, ["description_md"])
        scanned_objects += CalendarEntry.objects.count()

        created_usages += scan_revisions()
        scanned_objects += PageRevision.objects.count()

        created_usages += scan_translations()
        scanned_objects += Translation.objects.count()

        self.message_user(
            request,
            _(
                f"Rescan completed. Objects scanned: {scanned_objects}. Usages created: {created_usages}."
            ),
            level=messages.SUCCESS,
        )
        return redirect("..")
