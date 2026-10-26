import hashlib
from django import forms
from .models import Document, DocumentCategory


class DocumentUploadForm(forms.ModelForm):
    # Not a model field -- just an instruction to the upload view.
    keep_original = forms.BooleanField(
        required=False,
        label="Keep original quality (don't compress)",
        help_text=(
            "Photos and scans are normally resized (max 2600 px) and recompressed to save storage. "
            "Tick this for anything where the exact original file must be preserved."
        ),
    )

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

    def clean_file(self):
        file = self.cleaned_data["file"]

        hasher = hashlib.sha256()
        for chunk in file.chunks():
            hasher.update(chunk)
        content_hash = hasher.hexdigest()
        file.seek(0)  # reset so Django can still save the file normally

        existing = Document.objects.filter(content_hash=content_hash).first()
        if existing:
            raise forms.ValidationError(
                f"This exact file has already been uploaded as '{existing.title}' "
                f"on {existing.created_at:%Y-%m-%d}. Duplicate uploads aren't allowed — "
                "open the existing document instead, or upload a different file."
            )

        self.cleaned_data["content_hash"] = content_hash
        return file
