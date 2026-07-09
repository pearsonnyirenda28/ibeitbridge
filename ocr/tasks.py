"""
OCR / document-intelligence pipeline — powered by the Google AI Studio
(Gemini) API.

Setup:
    1. Get a free API key at https://aistudio.google.com/app/apikey
    2. Add it to your .env file:  GOOGLE_AI_API_KEY=your-key-here
    3. pip install google-generativeai

In production, wire process_document_ocr() up as a Celery task so uploads
aren't blocked waiting on the API response:

    from celery import shared_task

    @shared_task
    def process_document_ocr_task(document_id):
        from documents.models import Document
        process_document_ocr(Document.objects.get(pk=document_id))
"""

from django.conf import settings
from .models import OCRResult


def process_document_ocr(document):
    """Extracts text (and an optional short summary) from a Document's file
    using the Gemini API, and stores the result on OCRResult."""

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
            },
        )
        document.ocr_status = "completed"
    except Exception:
        document.ocr_status = "failed"
    document.save(update_fields=["ocr_status"])


def _run_gemini_ocr(document):
    """Calls the Gemini API (via the Google AI Studio API key) to extract
    text from the uploaded file and produce a short summary.

    Requires: pip install google-generativeai
    Requires: settings.GOOGLE_AI_API_KEY to be set (from .env)
    """
    if not settings.GOOGLE_AI_API_KEY:
        raise RuntimeError(
            "GOOGLE_AI_API_KEY is not set. Get a key from "
            "https://aistudio.google.com/app/apikey and add it to your .env file."
        )

    import google.generativeai as genai

    genai.configure(api_key=settings.GOOGLE_AI_API_KEY)
    model = genai.GenerativeModel(settings.GOOGLE_AI_MODEL)

    uploaded_file = genai.upload_file(document.file.path)

    response = model.generate_content([
        uploaded_file,
        (
            "Extract all readable text from this document verbatim, preserving "
            "structure where possible. Then, on a new line starting with "
            "'SUMMARY:', give a 1-2 sentence summary of what the document is."
        ),
    ])

    full_text = response.text or ""

    if "SUMMARY:" in full_text:
        extracted_text, summary = full_text.rsplit("SUMMARY:", 1)
    else:
        extracted_text, summary = full_text, ""

    return extracted_text.strip(), summary.strip()
