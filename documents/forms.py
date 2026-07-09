from django import forms
from .models import Document, DocumentCategory


class DocumentUploadForm(forms.ModelForm):
    class Meta:
        model = Document
        fields = ["title", "file", "category", "department", "description", "is_confidential"]

    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["category"].queryset = DocumentCategory.objects.all()
        self.fields["category"].required = False

        # Non-staff users can only file documents under their own department.
        if user and not user.is_staff:
            if user.department:
                self.fields["department"].initial = user.department
                self.fields["department"].disabled = True
            # Confidentiality flag reserved for staff/department heads.
            if not user.is_department_head:
                self.fields["is_confidential"].disabled = True
                self.fields["is_confidential"].initial = False
