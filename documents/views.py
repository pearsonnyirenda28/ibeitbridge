from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.shortcuts import render, redirect, get_object_or_404
from django.http import Http404
from .models import Document
from .forms import DocumentUploadForm


def _visible_to(user, document):
    """Same visibility rule used for the list view: staff see everything,
    everyone else sees non-confidential documents plus their own department's."""
    if user.is_staff:
        return True
    if not document.is_confidential:
        return True
    return document.department_id == getattr(user, "department_id", None)


@login_required
def document_list(request):
    qs = Document.objects.select_related("department", "category")
    if not request.user.is_staff:
        qs = qs.filter(is_confidential=False) | qs.filter(department=request.user.department)
    return render(request, "documents/list.html", {"documents": qs.distinct()})


@login_required
def document_detail(request, pk):
    """Read-only view — no edit or delete controls are exposed here.
    Editing a document happens only via Django admin, restricted to
    superusers (see documents/admin.py)."""
    document = get_object_or_404(Document, pk=pk)
    if not _visible_to(request.user, document):
        raise Http404("Document not found.")
    return render(request, "documents/detail.html", {"document": document})


@login_required
def document_upload(request):
    if request.method == "POST":
        form = DocumentUploadForm(request.POST, request.FILES, user=request.user)
        if form.is_valid():
            document = form.save(commit=False)
            document.created_by = request.user
            if not request.user.is_staff and request.user.department:
                document.department = request.user.department
            document.save()

            # Trigger AI/OCR extraction (Google AI Studio / Gemini). Runs
            # synchronously for now — see ocr/tasks.py and the README's
            # "Enable Celery + Redis" section to move this off-request.
            from ocr.tasks import process_document_ocr
            process_document_ocr(document)

            if document.ocr_status == "completed":
                messages.success(request, f"'{document.title}' uploaded and processed by AI/OCR.")
            elif document.ocr_status == "failed":
                messages.warning(
                    request,
                    f"'{document.title}' uploaded, but AI/OCR processing failed "
                    "(check GOOGLE_AI_API_KEY in .env). The file is saved regardless.",
                )
            return redirect("documents:list")
    else:
        form = DocumentUploadForm(user=request.user)
    return render(request, "documents/upload.html", {"form": form})
