# iBeitbridge — Municipal Smart Integrated Document Management System

A Django-based, rebranded build of the SIDMS (Smart Integrated Document
Management System) concept, tailored for **Beitbridge Municipality,
Zimbabwe**.

Centralizes document management, AI-powered OCR/document intelligence
(Google AI Studio / Gemini), workflow approvals, board meeting / resolution
tracking, departmental administration, and in-app notifications into a
single platform.

## Rebranding this system

Everything brand-related lives in **one place**: `ibeitbridge/settings.py`

```python
BRAND_NAME = "iBeitbridge — Municipal Smart Integrated Document Management System"
BRAND_SHORT_NAME = "iBeitbridge"
BRAND_COUNCIL = "Beitbridge Municipality"
BRAND_PRIMARY_COLOR = "#0B5D3B"
BRAND_ACCENT_COLOR = "#F2A900"
```

Change these four lines (plus `static/img/logo.png` if you add a logo) and
the name/colors propagate everywhere via `core/context_processors.py`,
which injects them into every template automatically.

## Project structure

```
ibeitbridge/
├── ibeitbridge/        # project settings, urls, wsgi/asgi
├── core/                # shared base model, dashboard, branding, seed command
├── accounts/            # custom User model, Roles (User & Role Management)
├── departments/         # Department Management
├── documents/           # Document Management (upload, versioning, categorization)
├── ocr/                  # AI document intelligence — Google AI Studio (Gemini)
├── workflows/           # Workflow Management (templates, steps, approvals)
├── board_meetings/      # Meetings, Agenda, Resolutions, Votes, Committees
├── notifications/       # In-app notification system
├── templates/           # HTML templates (base.html has the branded shell)
├── static/               # CSS/images
└── requirements.txt
```

## Quick start (local/demo, SQLite)

```bash
python -m venv venv
source venv/bin/activate        # Windows: venv\Scripts\activate
pip install -r requirements.txt

cp .env.example .env             # edit as needed — add your Google AI Studio key

python manage.py makemigrations
python manage.py migrate
python manage.py seed_demo_data  # loads Beitbridge departments + roles
python manage.py createsuperuser
python manage.py runserver
```

Visit `http://127.0.0.1:8000/` for the app, `/admin/` for the admin
back-office (already re-branded via `admin.site.site_header` in
`ibeitbridge/urls.py`).

## AI / OCR — Google AI Studio (Gemini)

Document text extraction and summarization is powered by the **Gemini API
via a Google AI Studio API key** — no local OCR engine, no GPU, no system
dependencies.

1. Get a free key: https://aistudio.google.com/app/apikey
2. Add it to `.env`:
   ```
   GOOGLE_AI_API_KEY=your-key-here
   GOOGLE_AI_MODEL=gemini-2.0-flash
   ```
3. `pip install google-generativeai` (already in `requirements.txt`)

The pipeline lives in `ocr/tasks.py::process_document_ocr`. It uploads the
document file to the Gemini API, extracts the text verbatim, and asks for
a short 1–2 sentence summary in the same call. Results are stored on
`OCRResult` (`extracted_text`, `summary`, `confidence_score`).

Call it after a document upload, e.g. in a view or signal:

```python
from ocr.tasks import process_document_ocr
process_document_ocr(document)
```

In production, wrap this in a Celery task (see below) so the upload
request doesn't block on the API round-trip.

## Moving to production

1. **Switch to PostgreSQL** — set `DB_ENGINE=django.db.backends.postgresql`
   in `.env`. Needed for full-text search over extracted document text and
   JSONField metadata support.
2. **Enable Celery + Redis** — uncomment the `CELERY_*` settings in
   `settings.py`, run a Redis instance, and wrap `process_document_ocr()`
   and `notifications/services.py::notify()` as real Celery tasks so
   uploads and notifications don't block the request/response cycle.
3. **Rate limits & retries** — the Gemini API has rate limits on free-tier
   keys; add retry/backoff logic around `_run_gemini_ocr()` before
   processing high volumes of documents.
4. **Object-level permissions** — install `django-guardian` (already in
   `requirements.txt`) for any `Document` marked `is_confidential=True`,
   so confidential council documents are restricted beyond department-level
   checks.
5. **Document storage** — switch `DEFAULT_FILE_STORAGE` to
   `django-storages`' S3Boto3Storage (or MinIO) instead of local disk.
6. **Audit trail** — `django-simple-history` is included in requirements
   but not yet wired into models. Add `HistoricalRecords()` to
   `Resolution`, `Document`, and `WorkflowInstance` for a full audit log.

## Board Meeting & Resolution module — design notes

This module was built around Beitbridge's actual governance structure:

- **Committees** (Finance, Health & Housing, Environmental Management) can
  review a resolution before it reaches full council — see the
  `committee_review` status on `Resolution`.
- **Resolution types** (`simple`, `concurrent`, `joint`, `administrative`)
  reflect that Simple/Concurrent resolutions carry no force of law, while
  Joint/Administrative ones may require Town Clerk execution.
- **Ministry oversight**: the Ministry of Local Government and Public
  Works can rescind council resolutions and must approve budgets. Flip
  `requires_ministry_approval=True` on budget/major resolutions to route
  them through `pending_ministry_approval → ministry_approved/rescinded`
  after the full council vote passes.
- **Votes** are per-councillor, unique per resolution, tallied via the
  `Resolution.vote_tally` property.

Consider `django-fsm` or `django-viewflow` if you want hard guarantees
that a resolution can't skip a status (e.g. `draft` straight to `passed`)
— the current model allows any status to be set directly from the admin,
which is fine for a first build but worth locking down before production.

## What's a stub vs. production-ready

| Area | Status |
|---|---|
| Models, admin, basic views/templates | Functional |
| Auth (login/logout, custom User, roles) | Functional |
| AI/OCR (Google AI Studio / Gemini) | Functional — needs a valid `GOOGLE_AI_API_KEY` in `.env` |
| Async/Celery | Not wired up yet — settings commented out, calls run synchronously |
| Object-level permissions (confidential docs) | Placeholder only |
| PDF generation for resolutions/minutes | Not yet implemented (WeasyPrint in requirements, ready to use) |
| Email notifications | Not yet implemented (in-app only) |
| Frontend polish | Minimal CSS, functional but plain — swap in a proper design pass before demo/production |

This is a solid, correctly-modeled foundation you (or a dev team) can
build on — not a finished, deployment-ready product.
