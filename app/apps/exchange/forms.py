from django import forms
from django.utils.translation import gettext_lazy as _

from core.visibility import VIS_PRIVATE, VIS_PUBLIC
from exchange.markdown_import import RENAME, SKIP, page_at
from exchange.sources import ImportProblem


class ImportForm(forms.Form):
    archive = forms.FileField(
        label=_("ZIP archive"),
        required=False,
        widget=forms.ClearableFileInput(attrs={"class": "wf-input", "accept": ".zip"}),
        help_text=_(
            "An Obsidian vault, or a folder of Markdown files, zipped. 20 MB at most: use "
            "the import_markdown command for more."
        ),
    )
    # What the preview shows is what is imported: the file is kept until it is confirmed.
    token = forms.CharField(required=False, widget=forms.HiddenInput)
    under = forms.CharField(
        label=_("Import under"),
        required=False,
        widget=forms.TextInput(attrs={"class": "wf-input"}),
        help_text=_(
            "The address of a page, such as world/places. Empty: at the top of the wiki."
        ),
    )
    visibility = forms.ChoiceField(
        label=_("Who can read the pages"),
        choices=[
            (VIS_PRIVATE, _("Only those who may edit the wiki")),
            (VIS_PUBLIC, _("Everyone who can read the wiki")),
        ],
        initial=VIS_PRIVATE,
        widget=forms.Select(attrs={"class": "wf-input"}),
        help_text=_(
            "Notes often hold what players must not read: look at them before opening them."
        ),
    )
    on_conflict = forms.ChoiceField(
        label=_("A page already has that address"),
        choices=[
            (SKIP, _("Leave the page of the wiki, do not import that note")),
            (RENAME, _("Import the note under another address")),
        ],
        initial=SKIP,
        widget=forms.Select(attrs={"class": "wf-input"}),
    )

    def clean_under(self):
        try:
            self.parent = page_at(self.cleaned_data["under"])
        except ImportProblem as problem:
            raise forms.ValidationError(str(problem)) from None
        return self.cleaned_data["under"]

    def clean(self):
        cleaned = super().clean()
        if not cleaned.get("token") and not cleaned.get("archive"):
            self.add_error("archive", _("Choose the archive to import."))
        return cleaned
