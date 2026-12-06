from django import forms
from django.contrib import admin
from django.core.exceptions import ValidationError
from django.db.models import BooleanField, Value
from django.utils.translation import gettext_lazy as _
from unfold.admin import ModelAdmin, TabularInline

from core.admin import MarkdownAdminMixin
from multilingual.admin import TranslationAdminMixin, TranslationInlineMixin
from setup.modules import CALENDAR, CAMPAIGNS, ModuleAdminMixin, is_enabled
from timeline.models import (
    Calendar,
    CalendarEntry,
    CalendarInstant,
    CalendarMonth,
    CalendarSpan,
    Era,
    Season,
    SeasonSegment,
)


class CalendarModuleAdmin(ModuleAdminMixin):
    module = CALENDAR


@admin.register(CalendarInstant)
class CalendarInstantAdmin(CalendarModuleAdmin, ModelAdmin):
    def has_module_permission(self, request):
        return False


class CalendarMonthInline(TranslationInlineMixin, TabularInline):
    model = CalendarMonth
    extra = 0


@admin.register(Calendar)
class CalendarAdmin(CalendarModuleAdmin, TranslationAdminMixin, ModelAdmin):
    list_display = ("name",)
    prepopulated_fields = {"slug": ("name",)}
    inlines = [CalendarMonthInline]
    search_fields = ("name", "slug")

    def has_add_permission(self, request):
        # One calendar per instance; the module and the Django permission still apply.
        return super().has_add_permission(request) and not Calendar.objects.exists()


class CalendarEntryForm(forms.ModelForm):
    # Virtual fields for start date
    start_year = forms.IntegerField(label=_("Start Year"))
    start_month = forms.ModelChoiceField(
        label=_("Start Month"),
        queryset=CalendarMonth.objects.all(),  # filtered in __init__
    )
    start_day = forms.IntegerField(label=_("Start Day"))

    # Virtual fields for end date (optional)
    end_year = forms.IntegerField(label=_("End Year"), required=False)
    end_month = forms.ModelChoiceField(
        label=_("End Month"),
        queryset=CalendarMonth.objects.all(),  # idem
        required=False,
    )
    end_day = forms.IntegerField(label=_("End Day"), required=False)

    class Meta:
        model = CalendarEntry
        # span is NOT included here, it is managed internally
        fields = [
            "calendar",
            "title",
            "description_md",
            "page",
            "session",
            "start_year",
            "start_month",
            "start_day",
            "end_year",
            "end_month",
            "end_day",
        ]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        calendar = None

        # If the form already has POST data, try to get the selected calendar
        if "calendar" in self.data:
            try:
                cal_id = int(self.data.get("calendar"))
                calendar = Calendar.objects.get(pk=cal_id)
            except (TypeError, ValueError, Calendar.DoesNotExist):
                calendar = None
        elif self.instance and self.instance.pk:
            # In edit mode, start from the instance's calendar
            calendar = self.instance.calendar

        # DDetermine the queryset of months
        if calendar:
            months_qs = CalendarMonth.objects.filter(calendar=calendar).order_by(
                "order"
            )
        else:
            # When creating before choosing a calendar: show all months
            months_qs = CalendarMonth.objects.all().order_by("calendar", "order")

        self.fields["start_month"].queryset = months_qs
        self.fields["end_month"].queryset = months_qs

        # Pre-fill when editing
        if self.instance and self.instance.pk and self.instance.span_id:
            span = self.instance.span
            start = span.start
            self.initial["start_year"] = start.year
            self.initial["start_month"] = start.month
            self.initial["start_day"] = start.day

            if span.end:
                end = span.end
                self.initial["end_year"] = end.year
                self.initial["end_month"] = end.month
                self.initial["end_day"] = end.day

    def clean(self):
        cleaned = super().clean()

        cal = cleaned.get("calendar")
        sy = cleaned.get("start_year")
        sm = cleaned.get("start_month")
        sd = cleaned.get("start_day")
        ey = cleaned.get("end_year")
        em = cleaned.get("end_month")
        ed = cleaned.get("end_day")

        if not cal:
            raise ValidationError(_("Please choose a calendar."))

        # Verify that the months belong to the calendar
        self.validate_calendar_months(cal, sm, em)

        # Start date is required
        self.validate_start_date(sy, sm, sd)

        # End date optional but complete
        self.validate_end_date(ey, em, ed)

        return cleaned

    def validate_calendar_months(self, cal, sm, em):
        if sm and sm.calendar_id != cal.id:
            raise ValidationError(
                _("The start month does not belong to this calendar.")
            )
        if em and em.calendar_id != cal.id:
            raise ValidationError(_("The end month does not belong to this calendar."))

    def validate_start_date(self, sy, sm, sd):
        if sy is None or sm is None or sd is None:
            raise ValidationError(_("The start date is required."))
        if sd < 1 or sd > sm.length_days:
            raise ValidationError(_("Start day out of range for this month."))

    def validate_end_date(self, ey, em, ed):
        if ey is not None or em is not None or ed is not None:
            if ey is None or em is None or ed is None:
                raise ValidationError(
                    _(
                        "For the end date, provide year + month + day or leave all empty."
                    )
                )
            if ed < 1 or ed > em.length_days:
                raise ValidationError(_("End day out of range for this month."))

    def save(self, commit=True):
        """
        Create / update CalendarInstant + CalendarSpan,
        then attach them to the entry.
        """
        entry: CalendarEntry = super().save(commit=False)
        data = self.cleaned_data

        cal: Calendar = data["calendar"]
        sy = data["start_year"]
        sm: CalendarMonth = data["start_month"]
        sd = data["start_day"]

        ey = data.get("end_year")
        em: CalendarMonth = data.get("end_month")
        ed = data.get("end_day")

        # Start / end instants
        start_inst = CalendarInstant.objects.filter(
            calendar=cal,
            year=sy,
            month=sm,
            day=sd,
        ).first()
        if not start_inst:
            start_inst = CalendarInstant.objects.create(
                calendar=cal,
                year=sy,
                month=sm,
                day=sd,
                is_vague=False,
            )

        end_inst = None
        if ey is not None and em is not None and ed is not None:
            end_inst = CalendarInstant.objects.filter(
                calendar=cal,
                year=ey,
                month=em,
                day=ed,
            ).first()
            if not end_inst:
                end_inst = CalendarInstant.objects.create(
                    calendar=cal,
                    year=ey,
                    month=em,
                    day=ed,
                    is_vague=False,
                )

        # Span existant ou nouveau
        if entry.pk and entry.span_id:
            span = entry.span
            span.calendar = cal
            span.start = start_inst
            span.end = end_inst
            span.save()
        else:
            span = CalendarSpan.objects.create(
                calendar=cal,
                start=start_inst,
                end=end_inst,
            )

        entry.calendar = cal
        entry.span = span

        if commit:
            entry.save()
            self.save_m2m()

        return entry


@admin.register(CalendarEntry)
class CalendarEntryAdmin(
    CalendarModuleAdmin, TranslationAdminMixin, MarkdownAdminMixin, ModelAdmin
):
    form = CalendarEntryForm
    list_display = ("__str__", "calendar", "display_span", "page", "session")
    list_filter = ("calendar",)
    search_fields = ("title", "description_md", "page__title", "session__title")
    autocomplete_fields = ("page", "session")
    exclude = ("span",)

    # Without the campaigns module, the link to a session is not shown nor editable (a stored
    # one is left as it is).
    def get_queryset(self, request):
        queryset = super().get_queryset(request)
        if is_enabled(CAMPAIGNS, request):
            return queryset
        return queryset.annotate(hide_session=Value(True, output_field=BooleanField()))

    def get_list_display(self, request):
        fields = super().get_list_display(request)
        if is_enabled(CAMPAIGNS, request):
            return fields
        return tuple(f for f in fields if f != "session")

    def get_search_fields(self, request):
        fields = super().get_search_fields(request)
        if is_enabled(CAMPAIGNS, request):
            return fields
        return tuple(f for f in fields if not f.startswith("session__"))

    def get_autocomplete_fields(self, request):
        fields = super().get_autocomplete_fields(request)
        if is_enabled(CAMPAIGNS, request):
            return fields
        return tuple(f for f in fields if f != "session")

    def get_exclude(self, request, obj=None):
        excluded = tuple(super().get_exclude(request, obj) or ())
        if is_enabled(CAMPAIGNS, request):
            return excluded
        return excluded + ("session",)

    def display_span(self, obj: CalendarEntry):
        if not obj.span_id:
            return "-"
        s = obj.span.start
        e = obj.span.end
        if e:
            return f"{s} → {e}"
        return f"{s}"

    display_span.short_description = _("Span")


class SeasonSegmentInline(TabularInline):
    model = SeasonSegment
    extra = 0


@admin.register(Season)
class SeasonAdmin(CalendarModuleAdmin, TranslationAdminMixin, ModelAdmin):
    list_display = ("name", "order", "calendar", "color", "icon")
    list_filter = ("calendar",)
    inlines = [SeasonSegmentInline]


@admin.register(Era)
class EraAdmin(CalendarModuleAdmin, TranslationAdminMixin, ModelAdmin):
    list_display = ("name", "abbrev", "calendar", "order", "start", "end")
    list_filter = ("calendar",)
    search_fields = ("name", "abbrev")
