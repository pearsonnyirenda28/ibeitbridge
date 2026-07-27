from django import forms
from .models import Meeting, Resolution


class MeetingForm(forms.ModelForm):
    class Meta:
        model = Meeting
        fields = [
            "title", "meeting_type", "committee", "scheduled_date", "venue",
            "chairperson", "co_chairs", "minute_taker", "is_virtual", "attendees",
        ]
        widgets = {
            "scheduled_date": forms.DateTimeInput(attrs={"type": "datetime-local"}),
            "attendees": forms.CheckboxSelectMultiple,
            "co_chairs": forms.CheckboxSelectMultiple,
        }
        help_texts = {
            "attendees": "Leave unchecked entirely to allow any logged-in user to join the video call.",
            "co_chairs": "Vice Chair(s) / Co-Host(s) — share chairperson-level controls for this meeting.",
        }


class MinutesForm(forms.ModelForm):
    class Meta:
        model = Meeting
        fields = ["minutes_text", "minutes_finalized"]
        widgets = {
            "minutes_text": forms.Textarea(attrs={"rows": 20, "data-predictive": "true"}),
        }


class MinutesExportForm(forms.Form):
    """Password used to encrypt the exported .docx (wrapped in an
    AES-256 encrypted zip — see board_meetings/exports.py for why a zip
    wrapper rather than native Office encryption)."""

    password = forms.CharField(
        widget=forms.PasswordInput, min_length=6,
        help_text="At least 6 characters. You'll need to share this password "
                   "separately with whoever needs to open the file — it is not stored anywhere.",
    )
    confirm_password = forms.CharField(widget=forms.PasswordInput)

    def clean(self):
        cleaned = super().clean()
        if cleaned.get("password") != cleaned.get("confirm_password"):
            raise forms.ValidationError("Passwords don't match.")
        return cleaned


class ResolutionForm(forms.ModelForm):
    """'number' is deliberately excluded — it's auto-generated on save as
    RES-<year>-<sequence>, resetting each calendar year (see Resolution.save())."""

    class Meta:
        model = Resolution
        fields = [
            "title", "whereas_clauses", "therefore_clauses", "resolution_type",
            "meeting", "committee", "sponsor", "department",
            "date_proposed", "requires_ministry_approval", "attached_document",
        ]
        widgets = {
            "date_proposed": forms.DateInput(attrs={"type": "date"}),
            "whereas_clauses": forms.Textarea(attrs={"rows": 6, "data-predictive": "true"}),
            "therefore_clauses": forms.Textarea(attrs={"rows": 6, "data-predictive": "true"}),
        }
