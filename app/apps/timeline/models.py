from colorfield.fields import ColorField
from django.core.exceptions import ValidationError
from django.db import models
from django.utils.text import slugify
from django.utils.translation import gettext_lazy as _

from multilingual.query import TranslatableManager
from pages.models import Page


class Calendar(models.Model):
    name = models.CharField(max_length=120, unique=True, verbose_name=_("Name"))
    slug = models.SlugField(max_length=120, unique=True, verbose_name=_("Slug"))
    weekdays = models.JSONField(
        default=list,
        blank=True,
        help_text=_("Ex: ['Sol', 'Lun', ...']"),
        verbose_name=_("Weekdays"),
    )
    allow_negative_years = models.BooleanField(
        default=True,
        help_text=_("Allow years < 0 (before the Era)"),
        verbose_name=_("Allow negative years"),
    )
    epoch_label = models.CharField(
        max_length=40,
        blank=True,
        help_text=_("Ex: 'AE' / 'A.E.' / 'Ancient Era'"),
        verbose_name=_("Epoch label"),
    )

    objects = TranslatableManager()

    class Meta:
        base_manager_name = "objects"
        verbose_name = _("Calendar")
        verbose_name_plural = _("Calendars")
        ordering = ["name"]

    def __str__(self):
        return self.name

    def save(self, *a, **k):
        if not self.slug:
            self.slug = slugify(self.name)
        return super().save(*a, **k)

    def calendar_month_lengths(self) -> list[int]:
        return list(self.months.order_by("order").values_list("length_days", flat=True))

    def total_weekdays(self) -> int:
        return len(self.weekdays) if self.weekdays else 0

    def day_of_year(self, month_order: int, day: int) -> int:
        """0-index: 1st day of the year => 0"""
        lengths = self.calendar_month_lengths()
        return sum(lengths[: month_order - 1]) + (day - 1)

    def year_length(self) -> int:
        return sum(self.calendar_month_lengths())

    @staticmethod
    def get_active_calendar():
        """Returns the single configured calendar (or None if none)."""
        from timeline.models import Calendar

        return Calendar.objects.first()


class CalendarMonth(models.Model):
    calendar = models.ForeignKey(
        Calendar,
        related_name="months",
        on_delete=models.CASCADE,
        verbose_name=_("Calendar"),
    )
    order = models.PositiveIntegerField(verbose_name=_("Order"))
    name = models.CharField(max_length=80, verbose_name=_("Name"))
    length_days = models.PositiveIntegerField(verbose_name=_("Length (days)"))
    is_intercalary = models.BooleanField(
        default=False,
        help_text=_("Intercalary month/day (always present)"),
        verbose_name=_("Intercalary"),
    )

    objects = TranslatableManager()

    class Meta:
        base_manager_name = "objects"
        verbose_name = _("Calendar month")
        verbose_name_plural = _("Calendar months")
        unique_together = [("calendar", "order")]
        ordering = ["calendar", "order"]

    def __str__(self):
        return (
            f"{self.calendar.name}: {self.order} - {self.name} ({self.length_days} j)"
        )


class CalendarInstant(models.Model):
    calendar = models.ForeignKey(
        Calendar,
        related_name="instants",
        on_delete=models.CASCADE,
        verbose_name=_("Calendar"),
    )
    year = models.IntegerField(
        help_text=_("0 allowed, negative if before the Era if desired"),
        verbose_name=_("Year"),
    )
    month = models.ForeignKey(
        CalendarMonth, on_delete=models.PROTECT, verbose_name=_("Month")
    )
    day = models.PositiveIntegerField(verbose_name=_("Day"))
    # ordinal index for sorting (days since year 0 of this calendar)
    ordinal = models.BigIntegerField(
        db_index=True, editable=False, verbose_name=_("Ordinal")
    )

    # marks an imprecise date
    is_vague = models.BooleanField(
        default=False,
        help_text=_(
            "If checked: the date is considered approximate (display ~), "
            "but the ordinal is still calculated precisely."
        ),
        verbose_name=_("Vague"),
    )

    objects = TranslatableManager()

    class Meta:
        base_manager_name = "objects"
        verbose_name = _("Calendar instant")
        verbose_name_plural = _("Calendar instants")
        ordering = ["ordinal", "id"]

    def __str__(self):
        if self.year < 0:
            year_str = f"{-self.year} {'ans' if self.is_vague else ''} avant {self.calendar.epoch_label}".strip()
        else:
            year_str = f"{self.year}"
        if self.is_vague:
            lab = f"environs {year_str}".strip()
        else:
            lab = f"{self.day} {self.month.name} {year_str}".strip()
        return lab

    def clean(self):
        if self.month.calendar_id != self.calendar_id:
            raise ValidationError(_("The month does not belong to the calendar."))
        if self.day < 1 or self.day > self.month.length_days:
            raise ValidationError(_("Day out of range for this month."))

    def save(self, *a, **k):
        self.ordinal = self.compute_ordinal()
        super().save(*a, **k)

    def compute_ordinal(self) -> int:
        months = list(
            self.calendar.months.order_by("order").values_list("length_days", flat=True)
        )
        ylen = sum(months)
        base = self.year * ylen
        offset = sum(months[: self.month.order - 1])
        return base + offset + (self.day - 1)


class CalendarSpan(models.Model):
    calendar = models.ForeignKey(
        Calendar,
        related_name="spans",
        on_delete=models.CASCADE,
        verbose_name=_("Calendar"),
    )
    start = models.ForeignKey(
        CalendarInstant,
        related_name="span_start",
        on_delete=models.CASCADE,
        verbose_name=_("Start"),
    )
    end = models.ForeignKey(
        CalendarInstant,
        related_name="span_end",
        null=True,
        blank=True,
        on_delete=models.CASCADE,
        verbose_name=_("End"),
    )
    # For fast sorting
    start_ordinal = models.BigIntegerField(
        db_index=True, editable=False, verbose_name=_("Start ordinal")
    )
    end_ordinal = models.BigIntegerField(
        db_index=True,
        editable=False,
        null=True,
        blank=True,
        verbose_name=_("End ordinal"),
    )

    objects = TranslatableManager()

    class Meta:
        base_manager_name = "objects"
        verbose_name = _("Calendar span")
        verbose_name_plural = _("Calendar spans")
        ordering = ["start_ordinal", "id"]

    def clean(self):
        if self.start.calendar_id != self.calendar_id:
            raise models.ValidationError(_("Start does not belong to the calendar."))
        if self.end and self.end.calendar_id != self.calendar_id:
            raise models.ValidationError(_("End does not belong to the calendar."))
        if self.end and self.end.ordinal < self.start.ordinal:
            raise models.ValidationError(_("End < Start."))

    def save(self, *a, **k):
        self.start_ordinal = self.start.ordinal
        self.end_ordinal = self.end.ordinal if self.end else None
        super().save(*a, **k)

    def __str__(self):
        if self.end:
            return f"{self.start} → {self.end}"
        return f"{self.start}"


class CalendarEntry(models.Model):
    calendar = models.ForeignKey(
        Calendar,
        related_name="entries",
        on_delete=models.CASCADE,
        verbose_name=_("Calendar"),
    )
    span = models.ForeignKey(
        CalendarSpan,
        related_name="entries",
        on_delete=models.CASCADE,
        verbose_name=_("Span"),
    )
    title = models.CharField(
        max_length=200, blank=True, default="", verbose_name=_("Title")
    )
    description_md = models.TextField(
        blank=True, default="", verbose_name=_("Description (Markdown)")
    )
    page = models.ForeignKey(
        "pages.Page",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        verbose_name=_("Page"),
    )
    session = models.ForeignKey(
        "campaigns.Session",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        verbose_name=_("Session"),
    )

    objects = TranslatableManager()

    class Meta:
        base_manager_name = "objects"
        verbose_name = _("Calendar entry")
        verbose_name_plural = _("Calendar entries")
        ordering = ["span__start_ordinal", "id"]

    # Set (as a queryset annotation) by the admin while the campaigns module is off, so that
    # an entry is not named after its session.
    hide_session = False

    def __str__(self):
        if self.title:
            base = self.title
        elif self.page_id:
            base = self.page.title
        elif self.session_id and not self.hide_session:
            base = self.session.title
        else:
            base = _("Entry")
        return f"{base} @ {self.calendar.name}"

    def clean(self):
        if not self.page_id and not self.session_id and not self.title:
            raise ValidationError(
                _("At least one of title, page, or session must be provided.")
            )

        if self.page_id and self.page.type != Page.TYPE_EVENT:
            raise ValidationError(_("The linked page must be of type 'Event'."))
        if self.span_id and self.calendar_id:
            if self.span.calendar_id != self.calendar_id:
                raise ValidationError(_("The span does not belong to the calendar."))


class Era(models.Model):
    calendar = models.ForeignKey(
        Calendar,
        related_name="eras",
        on_delete=models.CASCADE,
        verbose_name=_("Calendar"),
    )
    name = models.CharField(max_length=100, verbose_name=_("Name"))  # "Age of Kings"
    abbrev = models.CharField(
        max_length=12, blank=True, verbose_name=_("Abbreviation")
    )  # "AR" (display "102 AR")
    color = ColorField(blank=True, verbose_name=_("Color"))  # optional badge
    order = models.PositiveIntegerField(default=1, verbose_name=_("Order"))

    description = models.TextField(blank=True, verbose_name=_("Description"))

    # millestone (inclusive) via Instants
    # CHANGE: start becomes optional to handle "since an undefined time"
    start = models.ForeignKey(
        CalendarInstant,
        related_name="era_start",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        help_text=_("Can be empty for an era with an undefined start."),
        verbose_name=_("Start"),
    )
    end = models.ForeignKey(
        CalendarInstant,
        related_name="era_end",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        help_text=_("Empty if the era is ongoing."),
        verbose_name=_("End"),
    )

    # caches for quick queries
    # CHANGE: allow null for start_ordinal (start -inf) as for end_ordinal (+inf)
    start_ordinal = models.BigIntegerField(
        db_index=True,
        editable=False,
        null=True,
        blank=True,
        help_text=_("Null if undefined start"),
        verbose_name=_("Start ordinal"),
    )
    end_ordinal = models.BigIntegerField(
        db_index=True,
        editable=False,
        null=True,
        blank=True,
        help_text=_("Null if undefined end"),
        verbose_name=_("End ordinal"),
    )

    objects = TranslatableManager()

    class Meta:
        base_manager_name = "objects"
        verbose_name = _("Era")
        verbose_name_plural = _("Eras")
        ordering = ["order", "start_ordinal"]
        constraints = [
            models.UniqueConstraint(fields=["calendar", "order"], name="uniqera_order"),
        ]

    def __str__(self):
        return self.name

    # ---------- Validations ----------
    def clean(self):
        # at least one bound must exist
        if not self.start and not self.end:
            raise ValidationError(
                _("An era must have at least one bound (start or end).")
            )

        if self.start and self.start.calendar_id != self.calendar_id:
            raise ValidationError(
                _("The start instant does not belong to the calendar.")
            )
        if self.end and self.end.calendar_id != self.calendar_id:
            raise ValidationError(_("The end instant does not belong to the calendar."))

        # consistency of bounds if both exist
        if self.start and self.end and self.end.ordinal < self.start.ordinal:
            raise ValidationError(_("End of era < start of era."))

    def save(self, *a, **k):
        self.start_ordinal = self.start.ordinal if self.start else None
        self.end_ordinal = self.end.ordinal if self.end else None
        super().save(*a, **k)

    # ---------- Utils ----------
    def contains_ordinal(self, ordv: int) -> bool:
        """Test membership handling open bounds."""
        left_ok = True if self.start_ordinal is None else (ordv >= self.start_ordinal)
        right_ok = True if self.end_ordinal is None else (ordv <= self.end_ordinal)
        return left_ok and right_ok

    def year_inera(self, cal: Calendar, ordv: int) -> int | None:
        """
        1-index: first year of era = 1.
        If the start is undefined, numbering is not possible -> returns None.
        """
        if self.start_ordinal is None:
            return None
        return ((ordv - self.start_ordinal) // cal.year_length()) + 1


class Season(models.Model):
    calendar = models.ForeignKey(
        Calendar,
        related_name="seasons",
        on_delete=models.CASCADE,
        verbose_name=_("Calendar"),
    )
    name = models.CharField(max_length=60, verbose_name=_("Name"))  # "Printemps"
    order = models.PositiveIntegerField(default=1, verbose_name=_("Order"))
    color = ColorField(blank=True, verbose_name=_("Color"))  # badge optionnel
    icon = models.CharField(max_length=32, blank=True, verbose_name=_("Icon"))

    objects = TranslatableManager()

    class Meta:
        base_manager_name = "objects"
        verbose_name = _("Season")
        verbose_name_plural = _("Seasons")
        ordering = ["order", "name"]

    def __str__(self):
        return self.name


class SeasonSegment(models.Model):
    season = models.ForeignKey(
        Season,
        related_name="segments",
        on_delete=models.CASCADE,
        verbose_name=_("Season"),
    )
    start_month_order = models.PositiveIntegerField(verbose_name=_("Start month"))
    start_day = models.PositiveIntegerField(verbose_name=_("Start day"))
    end_month_order = models.PositiveIntegerField(verbose_name=_("End month"))
    end_day = models.PositiveIntegerField(verbose_name=_("End day"))

    objects = TranslatableManager()

    class Meta:
        base_manager_name = "objects"
        verbose_name = _("Season segment")
        verbose_name_plural = _("Season segments")
        ordering = ["season", "start_month_order", "start_day"]

    def __str__(self):
        return f"{self.season.name}: {self.start_month_order}/{self.start_day} → {self.end_month_order}/{self.end_day}"

    def contains_doy(self, cal: Calendar, doy: int) -> bool:
        s = cal.day_of_year(self.start_month_order, self.start_day)
        e = cal.day_of_year(self.end_month_order, self.end_day)
        if s <= e:
            return s <= doy <= e
        # wrap end of year (e.g., Winter: Nov -> Feb)
        return doy >= s or doy <= e
