import mimetypes
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.shortcuts import render, redirect, get_object_or_404
from django.http import Http404, FileResponse
from .models import Document
from .forms import DocumentUploadForm

# Only these types can actually render inside a browser tab/iframe without
# the browser falling back to "download it, I can't display this." Word,
# Excel, PowerPoint, and similar formats have NO in-browser renderer in any
# browser — no set of HTTP headers changes that. For those, we deliberately
# never serve the raw file at all (see document_view_file below), so there
# is no path that results in a download, ever.
PREVIEWABLE_PREFIXES = ("application/pdf", "image/", "text/")


def _is_previewable(document):
    if not document.file:
        return False
    content_type, _ = mimetypes.guess_type(document.file.name)
    return bool(content_type) and content_type.startswith(PREVIEWABLE_PREFIXES)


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
    from datetime import timedelta
    from django.utils import timezone
    # Auto-refresh while background OCR is running -- but only for a few
    # minutes after upload, so a job lost to a server restart (stuck on
    # "processing") doesn't make the page reload itself forever.
    ocr_in_progress = (
        document.ocr_status in ("pending", "processing")
        and timezone.now() - document.created_at < timedelta(minutes=5)
    )
    return render(request, "documents/detail.html", {
        "document": document, "is_previewable": _is_previewable(document),
        "ocr_in_progress": ocr_in_progress,
    })


@login_required
def document_view_file(request, pk):
    """Streams the file content for in-browser viewing only — and ONLY for
    file types a browser can actually render inline (PDF, images, plain
    text). Word/Excel/PowerPoint have no browser-native renderer, so for
    those this refuses to serve the raw bytes at all rather than letting
    the browser silently fall back to a download. That's the only way to
    make "no downloads, period" actually true rather than aspirational.

    This also never links to document.file.url anywhere in the app — that
    raw media URL bypasses every permission check below entirely (Django
    serves /media/ with no auth in DEBUG). Routing through this view means
    every file access re-checks visibility first.
    """
    document = get_object_or_404(Document, pk=pk)
    if not _visible_to(request.user, document):
        raise Http404("Document not found.")
    if not document.file:
        raise Http404("File not found.")
    if not _is_previewable(document):
        raise Http404("This file type can't be previewed in-browser.")

    filename = document.file.name.rsplit("/", 1)[-1]
    content_type, _ = mimetypes.guess_type(filename)
    response = FileResponse(
        document.file.open("rb"), filename=filename, as_attachment=False,
        content_type=content_type or "application/octet-stream",
    )
    # Belt-and-suspenders: explicitly force inline even if something
    # upstream (proxy, browser extension) tries to second-guess it.
    response["Content-Disposition"] = f'inline; filename="{filename}"'
    response["X-Content-Type-Options"] = "nosniff"
    return response


@login_required
def document_upload(request):
    if request.method == "POST":
        form = DocumentUploadForm(request.POST, request.FILES, user=request.user)
        if form.is_valid():
            document = form.save(commit=False)
            document.created_by = request.user
            document.content_hash = form.cleaned_data["content_hash"]
            if not request.user.is_staff and request.user.department:
                document.department = request.user.department

            # Compress BEFORE the file is written to storage. Failure to compress
            # never blocks an upload -- compress_upload returns None and the
            # original is stored as-is. The duplicate-detection hash was already
            # taken from the original bytes in the form's clean_file().
            from .compression import compress_upload
            original = form.cleaned_data["file"]
            if not form.cleaned_data.get("keep_original"):
                compressed, _ = compress_upload(original)
                if compressed is not None:
                    document.file = compressed
            document.original_size = original.size
            document.save()

            # Trigger AI/OCR extraction (Google AI Studio / Gemini). Runs
            # synchronously for now — see ocr/tasks.py and the README's
            # "Enable Celery + Redis" section to move this off-request.
            from django.conf import settings as dj_settings
            from ocr.tasks import process_document_ocr, process_document_ocr_async
            if getattr(dj_settings, "OCR_ASYNC", True):
                process_document_ocr_async(document.pk)   # returns immediately
            else:
                process_document_ocr(document)

            from notifications.services import notify
            head = document.department.head_of_department
            if head and head.id != request.user.id:
                notify(
                    head, category="document", title="New document uploaded",
                    message=f"'{document.title}' was uploaded to {document.department}.",
                    link=f"/documents/{document.pk}/",
                )

            if document.ocr_status == "completed":
                messages.success(request, f"'{document.title}' uploaded and processed by AI/OCR.")
            elif document.ocr_status in ("pending", "processing"):
                messages.success(
                    request,
                    f"'{document.title}' uploaded. AI/OCR is running in the background — "
                    "open the document in a few seconds to see the extracted text.",
                )
            elif document.ocr_status == "failed":
                messages.warning(
                    request,
                    f"'{document.title}' uploaded, but AI/OCR processing failed — "
                    "see the error details on the document page.",
                )
            return redirect("documents:list")
    else:
        form = DocumentUploadForm(user=request.user)
    return render(request, "documents/upload.html", {"form": form})
