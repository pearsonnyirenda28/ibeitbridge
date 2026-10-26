from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.shortcuts import render, redirect, get_object_or_404
from django.utils import timezone
from django.contrib.auth import get_user_model
from .models import Meeting, Resolution, AgendaItem, MeetingAttendance
from .forms import MeetingForm, ResolutionForm, MinutesForm, MinutesExportForm

User = get_user_model()


@login_required
def meeting_list(request):
    meetings = Meeting.objects.select_related("chairperson").prefetch_related("attendees")
    # Precomputed here (not in the template, which can't call methods with
    # arguments) so the list can show a quick-join button without a click
    # into the detail page first.
    rows = [
        {"meeting": m, "can_join": m.is_virtual and m.is_joinable and m.is_authorized(request.user)}
        for m in meetings
    ]
    return render(request, "board_meetings/list.html", {"rows": rows})


@login_required
def meeting_create(request):
    if request.method == "POST":
        form = MeetingForm(request.POST)
        if form.is_valid():
            meeting = form.save(commit=False)
            meeting.created_by = request.user
            meeting.save()
            form.save_m2m()  # persist the selected attendees (M2M needs an explicit save)

            from notifications.services import notify_many
            notify_many(
                _attendance_roster(meeting), category="board_meeting",
                title="New meeting scheduled",
                message=f"'{meeting.title}' is scheduled for {meeting.scheduled_date:%Y-%m-%d %H:%M}.",
                link=f"/board-meetings/{meeting.pk}/",
            )

            messages.success(request, f"Meeting '{meeting.title}' scheduled.")
            return redirect("board_meetings:list")
    else:
        form = MeetingForm()
    return render(request, "board_meetings/meeting_form.html", {"form": form})


@login_required
def meeting_detail(request, pk):
    meeting = get_object_or_404(Meeting, pk=pk)
    agenda_items = meeting.agenda_items.order_by("order")
    resolutions = meeting.resolutions.all()
    return render(request, "board_meetings/meeting_detail.html", {
        "meeting": meeting, "agenda_items": agenda_items, "resolutions": resolutions,
        "can_join": meeting.is_virtual and meeting.is_joinable and meeting.is_authorized(request.user),
        "can_manage": request.user.is_staff or request.user.id == meeting.chairperson_id,
        "can_edit_minutes": meeting.can_edit_minutes(request.user),
    })


@login_required
def meeting_set_status(request, pk, status):
    """Lets the chairperson or an admin start/end the session. Kept
    lightweight — full role-based locking can be tightened later."""
    meeting = get_object_or_404(Meeting, pk=pk)
    if status not in dict(Meeting.STATUS):
        return redirect("board_meetings:detail", pk=pk)
    if request.method == "POST":
        allowed = meeting.has_chair_privileges(request.user)
        if not allowed:
            messages.error(request, "Only the chairperson or an admin can change the meeting status.")
        else:
            meeting.status = status
            meeting.save(update_fields=["status"])
            if status == "in_session":
                from notifications.services import notify_many
                # Deep-link straight into the video call for virtual
                # meetings — one click from notification to being in the
                # room, instead of landing on the detail page first.
                link = f"/board-meetings/{meeting.pk}/join/" if meeting.is_virtual else f"/board-meetings/{meeting.pk}/"
                notify_many(
                    _attendance_roster(meeting), category="board_meeting",
                    title="Meeting has started",
                    message=f"'{meeting.title}' is now in session.{' Tap to join the video call.' if meeting.is_virtual else ''}",
                    link=link,
                )
            messages.success(request, f"Meeting marked as '{meeting.get_status_display()}'.")
    return redirect("board_meetings:detail", pk=pk)


@login_required
def meeting_join(request, pk):
    meeting = get_object_or_404(Meeting, pk=pk)
    if not meeting.is_virtual:
        messages.error(request, "This meeting doesn't have video conferencing enabled.")
        return redirect("board_meetings:detail", pk=pk)
    if not meeting.is_authorized(request.user):
        messages.error(request, "You haven't been invited to this meeting's video call.")
        return redirect("board_meetings:detail", pk=pk)
    if not meeting.is_joinable:
        messages.error(
            request,
            "This meeting's date has passed — the video call is no longer available, "
            "even if it was never explicitly closed.",
        )
        return redirect("board_meetings:detail", pk=pk)
    return render(request, "board_meetings/meeting_join.html", {
        "meeting": meeting,
        "can_record": meeting.has_chair_privileges(request.user),
    })


@login_required
def resolution_list(request):
    """Year switcher lives here: pick a year from the dropdown (or link)
    to filter resolutions to just that calendar year. Available years are
    derived from actual data, so this always reflects what's really there
    rather than a hardcoded range."""
    available_years = [
        d.year for d in Resolution.objects.dates("date_proposed", "year", order="DESC")
    ]
    selected_year = request.GET.get("year")

    qs = Resolution.objects.select_related("meeting", "committee", "department", "sponsor")
    if selected_year:
        qs = qs.filter(date_proposed__year=selected_year)

    return render(request, "board_meetings/resolution_list.html", {
        "resolutions": qs,
        "available_years": available_years,
        "selected_year": int(selected_year) if selected_year else None,
    })


@login_required
def resolution_create(request):
    if not (request.user.is_staff or request.user.is_council_member):
        messages.error(request, "Only councillors, the Town Clerk, or staff can draft resolutions.")
        return redirect("board_meetings:resolution_list")

    if request.method == "POST":
        form = ResolutionForm(request.POST)
        if form.is_valid():
            resolution = form.save(commit=False)
            resolution.status = "draft"
            resolution.sponsor = resolution.sponsor or request.user
            resolution.created_by = request.user
            resolution.save()  # number auto-assigned here, see Resolution.save()

            from core.services import learn_from_text
            learn_from_text(resolution.whereas_clauses)
            learn_from_text(resolution.therefore_clauses)

            from notifications.services import notify
            recipients = set()
            if resolution.committee and resolution.committee.chairperson:
                recipients.add(resolution.committee.chairperson)
            if resolution.department.head_of_department:
                recipients.add(resolution.department.head_of_department)
            recipients.discard(request.user)
            for person in recipients:
                notify(
                    person, category="board_meeting", title="New resolution drafted",
                    message=f"{resolution.number}: '{resolution.title}' has been drafted.",
                    link=f"/board-meetings/resolutions/{resolution.pk}/",
                )

            messages.success(request, f"Resolution {resolution.number} drafted.")
            return redirect("board_meetings:resolution_detail", pk=resolution.pk)
    else:
        form = ResolutionForm(initial={"sponsor": request.user, "date_proposed": timezone.now().date()})
    return render(request, "board_meetings/resolution_form.html", {"form": form})


@login_required
def resolution_detail(request, pk):
    resolution = get_object_or_404(Resolution, pk=pk)
    return render(request, "board_meetings/resolution_detail.html", {"resolution": resolution})


@login_required
def resolution_history(request, pk):
    """Read-only audit trail -- who changed what, and when. Powered by
    django-simple-history's automatic HistoricalRecords tracking (see
    Resolution.history in models.py); this view just renders it."""
    resolution = get_object_or_404(Resolution, pk=pk)
    history_records = resolution.history.all().order_by("-history_date")
    return render(request, "board_meetings/resolution_history.html", {
        "resolution": resolution, "history_records": history_records,
    })


@login_required
def resolution_pdf(request, pk):
    """Generates an official PDF of the resolution -- title, WHEREAS/
    THEREFORE clauses, meeting/committee context, vote tally, status.
    This is a plain download (not subject to the documents module's
    no-download policy, which applies to uploaded records, not
    generated official exports of data already in the system)."""
    resolution = get_object_or_404(Resolution, pk=pk)
    try:
        from weasyprint import HTML
    except ImportError:
        messages.error(
            request,
            "PDF export requires 'weasyprint' -- run: pip install weasyprint "
            "(also needs system libraries: see weasyprint.org/install)",
        )
        return redirect("board_meetings:resolution_detail", pk=pk)

    from django.template.loader import render_to_string
    html_string = render_to_string("board_meetings/resolution_pdf.html", {"resolution": resolution})

    from django.http import HttpResponse
    pdf_bytes = HTML(string=html_string).write_pdf()
    response = HttpResponse(pdf_bytes, content_type="application/pdf")
    filename = f"{resolution.number} - {resolution.title[:40]}.pdf"
    response["Content-Disposition"] = f'attachment; filename="{filename}"'
    return response


def _can_run(user, meeting):
    """Chairperson, co-chairs/vice-chair, or staff can actively control a
    meeting in progress — attendance, agenda progression, live notes."""
    return meeting.has_chair_privileges(user)


def _attendance_roster(meeting):
    """Who attendance gets tracked for: the meeting's explicit attendee
    list if one was set, otherwise every councillor by default (the
    normal audience for a council session)."""
    if meeting.attendees.exists():
        return meeting.attendees.all()
    return User.objects.filter(is_council_member=True)


@login_required
def meeting_run(request, pk):
    meeting = get_object_or_404(Meeting, pk=pk)
    if not _can_run(request.user, meeting):
        messages.error(request, "Only the chairperson or an admin can run this meeting.")
        return redirect("board_meetings:detail", pk=pk)

    roster = _attendance_roster(meeting)
    existing = {a.user_id: a for a in meeting.attendance_records.all()}
    attendance_rows = []
    for person in roster:
        record = existing.get(person.id)
        attendance_rows.append({
            "user": person,
            "present": record.present if record else False,
        })

    agenda_items = meeting.agenda_items.order_by("order")
    return render(request, "board_meetings/meeting_run.html", {
        "meeting": meeting,
        "attendance_rows": attendance_rows,
        "agenda_items": agenda_items,
        "present_count": sum(1 for r in attendance_rows if r["present"]),
        "total_count": len(attendance_rows),
    })


@login_required
def meeting_toggle_attendance(request, pk, user_id):
    meeting = get_object_or_404(Meeting, pk=pk)
    if not _can_run(request.user, meeting):
        messages.error(request, "Only the chairperson or an admin can take attendance.")
        return redirect("board_meetings:detail", pk=pk)
    if request.method == "POST":
        person = get_object_or_404(User, pk=user_id)
        record, _ = MeetingAttendance.objects.get_or_create(meeting=meeting, user=person)
        record.present = not record.present
        if record.present:
            record.checked_in_at = timezone.now()
            # Optional — only present if the browser's geolocation prompt
            # was shown (a real user gesture: clicking "Mark Present") and
            # granted. Silently absent otherwise, no error either way.
            lat = request.POST.get("latitude")
            lon = request.POST.get("longitude")
            record.check_in_latitude = float(lat) if lat else None
            record.check_in_longitude = float(lon) if lon else None
        else:
            record.checked_in_at = None
            record.check_in_latitude = None
            record.check_in_longitude = None
        record.save(update_fields=["present", "checked_in_at", "check_in_latitude", "check_in_longitude"])
    return redirect("board_meetings:run", pk=pk)


@login_required
def meeting_set_agenda_status(request, pk, item_id, status):
    meeting = get_object_or_404(Meeting, pk=pk)
    if not _can_run(request.user, meeting):
        messages.error(request, "Only the chairperson or an admin can progress the agenda.")
        return redirect("board_meetings:detail", pk=pk)
    if status not in dict(AgendaItem.STATUS):
        return redirect("board_meetings:run", pk=pk)
    if request.method == "POST":
        item = get_object_or_404(AgendaItem, pk=item_id, meeting=meeting)
        item.status = status
        item.save(update_fields=["status"])
    return redirect("board_meetings:run", pk=pk)


@login_required
def meeting_save_notes(request, pk):
    meeting = get_object_or_404(Meeting, pk=pk)
    if not _can_run(request.user, meeting):
        messages.error(request, "Only the chairperson or an admin can edit live notes.")
        return redirect("board_meetings:detail", pk=pk)
    if request.method == "POST":
        meeting.live_notes = request.POST.get("live_notes", "")
        meeting.save(update_fields=["live_notes"])

        from core.services import learn_from_text
        learn_from_text(meeting.live_notes)

        messages.success(request, "Notes saved.")
    return redirect("board_meetings:run", pk=pk)


@login_required
def meeting_ics(request, pk):
    """Downloads a calendar invite (.ics) for the meeting — this is a
    generated calendar file, not a stored document, so it isn't subject
    to the documents module's no-download policy (that applies to
    uploaded municipal records, not on-the-fly calendar exports)."""
    meeting = get_object_or_404(Meeting, pk=pk)
    if not meeting.is_authorized(request.user) and not request.user.is_staff:
        messages.error(request, "You don't have access to this meeting.")
        return redirect("board_meetings:detail", pk=pk)

    start = meeting.scheduled_date
    end = start + timezone.timedelta(hours=1)
    join_url = request.build_absolute_uri(f"/board-meetings/{meeting.pk}/join/") if meeting.is_virtual else ""
    description = f"{meeting.get_meeting_type_display()} meeting."
    if join_url:
        description += f" Join online: {join_url}"

    ics = "\r\n".join([
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//iBeitbridge//Board Meetings//EN",
        "BEGIN:VEVENT",
        f"UID:{meeting.pk}@ibeitbridge",
        f"DTSTAMP:{timezone.now().strftime('%Y%m%dT%H%M%SZ')}",
        f"DTSTART:{start.strftime('%Y%m%dT%H%M%SZ')}",
        f"DTEND:{end.strftime('%Y%m%dT%H%M%SZ')}",
        f"SUMMARY:{meeting.title}",
        f"DESCRIPTION:{description}",
        f"LOCATION:{meeting.venue or ('Virtual — ' + join_url if join_url else 'TBD')}",
        "END:VEVENT",
        "END:VCALENDAR",
    ])

    from django.http import HttpResponse
    response = HttpResponse(ics, content_type="text/calendar")
    response["Content-Disposition"] = f'attachment; filename="{meeting.title[:40]}.ics"'
    return response


@login_required
def meeting_minutes_edit(request, pk):
    meeting = get_object_or_404(Meeting, pk=pk)
    if not meeting.can_edit_minutes(request.user):
        messages.error(request, "Only the chairperson, co-chairs, or the assigned minute-taker can edit minutes.")
        return redirect("board_meetings:detail", pk=pk)

    if request.method == "POST":
        form = MinutesForm(request.POST, instance=meeting)
        if form.is_valid():
            form.save()

            from core.services import learn_from_text
            learn_from_text(meeting.minutes_text)

            messages.success(request, "Minutes saved.")
            return redirect("board_meetings:minutes_edit", pk=pk)
    else:
        form = MinutesForm(instance=meeting)

    # Pre-fill helper text the first time, drawing from live_notes and the
    # agenda, so the minute-taker isn't starting from a totally blank box.
    if not meeting.minutes_text and meeting.live_notes:
        form.initial["minutes_text"] = meeting.live_notes

    return render(request, "board_meetings/minutes_edit.html", {"form": form, "meeting": meeting})


@login_required
def meeting_minutes_export(request, pk):
    """Prompts for a password, then generates the minutes as a .docx
    wrapped in an AES-256 encrypted zip (see board_meetings/exports.py
    for why a zip wrapper rather than native Office encryption)."""
    meeting = get_object_or_404(Meeting, pk=pk)
    if not meeting.can_edit_minutes(request.user):
        messages.error(request, "Only the chairperson, co-chairs, or the assigned minute-taker can export minutes.")
        return redirect("board_meetings:detail", pk=pk)

    if request.method == "POST":
        form = MinutesExportForm(request.POST)
        if form.is_valid():
            try:
                from .exports import build_encrypted_minutes_zip
                zip_bytes = build_encrypted_minutes_zip(meeting, form.cleaned_data["password"])
            except ImportError:
                messages.error(
                    request,
                    "Encrypted export requires 'pyzipper' — run: pip install pyzipper",
                )
                return redirect("board_meetings:minutes_edit", pk=pk)

            from django.http import HttpResponse
            response = HttpResponse(zip_bytes, content_type="application/zip")
            filename = f"{meeting.title[:40].strip()} - Minutes (encrypted).zip"
            response["Content-Disposition"] = f'attachment; filename="{filename}"'
            return response
    else:
        form = MinutesExportForm()

    return render(request, "board_meetings/minutes_export.html", {"form": form, "meeting": meeting})
