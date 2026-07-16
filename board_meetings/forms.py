from django import forms
from .models import Meeting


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
