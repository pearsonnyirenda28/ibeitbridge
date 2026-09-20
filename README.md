# iBeitbridge — Municipal Smart Integrated Document Management System

A Django-based platform for **Beitbridge Municipality, Zimbabwe**, covering
document management with AI/OCR, workflow approvals, board meeting and
resolution tracking (including live meeting facilitation and in-system
video conferencing), departmental administration, and notifications.

## First-time setup — clean install

Migrations get regenerated fresh here rather than tracked incrementally,
since the schema has changed a lot during development. Always start clean:

```bash
python -m venv venv
source venv/bin/activate        # Windows: venv\Scripts\activate
pip install -r requirements.txt

cp .env.example .env             # then edit in your GOOGLE_AI_API_KEY, etc.

# If db.sqlite3 or any migrations/ files already exist from a previous
# attempt, delete them first so nothing conflicts:
#   rm db.sqlite3
#   find . -path "*/migrations/*.py" ! -name "__init__.py" -delete

python manage.py makemigrations
python manage.py migrate
python manage.py seed_demo_data   # departments, roles, committees, a sample meeting + resolution
python manage.py createsuperuser
python manage.py runserver
```

Visit `http://127.0.0.1:8000/` for the app, `/admin/` for Django's own
back-office (superusers only for edits — see "Permissions model" below).

**Going forward:** any time you pull an update to this codebase, just run
`python manage.py makemigrations && python manage.py migrate` — no need to
name individual apps, Django scans everything at once.

## What's actually in the system right now

| Area | What it does |
|---|---|
| **Accounts** | Custom User model, Roles (Town Clerk, Councillor, Department Head, etc.), department scoping |
| **Documents** | Upload, AI/OCR extraction + summary (Gemini), duplicate detection (content hash), **view-only, in-browser preview for PDFs/images — never editable, never downloadable** |
| **Workflows** | Multi-step approval chains with role-gated approve/reject, full audit trail |
| **Board Meetings** | Scheduling, agenda, resolutions (WHEREAS/THEREFORE), council voting, Ministry-approval routing, **live "Run This Meeting" mode** (attendance, agenda progression, live notes), **in-system video calls** |
| **Notifications** | In-app, triggered by workflow step transitions, with unread badge in nav |
| **Admin Console** | Superuser-only frontend CRUD for Departments, Roles, Committees, Document Categories, Workflow Templates/Steps, Agenda Items, Resolutions, Votes, Meetings, Meeting Attendance — no need for Django's `/admin/` for day-to-day config |
| **Manage Users** | Superuser-only frontend for creating/editing/deleting accounts, assigning departments & roles |
| **System Overview** | Superuser-only dashboard of counts across every module |

## Predictive text — "remembers" phrases, suggests completions

As people write resolution WHEREAS/THEREFORE clauses and live meeting
notes, the system learns commonly-used phrases (`core/services.py::
learn_from_text`, called after saving those fields) and suggests
completions as chips below the textarea while typing elsewhere
(`core/services.py::suggest_completions`, polled via `/predict-text/`).

**Design choices worth knowing:**
- **Shared system-wide vocabulary, not a per-user profile.** The goal is
  consistent official phrasing across different minute-takers over time
  ("WHEREAS the Council has resolved...", "THEREFORE BE IT RESOLVED
  that..."), not a personal autocomplete history.
- **Suggestion chips below the textarea, not inline ghost-text.** Precise
  ghost-text overlay inside a `<textarea>` needs pixel-perfect caret
  position calculation via a hidden mirror element matching font/padding
  exactly — fragile across browsers/fonts/zoom levels. Chips are far more
  robust for the same practical benefit: click a chip (or it's just
  there to glance at) to complete the current line.
- **4–8 word sliding-window phrases**, not single words — long enough to
  be a meaningful, useful completion; short single/double words would
  just surface "the", "of the" by raw frequency, which isn't useful.
- Wired into: Resolution WHEREAS/THEREFORE clauses (`resolution_form.html`),
  live meeting notes (`meeting_run.html`), and the formal minutes editor
  (`minutes_edit.html`) — all three free-text fields in the system.
- Learned phrases are visible/prunable by superusers via **Admin
  Console → Predictive Text Memory**, in case something junky gets
  learned (e.g. from a typo-heavy note) and should be removed.

## Session timeout

Auto-logout after 30 minutes of real inactivity by default
(`SESSION_TIMEOUT_SECONDS` in `.env`). Two layers, working together:

1. **Server-side backstop** — `SESSION_COOKIE_AGE` + `SESSION_SAVE_EVERY_REQUEST=True`
   in `settings.py`. Still works with JavaScript disabled, just less precise.
2. **Client-side real inactivity detection** (`templates/base.html`) — tracks
   actual mouse/keyboard/touch/scroll events, not just "did any HTTP request
   happen." This distinction matters specifically because the notification
   bell polls the server every 20 seconds in the background — if session
   refresh were tied to any request, a forgotten-but-open tab would never
   time out. The client-side timer is what actually enforces "logged out
   after N minutes of no one touching the keyboard."

A warning modal appears 60 seconds before logout with a live countdown and
a **"Stay Signed In"** button. Letting it expire (or clicking **"Log Out
Now"**) logs out immediately and redirects to `/accounts/login/?expired=1`,
which shows a clear "you were signed out for inactivity" message rather
than a bare login form.

## Permissions model

- **Any logged-in user**: browse non-confidential documents (+ their own department's), view workflows/meetings/resolutions, upload documents, start workflows
- **Department Head** (`is_department_head=True`): can mark documents confidential
- **Chairperson or staff**: can run a meeting (attendance, agenda progression, live notes), start/close a session
- **Role holders** (e.g. "Department Head", "Town Clerk"): can approve/reject the workflow step requiring that role
- **Staff** (`is_staff=True`): see everything regardless of department/confidentiality; can view (not edit/delete) documents in Django admin
- **Superuser only**: Manage Users, Admin Console, System Overview, edit/delete anything in Django admin

## AI / OCR — Google AI Studio (Gemini)

1. Get a key: https://aistudio.google.com/apikey
2. **Use an auth key, not a legacy standard key** — Google already
   rejects unrestricted standard keys, and will reject **all** standard
   keys starting September 2026. All new keys created in AI Studio are
   auth keys by default, so this is usually automatic if the key is
   recent — double-check the "Key Type" column on the API Keys page.
3. Add to `.env`: `GOOGLE_AI_API_KEY=your-key-here`
4. `pip install google-genai` (the current SDK — the older
   `google-generativeai` package and its `generate_content()` calls are
   superseded by this)
5. Default model is `gemini-3.5-flash` (set via `GOOGLE_AI_MODEL` in
   `.env`) — **check https://ai.google.dev/gemini-api/docs/models
   periodically**; Google has changed the recommended model more than
   once already (gemini-2.0-flash was deprecated and shut down June 1,
   2026).

OCR runs synchronously on upload right now (see "Known limitations" below).
Failures are logged via Python's `logging` module (visible in your
`runserver` console) and the actual error message is stored on
`OCRResult.error` and shown on the document's page — so a failure is
always diagnosable, not a silent dead end.

## Documents — view-only, no downloads, ever

This is enforced at multiple levels, not just a UI convention:
- No edit form exists anywhere in the app for documents. Django admin
  allows staff to **view** a document's record but only **superusers**
  can change/delete it.
- The raw `/media/` file path is never linked anywhere in the app — every
  file access goes through a permission-checked view
  (`documents:view_file`) that re-validates visibility on every request.
- **PDFs, images, and plain text** preview inline in the browser.
- **Word/Excel/PowerPoint files are never served for preview at all** —
  browsers have no native renderer for these regardless of HTTP headers,
  so rather than let the browser silently fall back to downloading, the
  page shows the AI-extracted text instead.
- Re-uploading the exact same file content (by SHA-256 hash, not just
  filename) is blocked with a message pointing to the original.

**Honest limit:** no browser-based system can stop someone from using
their own browser's "Save Page As" once pixels reach the screen. This
removes every download affordance the app itself provides and blocks
direct file-URL access — that's the real ceiling for any web app.

## Video conferencing — Jitsi Meet

Meetings can enable **"Is virtual"** (Admin Console → Meetings, or at
creation), which:
- Generates a per-meeting passcode automatically, locking the video room
- Restricts who can join via an optional attendee list (leave attendees
  empty to allow any logged-in user; set specific attendees to restrict)
- Embeds a real video/audio/screen-share call directly in the page — no
  external app, no Zoom/Meet account needed

**Important:** this defaults to `meet.jit.si`, Jitsi's free public test
server. Per Jitsi's own documentation, it is **explicitly not intended
for production use** — no uptime guarantee, shared capacity. The server
address is a single setting (`JITSI_DOMAIN` in `.env`) specifically so
moving to a self-hosted Jitsi instance or Jitsi as a Service (JaaS,
8x8.vc) later is a one-line change, not a rebuild.

### Recording (chairperson / co-chairs only)

**Honest limitation, stated plainly:** this system has no server-side
recording storage of its own. Jitsi's public test server routes
recordings to the recording user's **own Dropbox account** via its own
OAuth prompt — iBeitbridge has no control over where the file ends up in
that flow, and can't pull it back into the system automatically. For
recordings that land inside iBeitbridge itself, the video server needs
to be **self-hosted with Jibri** (Jitsi's recording component) — a
separate infrastructure project, not something this codebase alone
provides.

What *is* built: role-gated Start/Stop Recording buttons
(`meeting_join.html`), visible only to the chairperson, any designated
co-chair/vice-chair (`Meeting.co_chairs`), or staff — wired to Jitsi's
actual `startRecording`/`stopRecording` API commands, with the Dropbox
caveat stated directly in the UI, not just buried in this README.

### Minutes — dedicated editor + encrypted export

- **`Meeting.minute_taker`** — a specific person assigned to write the
  formal minutes, separate from who's chairing.
- **`/board-meetings/<id>/minutes/`** — a structured editor (pre-filled
  from the live session notes if any exist) restricted to the
  chair/co-chairs/minute-taker. A `minutes_finalized` flag marks a
  record as done.
- **`/board-meetings/<id>/minutes/export/`** — generates the minutes as
  a real `.docx` (via `python-docx` — title, meta table, attendance,
  agenda, resolutions, and the minutes body) and wraps it in a
  **genuinely AES-256 encrypted zip** (`pyzipper`) using a password you
  choose at export time. The password isn't stored anywhere — it's your
  responsibility to share it separately with whoever needs to open the
  file.

**Why a zip wrapper instead of a "native" password-protected .docx**:
Word's own encryption (MS-OFFCRYPTO's Agile Encryption) is a fairly
involved proprietary format that no well-maintained pure-Python library
reliably implements for *writing*. Wrapping the plain `.docx` in an
AES-256 encrypted zip is the standard, honest way to deliver a file
that's actually encrypted — openable with 7-Zip/WinZip/any OS's native
zip support, at the cost of an extra "extract with password, then open
the .docx" step versus Word prompting for a password directly. Python's
*built-in* `zipfile` module was deliberately not used for this — its
zip encryption (ZipCrypto) is legacy and trivially breakable; `pyzipper`
implements real AES-256.

### Join links expire on the meeting's calendar day — hard cutoff

`Meeting.is_joinable` enforces this independent of the `status` field:
once the meeting's scheduled date has passed (compared in the project's
local timezone, `Africa/Harare` — not naive UTC, which could be off by a
day near midnight), joining is refused **even if nobody remembered to
mark the session "closed."** This is checked consistently in three
places: the `meeting_join` view itself (the real enforcement — nothing
bypasses this), the quick-join button on the meetings list, and the
Join button on the meeting detail page. The messaging also now
distinguishes "this meeting's date has passed" from "you're not on the
attendee list," rather than always blaming the latter.

### Actions dropdown (desktop)

The meeting detail page had accumulated five separate buttons over
several rounds of additions (Add to Calendar, Run This Meeting, Copy
Join Link, Start/Close Session, Join). Consolidated the secondary ones
into an **Actions ▾** dropdown, keeping only **Join Video Meeting**
(when available) as the one prominent, un-hidden primary action —
consistent with the same reasoning as the sidebar-over-hamburger
decision: don't hide the *one* thing people actually need to find
immediately, but it's fine to tuck less-frequent actions behind a click.

The same visual pattern (reusing the notification dropdown's CSS,
`.notif-dropdown`/`.notif-item`, for consistency rather than inventing a
new style) now also replaces the plain "Edit | Delete" text links with
a **⋮ kebab menu per row** on **Manage Users** and every generic **Admin
Console** list — cleaner, and scales better as more row actions get
added later without the row getting visually noisy.

One thing worth knowing if extending this pattern further: tables have
`overflow: hidden` globally (for the rounded-corner look), which would
clip a dropdown opening near the bottom of a table. Any table using
this row-actions dropdown needs `style="overflow:visible;"` on the
`<table>` tag itself — already applied on both pages above; add it to
any new one too.

### Full virtual meeting UX

- **Quick-join from the meetings list** — a 🔴 Live badge and one-click
  Join button appear directly on `/board-meetings/` for any in-session
  meeting you're authorized for, no need to open the detail page first.
- **Waiting-room messaging** — if the meeting hasn't started yet
  (`status = scheduled`), the detail page tells you so but still lets
  you join early to test camera/mic via Jitsi's pre-join screen.
- **Can't join a meeting that's ended** — once a session is closed,
  `meeting_join` refuses and redirects with a clear message, rather than
  dropping you into a stale/empty room.
- **Auto-redirect on hangup** — Jitsi's `readyToClose` event sends you
  back to the meeting page automatically when you leave the call,
  instead of leaving a dead iframe on screen.
- **Copy Join Link** and **Add to Calendar** (`.ics` download, includes
  the join URL in the description) on the meeting detail page.
- **Deep-linked notifications** — the "meeting started" alert links
  straight to the video call for virtual meetings, not just the detail
  page, cutting the click count from notification to being in the room.
- Camera/microphone permission and the mute/camera/screen-share/chat/
  participant controls are all Jitsi's own built-in UI — nothing custom
  needed there, and deliberately not duplicated.
- The join page only shows a custom error panel for genuine failures
  (script didn't load, API couldn't construct) — it no longer hides the
  whole call on Jitsi's generic `errorOccurred` event, which fires for
  many non-fatal blips and was too aggressive.

## Board Meeting & Resolution design notes

- **Committees** (Finance, Health & Housing, Environmental Management)
  can review a resolution before full council — `committee_review` status.
- **Resolution types** (`simple`, `concurrent`, `joint`, `administrative`)
  reflect that Simple/Concurrent resolutions carry no force of law, while
  Joint/Administrative ones may need Town Clerk execution.
- **Ministry oversight**: flip `requires_ministry_approval=True` on
  budget/major resolutions to route them through
  `pending_ministry_approval → ministry_approved/rescinded` after the
  council vote passes, reflecting the Ministry of Local Government's
  power to rescind resolutions and approve budgets.
- **Sponsor is optional** — a resolution can exist unsponsored until a
  councillor or the Town Clerk formally claims it.
- **Numbering is automatic and resets yearly** — `RES-<year>-<sequence>`
  is assigned on save if left blank, and since the prefix contains the
  year, the sequence naturally restarts at 001 each new calendar year
  with no manual reset needed. Superusers can still override a number
  manually via the Admin Console if a correction is ever needed.
- **Year switcher** at `/board-meetings/resolutions/` — a dropdown/link
  row filtering resolutions to a specific calendar year, built from
  whatever years actually have data (not a hardcoded list). This is
  intentionally a filter within one database, not separate physical
  databases per year — splitting a relational system like this across
  databases would break foreign keys between Resolutions, Meetings,
  Departments, and Users, and make cross-year reporting impossible.
- Consider `django-fsm` or `django-viewflow` if you want hard guarantees
  a resolution can't skip a status — right now any status can be set
  directly via Admin Console/Django admin.

## Known limitations (being upfront about what's not production-ready)

| Area | Status |
|---|---|
| AI/OCR | Runs synchronously on upload (blocks the request briefly). Move to Celery + Redis before high-volume use — settings are commented out and ready in `settings.py`. |
| Video calls | Public Jitsi test server by default — swap `JITSI_DOMAIN` for a self-hosted/JaaS instance for real reliability. |
| PDF export | Resolutions/minutes have no PDF generation yet (WeasyPrint is in `requirements.txt`, unused so far). |
| Email notifications | In-app only — no email backend wired up. |
| Object-level permissions | Confidential documents are department-scoped, not per-object (django-guardian is in requirements, not yet integrated). |
| Audit trail | django-simple-history is in requirements but not yet added to models — add `HistoricalRecords()` to Resolution/Document/WorkflowInstance for a full change log. |

## Navigation — "Menu ▾" dropdown next to the logo

**History worth knowing, since this went through two iterations:**
first a horizontal top nav (got crowded — 6 items + notifications + 3
superuser-only links + logout, all in one row), then a persistent left
sidebar (fixed the crowding, but with only ~6 links it left a lot of
visually empty vertical space below the nav on most screens, which read
as unfinished rather than clean). Settled on: a single **"Menu ▾"**
dropdown button right next to the logo, containing all primary nav
links, with superuser-only links grouped under an "Administration"
label inside the same dropdown.

This keeps the "don't clutter the header with many separate links"
benefit of the sidebar approach, without the empty-space problem — and
it's genuinely simpler: no separate off-canvas/hamburger handling needed
for mobile, since the dropdown open/close interaction (reusing the same
CSS/JS as the notification bell) already works at any screen width.

- Active-page highlighting inside the dropdown (based on the current URL)
- Guest pages (login, landing) keep the simpler brand-only header, no
  menu to show before logging in

## Mobile-friendly

No separate mobile app or codebase — the same Django templates adapt via
CSS:
- **Every table site-wide scrolls horizontally on narrow screens** rather
  than squeezing columns unreadably — one CSS rule, no per-template
  wrapper divs needed (`static/css/base.css`)
- Header rows (title + action button) wrap onto two lines instead of
  overflowing when both don't fit on one line
- Comfortable tap targets (~44px) on buttons/inputs under 640px, and
  form inputs sized to prevent iOS Safari's auto-zoom-on-focus quirk
- The notification dropdown, video call embed, and PWA install/icons all
  already scale to phone-sized viewports (`vh`/`vw`-based sizing, no
  fixed pixel widths)

Test via any browser's device toolbar (F12 → toggle device toolbar in
Chrome/Firefox) — no separate mobile build step required.

## Notifications — bell dropdown, sound, browser push

### What actually triggers a notification

| Event | Who gets notified | Where it's wired |
|---|---|---|
| Document uploaded | Department head (if set, and not the uploader) | `documents/views.py::document_upload` |
| Workflow step needs action | Whoever holds the required role for that step | `workflows/views.py` |
| Workflow approved/rejected | The document's uploader | `workflows/views.py` |
| Meeting scheduled | Meeting's attendee list (or all councillors if none set) | `board_meetings/views.py::meeting_create` |
| Meeting session starts | Same roster as above | `board_meetings/views.py::meeting_set_status` |
| Resolution drafted | Committee chair + department head | `board_meetings/views.py::resolution_create` |
| **Resolution status changes** (committee review, full council vote, **passed**, **rejected**, pending/approved by Ministry) | Meeting attendees + sponsor | `board_meetings/signals.py` — a `post_save` signal, not a view |
| New user account created | The new user (waiting on first login) | `accounts/views.py::user_create` |

**Why the resolution status one is a signal, not a view call:** a
resolution's status can change from the `resolution_create` view, the
Admin Console's generic edit form, or Django admin directly. Putting the
notification logic in a `pre_save`/`post_save` signal on the `Resolution`
model (`board_meetings/signals.py`) means it fires no matter which path
made the change — there's exactly one place this logic lives, so a
future view can't accidentally forget to call it.

### What's not covered (being upfront)

This isn't literally every possible event — some genuinely aren't worth
alerting on (marking individual attendance, saving live meeting notes,
each vote cast individually) since that would just create notification
noise. If there's a specific event missing that matters to you, it's a
small addition to `notifications/services.py::notify()` /
`notify_many()` wherever that event is handled.

### Delivery mechanism

The nav bell polls `/notifications/unread.json` every ~20 seconds and:
- Updates the unread badge live
- Plays a short synthesized "ding" (Web Audio API — no audio file to
  host) when a genuinely new notification arrives since the last poll
- Shows a real OS-level browser notification if permission was granted
  (click "Enable alerts" in the dropdown — this is a real user gesture,
  not requested automatically on page load, which browsers increasingly
  block/penalize anyway)
- Clicking an item marks it read via a small JSON endpoint and follows
  its link, without a full page reload

## Browser permissions — camera, microphone, location

Each is tied to a real feature and requested only on explicit user
action, never bundled together or requested on page load:

- **Notifications**: the "Enable alerts" button in the bell dropdown.
- **Camera**: the "Scan a paper document with camera" button on the
  document upload page — captures a photo via `getUserMedia`, converts
  it to a JPEG, and attaches it to the upload form as if it were a
  regular file (still runs through the same AI/OCR + duplicate-detection
  pipeline as any other upload). This is functionally the same idea as
  Google Lens (camera + AI vision reading text) — there's no public
  "Google Lens API" for third-party apps to embed, so this is built on
  the Gemini multimodal API instead, which is arguably a better fit
  anyway since it's tuned for document text extraction, not general
  object recognition.
- **Camera + microphone for meetings**: handled entirely by Jitsi's own
  pre-join screen (`prejoinPageEnabled: true` in `meeting_join.html`) —
  already working, not duplicated with custom code.
- **Location**: optional, only prompted when a chairperson clicks "Mark
  Present" during a live meeting (`meeting_run.html`) — captures GPS
  coordinates as an optional proof-of-presence stamp on
  `MeetingAttendance`. Denying it still records attendance normally,
  just without coordinates.

Requesting permissions without a concrete feature behind them is both
bad practice and something browsers actively flag/block — every prompt
here is a direct result of the user clicking something that obviously
needs that permission.

## Progressive Web App

iBeitbridge is installable as a PWA (Add to Home Screen / desktop install
via the browser's install icon). What that gets you:
- App icon, standalone window (no browser chrome), splash screen
- A basic offline fallback page if the network drops mid-navigation

**Deliberately not cached: any actual data.** Documents, meetings,
resolutions, and notifications are never cached by the service worker —
only the static shell (CSS, logo, manifest). Serving stale municipal
records offline would be worse than no offline support at all, and this
is an authenticated system where cached HTML risks leaking between users
on a shared device. If the network is down, you get a clear "you're
offline" page, not stale/wrong data pretending to be current.

Relevant files: `core/views.py` (`web_manifest`, `service_worker`,
`offline_page`), served at `/manifest.json` and `/sw.js` (root-level, not
under `/static/`, so the service worker's scope covers the whole site).
Icons are pre-generated from the crest at `static/img/icon-*.png` — if
you replace the logo, regenerate these (see the icon generation snippet
in project history, or just create new 192/512/512-maskable/180 PNGs).

## Visual theme — light glassmorphism

Switched from the original dark green/gold glass theme to a **light**
glassmorphism system: white/translucent panels floating over a soft,
lightly-tinted backdrop (`#f5f7f6` base), deep forest green
(`#1F4924`, `BRAND_PRIMARY_COLOR`) as the primary accent instead of the
previous darker green, with gold (`#F2A900`, unchanged) as the secondary
accent.

**Why the ambient background blobs stayed** (just re-tuned light instead
of dark): `backdrop-filter: blur()` needs something with texture/color
variation behind it to actually blur — a flat single-color background
gives the blur nothing to do, so the glass panels would just look like
plain translucent boxes. The soft blurred color shapes in `.bg-scene`
exist specifically so the glassmorphism effect has something to blur.

**A real bug this surfaced and fixed**: several pale/pastel colors
(`#FFD9CB`, `#FF9C7A`, `#FFB6A0`) had been used as text colors
specifically because they were readable against the old *dark*
backgrounds — pale pink-orange text on a light background has almost no
contrast and would have been nearly invisible. Replaced all of these
with `var(--danger-deep)`, a properly dark red suited to light
backgrounds. Also swept every template for any other hardcoded hex
colors — none remained after the fix.

## Rebranding

Everything brand-related lives in `ibeitbridge/settings.py`:
`BRAND_NAME`, `BRAND_SHORT_NAME`, `BRAND_COUNCIL`, `BRAND_PRIMARY_COLOR`,
`BRAND_ACCENT_COLOR` — propagated everywhere via
`core/context_processors.py`. Swap `static/img/logo.png` for a different
crest and it updates in the topbar, login page, and landing page.

**If you change `BRAND_PRIMARY_COLOR`**, also regenerate the PWA icons
(`static/img/icon-*.png`) — they're pre-rendered with the brand color as
a solid background fill, not generated dynamically, so they'll go stale
otherwise. Quick regen: reuse the PIL snippet in project history (search
for "Regenerate PWA icons"), or generate fresh ones with any tool at
192×192, 512×512, a 512×512 maskable variant (60% content, more padding
for Android's adaptive icon safe zone), and 180×180 for Apple.
