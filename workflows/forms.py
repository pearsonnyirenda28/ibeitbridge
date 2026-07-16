from django import forms
from .models import WorkflowTemplate
from documents.models import Document


class WorkflowStartForm(forms.Form):
    template = forms.ModelChoiceField(queryset=WorkflowTemplate.objects.all(), label="Workflow template")
    document = forms.ModelChoiceField(queryset=Document.objects.none(), label="Document")

    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        qs = Document.objects.select_related("department")
        if user and not user.is_staff:
            qs = qs.filter(is_confidential=False) | qs.filter(department=user.department)
        self.fields["document"].queryset = qs.distinct()
