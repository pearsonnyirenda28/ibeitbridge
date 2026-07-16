from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.shortcuts import render, redirect, get_object_or_404
from django.utils import timezone
from django.contrib.auth import get_user_model
from .models import Meeting, Resolution, AgendaItem, MeetingAttendance
from .forms import MeetingForm

User = get_user_model()


@login_required
def meeting_list(request):
    meetings = Meeting.objects.all()
    return render(request, "board_meetings/list.html", {"meetings": meetings})


@login_required
def meeting_create(request):
    if request.method == "POST":
        form = MeetingForm(request.POST)
        if form.is_valid():
            meeting = form.save(commit=False)
            meeting.created_by = request.user
            meeting.save()
            form.save_m2m()  # persist the selected attendees (M2M needs an explicit save)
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
        "can_join": meeting.is_virtual and meeting.is_authorized(request.user),
    })


@login_required
def meeting_set_status(request, pk, status):
    """Lets the chairperson or an admin start/end the session. Kept
    lightweight — full role-based locking can be tightened later."""
    meeting = get_object_or_404(Meeting, pk=pk)
    if status not in dict(Meeting.STATUS):
        return redirect("board_meetings:detail", pk=pk)
    if request.method == "POST":
        allowed = request.user.is_staff or meeting.chairperson_id == request.user.id
        if not allowed:
            messages.error(request, "Only the chairperson or an admin can change the meeting status.")
        else:
            meeting.status = status
            meeting.save(update_fields=["status"])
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
    return render(request, "board_meetings/meeting_join.html", {"meeting": meeting})


@login_required
def resolution_detail(request, pk):
    resolution = get_object_or_404(Resolution, pk=pk)
    return render(request, "board_meetings/resolution_detail.html", {"resolution": resolution})


def _can_run(user, meeting):
    """Only the chairperson or staff can actively control a meeting in
    progress — attendance, agenda progression, live notes."""
    return user.is_staff or user.id == meeting.chairperson_id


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
        record.checked_in_at = timezone.now() if record.present else None
        record.save(update_fields=["present", "checked_in_at"])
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
        messages.success(request, "Notes saved.")
    return redirect("board_meetings:run", pk=pk)
