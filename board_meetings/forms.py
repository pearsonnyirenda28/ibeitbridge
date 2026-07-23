from django import forms
from .models import Meeting, Resolution


class MeetingForm(forms.ModelForm):
    class Meta:
        model = Meeting
        fields = [
            "title", "meeting_type", "committee", "scheduled_date", "venue",
            "chairperson", "is_virtual", "attendees",
        ]
        widgets = {
            "scheduled_date": forms.DateTimeInput(attrs={"type": "datetime-local"}),
            "attendees": forms.CheckboxSelectMultiple,
        }
        help_texts = {
            "attendees": "Leave unchecked entirely to allow any logged-in user to join the video call.",
        }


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
