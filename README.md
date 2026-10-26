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

1. **Server-side backstop** — `SESSION_COOKIE_AGE` + the sliding-session middleware (`core/middleware.py::SlidingSessionMiddleware`)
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
| PDF export | Resolutions can now be exported as PDF (see below). **Finalized meeting minutes still have no PDF export** — only the encrypted `.docx` — so that half of this gap remains. |
| Email notifications | In-app only — no email backend wired up. |
| Object-level permissions | Confidential documents are department-scoped, not per-object (django-guardian is in requirements, not yet integrated). |
| Audit trail | Now wired into `Document`, `Meeting`, and `Resolution` (see below). **`WorkflowInstance` is not yet covered**, and only Resolution has a dedicated frontend history page — Document/Meeting history is visible in Django admin only. |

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

## Visual theme — sage pastel, light glassmorphism

Light glassmorphism system: white/translucent panels floating over a
soft, lightly-tinted backdrop (`#f5f7f6` base). Palette is **sage
pastel**: soft sage green (`#8FA680`, `BRAND_PRIMARY_COLOR`) with pastel
gold (`#D9B26A`, `BRAND_ACCENT_COLOR`) as the accent — shifted from an
earlier deep forest green.

**Why the ambient background blobs exist**: `backdrop-filter: blur()`
needs something with texture/color variation behind it to actually
blur — a flat single-color background gives the blur nothing to do, so
glass panels would just look like plain translucent boxes. The soft
blurred sage/gold shapes in `.bg-scene` exist specifically for that.

**A real accessibility bug this caught**: pure pastel sage is light by
definition, so white button text on it only reached a 2.65:1 contrast
ratio — badly failing WCAG AA's 4.5:1 minimum for normal text. Rather
than abandon the pastel look, added a **derived deep-sage token**
(`--brand-primary-deep: #5C7350`) used specifically where white text
sits on top (buttons). `--brand-primary` itself stays the true light
pastel for badges, borders, and other non-text-critical surfaces. Every
text/background pairing was checked against the actual WCAG contrast
formula before shipping — `--text-muted`, `--gold-deep`, and
`--danger-deep` were each adjusted after failing their first pass
(final values: 4.80, 5.29, 5.67; white-on-button: 5.22 — all clear the
4.5 minimum).

An earlier round also fixed a related bug: several pale colors
(`#FFD9CB`, `#FF9C7A`, `#FFB6A0`) had been chosen specifically for
readability against the original *dark* theme and were nearly invisible
on light backgrounds — replaced with `var(--danger-deep)`.

## Login security — show password, MFA, password policy

### Show/hide password
Every `<input type="password">` on every page gets an eye toggle
automatically (one global script in `base.html` — login, user creation,
anywhere else a password field appears), rather than per-form changes.

### Multi-factor authentication (WebAuthn: Face ID / Windows Hello / fingerprint / security key)
Users can register a biometric or hardware security key from the
**Security (MFA)** link in the nav menu (`/mfa/setup/`). Once any device
is registered, logging in becomes two steps: username+password, then a
device prompt. **Your biometric data never leaves your device** — the
server stores only a public key and a signature counter (replay
protection), never a face or fingerprint.

How the login flow works (`accounts/views.py::BrandedLoginView.form_valid`):
after the password check passes, if the account has any registered
device, Django's `login()` is **deliberately not called yet** — the user
id is parked in the session as `mfa_pending_user_id` and the browser is
sent to `/mfa/verify/`. Real `login()` only happens in
`mfa.views.mfa_authenticate_complete`, after the device's signature
verifies. The verify views therefore can't use `@login_required` (no
authenticated session exists yet) — they check that session key
instead, which is only ever set after the first factor passed.

**Interaction with the database switcher, and a bug this caught:**
mid-MFA the user isn't logged in, so `db_alias` isn't in their session
yet — only `mfa_pending_db_alias`. `DatabaseSwitchMiddleware` now prefers
that during the MFA step. Without it, the lookup `User(pk=<pending id>)`
would have run against the *default* database even if they chose
Archive — and could have resolved to a **different person** who happens
to share that primary key there.

**Hard requirements & caveats — read these:**
- **WebAuthn only works over `localhost` or genuine HTTPS.** This is a
  browser rule, not a setting here. Once deployed, set
  `WEBAUTHN_RP_ID` (bare domain, e.g. `ibeitbridge.example.org`) and
  `WEBAUTHN_ORIGIN` (the real `https://` URL) in `.env` — if they don't
  exactly match what the browser sees, every attempt fails.
- **Testing status** — see *MFA troubleshooting & self-test* below. The
  server side and `webauthn.js` have been exercised end-to-end with a
  software authenticator; the browser's own biometric prompt (Windows
  Hello / Face ID) has not been, and can't be, from a test script.
- **No account-recovery flow exists.** If someone loses their only
  registered device they can't pass the second step. Until a recovery
  process is built, an admin can remove a user's devices via Django
  admin (`/admin/` → Webauthn credentials) to unlock them. Register
  **at least two** devices for anyone important.

### MFA policy
`MFA_REQUIRED_FOR_STAFF` (default `True`): staff and superusers see a
persistent reminder banner until they enroll a device, and **Manage
Users** has an MFA column (Enrolled / Missing) so admins can follow up.
This is a deliberately **soft** policy, not a hard login block — a hard
block with no tested recovery path risks locking the people who run the
system out of it entirely. Moving to a hard requirement is a reasonable
next step once recovery exists.

### Password policy
Enforced by Django's `AUTH_PASSWORD_VALIDATORS` (min 8 characters, not
too similar to user details, not a common password, not all-numeric) —
now also *shown* on the Create User form so admins aren't guessing why
a password was rejected. Not yet implemented: password expiry/rotation,
password history (blocking reuse), and account lockout after repeated
failed logins — all common in government security policies, none built.

**Needs a migration and one new package:**
```bash
pip install webauthn
python manage.py makemigrations
python manage.py migrate
python manage.py migrate --database=archive
```

## Passkey login (Face / Fingerprint button) — and what the buttons can't do

The login page has a **"Sign in with Face / Fingerprint"** button, and
`/mfa/setup/` has two registration buttons: **built-in biometric** (this
device's Face ID / Touch ID / Windows Hello / Android fingerprint) and
**security key** (USB/NFC).

**What these buttons do NOT do — by design, not a limitation:** no web
page can read a face or a fingerprint. Browsers expose no camera-matching
or fingerprint-scanner API to sites. The button asks the *device* to run
its own check and report back only "verified" plus a cryptographic
signature. This also means **the site cannot choose face vs fingerprint**
— the device picks whichever biometric you've set up in its OS settings
(Windows Hello, Face ID, etc.). Nothing biometric is captured, sent, or
stored by this system, which is exactly why no biometric-data law
(consent, special-category storage rules) is triggered by it.

- **Passkey login is passwordless:** the device's biometric (user
  verification is *required*, not optional) replaces the password step —
  possession of the device + something you are. Accounts with a device
  registered can still use the normal password → device two-step.
- Built-in biometric devices are registered as *discoverable* (resident)
  credentials, which is what makes username-less sign-in possible; a
  registered device is labelled by kind in the Security page.
- The login button respects the **Database** dropdown above it — the
  credential lookup runs against the database you selected.
- Same HTTPS/localhost requirement and same "test it in a real browser"
  caveat as the rest of MFA (see below). Existing devices registered
  before this change are treated as built-in biometric devices.

## Performance & optimization notes

What was changed, and why (each was a specific, identifiable cost — no
benchmarks were run, so none of this is a measured speed-up):

| Change | Why |
|---|---|
| **Session no longer saved on every request** (`SESSION_SAVE_EVERY_REQUEST=False` + `SlidingSessionMiddleware`) | The notification bell polls every 20s per open tab; each poll was a DB write *and* silently kept the server-side session alive forever, defeating the idle timeout. Real activity still slides expiry; polling does neither. |
| **Polling pauses while the tab is hidden** | A backgrounded tab no longer hits the server 3×/minute. |
| **OCR runs in a background thread** (`OCR_ASYNC`) | The upload request used to block for the whole Gemini round-trip. Document page auto-refreshes while it runs. Carries the chosen database across to the thread (thread-local routing). Not a Celery substitute. |
| **Phrase learning batched, and only learns what the UI can use** | Was storing every 4–8 word window of every sentence with 1–2 queries *each* (thousands of queries per save). Suggestions only ever match from the start of a sentence, so it now stores sentence-initial phrases + the full sentence in ~3 queries. Matching is now case-sensitive when merging duplicates ("Whereas…" and "WHEREAS…" count separately). |
| **N+1 fixes** | Meetings list (attendee check ran 2 queries per meeting; chairperson per row) and Manage Users (MFA status per row) now use prefetch/annotate. |
| **Database indexes** | Notifications (recipient+read, recipient+date), Documents (department+confidential, OCR status), Meetings & Resolutions (date, status). Needs a migration. |
| **MFA enrollment flag cached in session** | The reminder banner queried the DB on every page for staff/superusers. |
| **Gzip for text responses only** (`SelectiveGZipMiddleware`) | HTML/CSS/JS/JSON compress well; already-compressed PDFs/images are skipped (Django's stock middleware would burn CPU on them and drop `Content-Length`). |
| **`DB_CONN_MAX_AGE`** | Off by default (right for SQLite/`runserver`); set to 60 on PostgreSQL to reuse connections. |
| **No-`backdrop-filter` fallback + `will-change` on blobs** | Blur effects are GPU-heavy on older office PCs; browsers without support now get solid panels. |
| WebAuthn JS moved to a cacheable `static/js/webauthn.js` | Was copy-pasted inline into three templates. |

**Deliberately not done:** self-hosting the Google Fonts (needs the font
files; two external requests on first load), WhiteNoise/hashed static
filenames (templates hardcode `/static/...` paths, so hashing would give
no cache-busting without a template refactor), Celery (needs Redis),
template-fragment/page caching (pages are per-user and permission-scoped,
so caching them is a correctness risk for little gain).

**Needs a migration** (new `kind` field on devices + the indexes above):
```bash
python manage.py makemigrations
python manage.py migrate
python manage.py migrate --database=archive
```

## File compression (on upload, and for the backlog)

New uploads are compressed automatically; `Document.original_size` records
what was uploaded and the document page shows the saving. The upload form
has a **"Keep original quality"** checkbox to opt out per file.

| File type | What happens | Default |
|---|---|---|
| **JPEG / PNG** (photos, camera scans) | Downscaled to max 2600 px on the long side (≈ A4 at 200 dpi — fine for reading and OCR), re-encoded in the **same format** (names/types never change). Kept only if ≥ 5% smaller. | **On** |
| **PDF** | Lossless pass only (content streams + duplicate objects). Signed, certified and encrypted PDFs are **never** touched. Usually saves little — scanned PDFs are already full of compressed images. | **Off** (`COMPRESS_PDFS`) |
| **Word / Excel / PowerPoint** | Not touched — already ZIP archives, re-compressing gains almost nothing. | — |

**Why PDFs are off by default:** rewriting a PDF — even losslessly —
invalidates any digital signature, and signed documents are exactly what
a records system holds. Turn it on only if you know your PDFs are
unsigned. Real PDF shrinking means downsampling embedded images
(Ghostscript/qpdf), which isn't bundled.

**Things to know before relying on it**
- **Image compression is lossy and the original isn't kept.** If any
  uploads must be preserved bit-for-bit (legal originals), tick *Keep
  original quality*, or set `COMPRESS_UPLOADS=False` globally.
- **EXIF is stripped** (after applying rotation so the image looks the
  same). That removes GPS coordinates from phone photos — good for
  privacy — but also the capture date/camera info.
- **`content_hash` is the hash of the file *as uploaded*** (its job is
  blocking duplicate uploads), so for a compressed file it no longer
  matches the bytes on disk. Re-uploading the same original is still
  caught as a duplicate.
- Compression never blocks an upload: any failure (unreadable image,
  decompression-bomb-sized dimensions, library missing) just stores the
  original.

**Backlog:** `python manage.py compress_documents` compresses images
already in the system. It is deliberately hard to run by accident —
`--dry-run` previews the saving; applying requires `--yes` (and a backup
of the `media/` folder first). It writes the new file, repoints the
record, *then* deletes the old file, so a failure never leaves a record
without a file. Options: `--include-pdfs`, `--database archive`.
Each change appears in the document's audit history.

```bash
python manage.py compress_documents --dry-run
python manage.py compress_documents --yes
```
Needs a migration (`original_size`): `makemigrations` + `migrate` (+ `--database=archive`).

## MFA troubleshooting & self-test

### Python / Django versions (this bit people)
| Python | Django that works |
|---|---|
| 3.12 | 5.0, 5.1, **5.2 LTS (recommended)** |
| 3.13 | 5.1, **5.2 LTS** |
| 3.14 | **5.2.8 or newer only** — Django 5.0 crashes the admin and the test client |

`requirements.txt` pins `Django>=5.2.8,<5.3`, and `manage.py check` /
`runserver` print warning `ibeitbridge.W001` on an unsupported pairing so
it can't fail silently again. Verified here on Python 3.14.4 with Django
5.0.14 (reproduced your exact error) and 5.2.18 (all passing). Upgrading
an existing environment: `pip install --upgrade -r requirements.txt`.

### Run the self-test first
```bash
python manage.py test mfa
```
13 tests drive the real views with a **software authenticator** (real P-256
keys, real CBOR/COSE, real signatures, CSRF enforced like a browser) on
*your* Python / Django / `webauthn` versions: enrolment, password→device
second factor, passkey sign-in, replayed/cloned authenticators, wrong
origin/challenge, duplicate registration, the Archive database. **Pass =
the server side is fine and any remaining problem is the browser, the
address, or the device. Fail = the failing test names the step.**

What was run, honestly: Django 5.0.14 + `webauthn` 3.0.1 + Python 3.12, plus
the real `static/js/webauthn.js` executed in Node against a live dev server
with a virtual authenticator (9 checks, no HTTP 500s). **Not** run: Python
3.14, a real browser, a real Windows Hello / Face ID / fingerprint prompt.

### Common errors
| What you see | Cause | Fix |
|---|---|---|
| "blocked … because of the web address" (`SecurityError`) | Opened via `127.0.0.1` / a LAN IP, or plain HTTP on a real domain | Use `http://localhost:PORT` or HTTPS. Browsers refuse IPs outright. |
| "Verification failed: Unexpected client data origin…" | `WEBAUTHN_ORIGIN` is set but differs from the address bar (often the port) | **Unset it in development** — the address is auto-detected when `DEBUG` is on. Set it exactly in production. |
| "cancelled, timed out, or not permitted" (`NotAllowedError`) | Prompt dismissed, or no Windows Hello / Face ID / fingerprint is set up | Set one up in the OS, or use *Register a security key* |
| "No passkey for this device in the selected database" | The device was registered under the other database | Pick the same **Database** you registered under |
| Red banner "MFA isn't set up on this database yet", or `no such table: mfa_webauthncredential` | `migrate` not run (usually `--database=archive`) | `makemigrations`, `migrate`, `migrate --database=archive` |
| `no such column: mfa_webauthncredential.kind` (or `original_size`) | Migrations generated before those fields existed | `makemigrations` again, then `migrate` on both databases |
| Safari shows no prompt on the verify page | Safari requires a tap for WebAuthn | Tap *Verify with Face / Fingerprint* |
| Lost the only device | No self-service recovery yet | An admin removes the user's devices in `/admin/` → Webauthn credentials (needs the Python/Django pairing below to be right, or `/admin/` itself crashes) |
| `AttributeError: 'super' object has no attribute 'dicts'` — in `manage.py test`, or on `/admin/` model pages | **Python 3.14 with Django < 5.2.8.** Django 5.0 doesn't support 3.14; it breaks the template engine's context copying | `pip install --upgrade "Django>=5.2.8,<5.3"`, or use Python 3.12/3.13. `manage.py check` now warns about this (`ibeitbridge.W001`) |

### Testing fingerprint / Face ID from a phone (it will NOT work over `http://192.168.x.x:8000`)
Fingerprint and Face ID live on phones, and phones are exactly where this
fails by default: a phone opening `http://192.168.1.130:8000` is **not a
secure context**, so the browser hides WebAuthn entirely (the page says the
browser doesn't support it), and an IP address can never be a WebAuthn site
ID anyway. Nothing in Django changes that. Options, easiest first:

1. **Use the PC itself** — `http://localhost:8000` in Chrome/Edge on the
   same machine. Windows Hello fingerprint/face works there with no setup.
2. **A temporary HTTPS tunnel for phone testing** (e.g. `cloudflared tunnel
   --url http://localhost:8000` or `ngrok http 8000`). It gives you a real
   `https://something.example` address. Then set, in `.env`, using the
   hostname the tunnel printed (no `https://` on the first one):
   ```
   WEBAUTHN_RP_ID=something.example
   WEBAUTHN_ORIGIN=https://something.example
   CSRF_TRUSTED_ORIGINS=https://something.example
   ```
   and restart. A passkey registered on one hostname only works on that
   hostname, so re-register after the address changes. *(Not testable from
   where this was written — it's the standard approach, not a verified one.)*
3. **Your real deployment** — a proper domain with an HTTPS certificate in
   front (Caddy / nginx), with the same three variables set to that domain.
   This is the long-term answer; the phone will then work like any site.

The **Troubleshooting** box on `/mfa/setup/` shows the address the browser
is on next to the address the server expects, and warns on a mismatch —
the single most common cause.

### Bugs this testing found and fixed
- **Archive login returned HTTP 400, and logout didn't end the session.**
  Django rotates the session key mid-request (while the chosen database is
  active) but saves it after the middleware cleared the choice. So the
  session row was created in `archive` and then updated in `default` →
  `SessionInterrupted`. On logout the delete hit the wrong database,
  leaving the real session row valid. **Fix:** `core/db_router.py` now
  always routes the `sessions` app to `default`. (Regression tests
  confirmed to fail against the old router.)
- **A missing MFA table made signing in impossible for everyone**, because
  login checks for devices after every correct password. A missing table
  provably means nobody enrolled, so that case now signs in normally with a
  logged error and a staff banner. Any *other* database error still fails
  closed — skipping MFA on a transient error would be worse.
- **Registering the same device twice returned a 500** (unique constraint);
  now a clean 400, including when a second account tries to claim it.
- **Address mismatches** were the most likely real-world failure and gave
  only an opaque browser error; see the troubleshooting box and the
  auto-detection in `DEBUG` (never from the `Host` header otherwise).
- `webauthn` is pinned `>=2.0,<4.0` (pip was resolving a major version
  newer than the code was written for; 3.x was verified to work).

## Database switcher (at login)

The login form has a "Database" choice — this selects a genuinely
**separate database connection** (its own tables, its own users,
everything), not a filter within one shared database like the
Resolutions year-switcher. Two aliases ship by default: `default`
(Production) and `archive` (Archive / Training) — add more in
`settings.py`'s `DATABASES` + `DATABASE_CHOICES` the same way.

**How the routing actually works** (the timing is the subtle part):
Django's login form calls `authenticate()` *during form validation*,
which happens before `form_valid()` ever runs — so the chosen database
has to be active **before** validation, not after, since the account
being logged into might only exist in one of the databases. See:
- `core/db_router.py` — a `DATABASE_ROUTERS` entry reading a
  thread-local alias
- `core/middleware.py::DatabaseSwitchMiddleware` — sets that
  thread-local from the session on every request after login
- `accounts/views.py::BrandedLoginView.post()` — sets it from the raw
  POST data *before* calling `super().post()`, then `form_valid()`
  persists the choice to the session

A **🗄️ badge** appears in the topbar whenever you're on a non-default
database, so it's never ambiguous which one you're in.

**Setup for a working second database** — `archive` needs its own
migrations run against it:
```bash
python manage.py migrate --database=archive
```
Both databases share the exact same schema — `archive` is a full
parallel copy of the structure, not a different set of tables.

## Audit trail (django-simple-history)

`Document`, `Meeting`, and `Resolution` track every change — who
changed it, when, and what — via `django-simple-history`. Previously
listed as "in requirements, unused"; now actually wired in:
`simple_history` in `INSTALLED_APPS`, `HistoryRequestMiddleware` in
`MIDDLEWARE` (captures `history_user` automatically from the request),
`HistoricalRecords()` on all three models, and `SimpleHistoryAdmin` on
their Django admin registrations (built-in history view at `/admin/`).

For the main app, Resolutions get a dedicated **"View Change History"**
page (`/board-meetings/resolutions/<id>/history/`) — a plain timeline
of every save, who did it, and the status at that point.

**Needs a migration** — `HistoricalRecords()` creates a new
`Historical<ModelName>` table per model:
```bash
python manage.py makemigrations
python manage.py migrate
```

## PDF export for Resolutions (WeasyPrint)

Resolutions can now be downloaded as an official PDF
(`/board-meetings/resolutions/<id>/pdf/`): title, full WHEREAS/
THEREFORE clauses, meeting/committee context, vote tally, status. This
is a plain download, not subject to the documents module's no-download
policy — that covers uploaded records; this is a generated export of
data already live in the system.

**Needs system libraries**, not just the Python package — WeasyPrint
depends on Pango/Cairo/GDK-PixBuf:
```bash
pip install weasyprint
# Linux: apt install libpango-1.0-0 libpangocairo-1.0-0 libgdk-pixbuf2.0-0
# macOS: brew install pango
# Windows: https://doc.courtbouillon.org/weasyprint/stable/first_steps.html#windows
```
If those aren't installed, the download button shows a clear error
message rather than a silent 500 (import wrapped in try/except).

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
