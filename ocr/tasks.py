"""
OCR / document-intelligence pipeline — powered by the Gemini Interactions
API via the `google-genai` SDK (the current recommended package — the
older `google-generativeai` package and its `generate_content()` style
calls are superseded by this).

Setup:
    1. Get an API key at https://aistudio.google.com/apikey
       IMPORTANT: make sure it's an "auth key", not a legacy "standard
       key" — Google is rejecting unrestricted standard keys already,
       and will reject ALL standard keys starting September 2026. All
       new keys created in AI Studio are auth keys by default.
    2. Add it to your .env file: GOOGLE_AI_API_KEY=your-key-here
    3. pip install google-genai

In production, wire process_document_ocr() up as a Celery task so uploads
aren't blocked waiting on the API response:

    from celery import shared_task

    @shared_task
    def process_document_ocr_task(document_id):
        from documents.models import Document
        process_document_ocr(Document.objects.get(pk=document_id))
"""

import logging
import mimetypes
from django.conf import settings
from .models import OCRResult

logger = logging.getLogger(__name__)


def process_document_ocr(document):
    """Extracts text (and an optional short summary) from a Document's file
    using the Gemini Interactions API, and stores the result on OCRResult."""

    document.ocr_status = "processing"
    document.save(update_fields=["ocr_status"])

    try:
        extracted_text, summary = _run_gemini_ocr(document)
        OCRResult.objects.update_or_create(
            document=document,
            defaults={
                "extracted_text": extracted_text,
                "summary": summary,
                "engine_used": "google_ai_studio",
                "error": "",
            },
        )
        document.ocr_status = "completed"
    except Exception as exc:
        # Logged (visible in `runserver` output / server logs) AND stored
        # on OCRResult so the failure is always diagnosable on the
        # document's page, never a silent dead end.
        logger.exception("AI/OCR processing failed for document %s", document.pk)
        OCRResult.objects.update_or_create(
            document=document,
            defaults={"engine_used": "google_ai_studio", "error": str(exc)},
        )
        document.ocr_status = "failed"
    document.save(update_fields=["ocr_status"])


def _run_gemini_ocr(document):
    """Calls the Gemini Interactions API to extract text from the
    uploaded file and produce a short summary.

    Requires: pip install google-genai
    Requires: settings.GOOGLE_AI_API_KEY to be set (from .env), and it
    must be an auth key (see module docstring above).
    """
    if not settings.GOOGLE_AI_API_KEY:
        raise RuntimeError(
            "GOOGLE_AI_API_KEY is not set. Get a key from "
            "https://aistudio.google.com/apikey and add it to your .env file. "
            "Make sure it's an auth key, not a legacy standard key."
        )

    from google import genai

    client = genai.Client(api_key=settings.GOOGLE_AI_API_KEY)
    uploaded_file = client.files.upload(file=document.file.path)

    # Gemini's Interactions API distinguishes image input from general
    # document input — pick the right one based on the file's MIME type.
    content_type, _ = mimetypes.guess_type(document.file.name)
    input_type = "image" if content_type and content_type.startswith("image/") else "document"

    prompt = (
        "Extract all readable text from this document verbatim, preserving "
        "structure where possible. Then, on a new line starting with "
        "'SUMMARY:', give a 1-2 sentence summary of what the document is."
    )

    interaction = client.interactions.create(
        model=settings.GOOGLE_AI_MODEL,
        input=[
            {"type": "text", "text": prompt},
            {"type": input_type, "uri": uploaded_file.uri, "mime_type": uploaded_file.mime_type},
        ],
    )

    full_text = interaction.output_text or ""

    if "SUMMARY:" in full_text:
        extracted_text, summary = full_text.rsplit("SUMMARY:", 1)
    else:
        extracted_text, summary = full_text, ""

    return extracted_text.strip(), summary.strip()


def process_document_ocr_async(document_pk):
    """Run OCR in a background thread so the upload request returns at
    once instead of blocking on the Gemini round-trip.

    Two things that are easy to get wrong here:
      * The database switcher keeps the chosen database in a THREAD-LOCAL,
        which a new thread does not inherit -- without carrying it across,
        the job would read/write the *default* database even if the
        document lives in Archive.
      * Django DB connections are per-thread, so the worker must close its
        own when done or they leak.

    A thread is a stop-gap: a server restart mid-OCR loses that job (the
    document stays "processing"). Celery would fix that properly.
    """
    import threading
    from django.db import connections, transaction
    from core.db_router import get_current_db_alias, set_current_db_alias, clear_current_db_alias

    alias = get_current_db_alias()

    def _run():
        set_current_db_alias(alias)
        try:
            from documents.models import Document
            process_document_ocr(Document.objects.get(pk=document_pk))
        except Exception:
            logger.exception("Background OCR crashed for document %s", document_pk)
        finally:
            clear_current_db_alias()
            connections.close_all()

    transaction.on_commit(
        lambda: threading.Thread(target=_run, name=f"ocr-{document_pk}", daemon=True).start(),
        using=alias,
    )
