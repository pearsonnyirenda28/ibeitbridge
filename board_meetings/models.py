import secrets
from django.db import models
from django.utils import timezone
from core.models import TimeStampedModel
from simple_history.models import HistoricalRecords


class Committee(models.Model):
    """Standing committees, e.g. Finance, Health & Housing, Environmental
    Management — resolutions are often routed here before full council."""

    name = models.CharField(max_length=150, unique=True)
    chairperson = models.ForeignKey(
        "accounts.User", null=True, blank=True, on_delete=models.SET_NULL, related_name="chaired_committees"
    )

    def __str__(self):
        return self.name


class Meeting(TimeStampedModel):
    MEETING_TYPE = [
        ("full_council", "Full Council"),
        ("committee", "Committee"),
        ("special", "Special/Emergency"),
    ]
    STATUS = [
        ("scheduled", "Scheduled"),
        ("in_session", "In Session"),
        ("closed", "Closed"),
        ("postponed", "Postponed"),
    ]

    title = models.CharField(max_length=255)
    meeting_type = models.CharField(max_length=20, choices=MEETING_TYPE, default="full_council")
    committee = models.ForeignKey(
        Committee, null=True, blank=True, on_delete=models.SET_NULL, related_name="meetings"
    )
    scheduled_date = models.DateTimeField()
    venue = models.CharField(max_length=255, blank=True)
    chairperson = models.ForeignKey(
        "accounts.User", null=True, blank=True, on_delete=models.SET_NULL, related_name="chaired_meetings",
        help_text="Typically the Mayor for full council sessions",
    )
    status = models.CharField(max_length=20, choices=STATUS, default="scheduled")
    minutes_document = models.ForeignKey(
        "documents.Document", null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    is_virtual = models.BooleanField(
        default=False, help_text="Enable in-system video conferencing (Jitsi) for this meeting"
    )
    attendees = models.ManyToManyField(
        "accounts.User", blank=True, related_name="meetings_invited",
        help_text="Leave empty to allow any logged-in user to join (e.g. open public sessions). "
                   "Set specific attendees to restrict who can join the video call.",
    )
    passcode = models.CharField(
        max_length=20, blank=True,
        help_text="Auto-generated room lock for the video call — never shown to unauthorized users",
    )
    live_notes = models.TextField(
        blank=True, help_text="Running notes taken during the session — a starting point for formal minutes"
    )
    co_chairs = models.ManyToManyField(
        "accounts.User", blank=True, related_name="meetings_co_chaired",
        help_text="Vice Chair / Co-Host — shares chairperson-level controls "
                   "(running the meeting, recording, editing minutes) without being the primary chair.",
    )
    minute_taker = models.ForeignKey(
        "accounts.User", null=True, blank=True, on_delete=models.SET_NULL,
        related_name="meetings_recording_minutes_for",
        help_text="Person responsible for writing up the formal minutes — assigned by the chair/staff.",
    )
    minutes_text = models.TextField(
        blank=True,
        help_text="The formal minutes record, distinct from the rough live_notes scratchpad — "
                   "this is what gets exported to the password-protected .docx.",
    )
    minutes_finalized = models.BooleanField(
        default=False, help_text="Once ticked, the minutes are considered final and ready for export/distribution"
    )
    history = HistoricalRecords()

    class Meta:
        ordering = ["-scheduled_date"]
        indexes = [models.Index(fields=["scheduled_date"]), models.Index(fields=["status"])]

    def __str__(self):
        return f"{self.title} ({self.scheduled_date:%Y-%m-%d})"

    def save(self, *args, **kwargs):
        if self.is_virtual and not self.passcode:
            self.passcode = secrets.token_hex(4)  # 8-character room lock
            # If the caller restricted which fields get written (e.g.
            # meeting.save(update_fields=["status"])), make sure passcode
            # is included too, or Django silently drops this change.
            update_fields = kwargs.get("update_fields")
            if update_fields is not None:
                kwargs["update_fields"] = list(update_fields) + ["passcode"]
        super().save(*args, **kwargs)

    def is_authorized(self, user):
        """Gate for joining the video call — not just 'logged in', but
        specifically invited (or chair/staff), unless no attendee list was
        set, in which case any authenticated system user may join."""
        if user.is_staff or user.id == self.chairperson_id:
            return True
        # .all() (not .exists()/.filter()) so a prefetch_related("attendees")
        # on the queryset is actually used -- the meetings list calls this
        # once per meeting and was issuing 2 extra queries each time.
        attendee_ids = {a.id for a in self.attendees.all()}
        return not attendee_ids or user.id in attendee_ids

    def has_chair_privileges(self, user):
        """Chairperson, any designated co-chair/vice-chair, or staff —
        used for recording controls, running the meeting, and editing
        minutes structure (as opposed to just being the assigned
        minute_taker, who can write but shouldn't need full chair powers)."""
        if not user.is_authenticated:
            return False
        if user.is_staff or user.id == self.chairperson_id:
            return True
        return self.co_chairs.filter(id=user.id).exists()

    def can_edit_minutes(self, user):
        """Chair-level people, or specifically the assigned minute-taker."""
        if self.has_chair_privileges(user):
            return True
        return user.is_authenticated and user.id == self.minute_taker_id

    @property
    def is_joinable(self):
        """Hard cutoff, independent of the status field: once the
        meeting's calendar day has passed, joining is refused, full stop
        — even if someone forgot to mark the session 'closed'. status
        still blocks joining too (a meeting closed early shouldn't stay
        joinable just because it's still 'today'), but the date check is
        the one that can't be worked around by leaving status stale.

        Compared using the project's local timezone (Africa/Harare, see
        settings.TIME_ZONE), not UTC — a meeting at 23:30 local time
        shouldn't be treated as 'yesterday' by a naive UTC date compare.
        """
        if self.status == "closed":
            return False
        today = timezone.localtime(timezone.now()).date()
        meeting_day = timezone.localtime(self.scheduled_date).date()
        return meeting_day >= today

    @property
    def room_name(self):
        """Deterministic, unguessable room name derived from the meeting's
        UUID — no separate field needed, and it can't collide across meetings."""
        return f"iBeitbridge-{self.id.hex}"


class MeetingAttendance(models.Model):
    """Tracks who actually showed up, separate from the video-call
    'attendees' invite list on Meeting — invited-to-join and
    actually-present are different things, and only the chairperson/staff
    should be marking this during the live session."""

    meeting = models.ForeignKey(Meeting, on_delete=models.CASCADE, related_name="attendance_records")
    user = models.ForeignKey("accounts.User", on_delete=models.CASCADE, related_name="+")
    present = models.BooleanField(default=False)
    checked_in_at = models.DateTimeField(null=True, blank=True)
    check_in_latitude = models.FloatField(
        null=True, blank=True, help_text="Optional — only set if the user allowed location access at check-in"
    )
    check_in_longitude = models.FloatField(null=True, blank=True)

    class Meta:
        unique_together = ("meeting", "user")
        ordering = ["user__username"]

    def __str__(self):
        return f"{self.user} — {'Present' if self.present else 'Absent'} ({self.meeting})"


class AgendaItem(models.Model):
    STATUS = [
        ("pending", "Pending"),
        ("current", "Currently Discussing"),
        ("done", "Done"),
    ]

    meeting = models.ForeignKey(Meeting, on_delete=models.CASCADE, related_name="agenda_items")
    order = models.PositiveIntegerField()
    title = models.CharField(max_length=255)
    presenter = models.ForeignKey(
        "accounts.User", null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    notes = models.TextField(blank=True)
    status = models.CharField(max_length=10, choices=STATUS, default="pending")

    class Meta:
        ordering = ["order"]

    def __str__(self):
        return f"{self.order}. {self.title}"


class Resolution(TimeStampedModel):
    """A formal decision of council. Structured on the traditional
    WHEREAS / THEREFORE format, and typed to reflect that Simple/Concurrent
    resolutions carry no force of law while Joint/Administrative ones may
    require Town Clerk execution and, for budgets, Ministry approval."""

    RESOLUTION_TYPE = [
        ("simple", "Simple — internal operations, no force of law"),
        ("concurrent", "Concurrent — joint opinion, no force of law"),
        ("joint", "Joint — requires executive approval, force of law"),
        ("administrative", "Administrative — contracts, budgets, honors"),
    ]

    STATUS = [
        ("draft", "Draft"),
        ("committee_review", "Committee Review"),
        ("proposed", "Proposed to Full Council"),
        ("full_council_vote", "Full Council Vote"),
        ("passed", "Passed"),
        ("rejected", "Rejected"),
        ("pending_ministry_approval", "Pending Ministry of Local Government Approval"),
        ("ministry_approved", "Ministry Approved"),
        ("rescinded", "Rescinded"),

    ]

    number = models.CharField(
        max_length=50, unique=True, blank=True,
        help_text="Auto-generated as RES-<year>-<sequence> if left blank — the sequence "
                   "resets to 001 automatically each new calendar year.",
    )
    title = models.CharField(max_length=255)
    whereas_clauses = models.TextField(help_text="Background/justification")
    therefore_clauses = models.TextField(help_text="The official action being taken")
    resolution_type = models.CharField(max_length=20, choices=RESOLUTION_TYPE)
    status = models.CharField(max_length=30, choices=STATUS, default="draft")
    meeting = models.ForeignKey(Meeting, on_delete=models.PROTECT, related_name="resolutions")
    committee = models.ForeignKey(
        Committee, null=True, blank=True, on_delete=models.SET_NULL, related_name="resolutions"
    )
    sponsor = models.ForeignKey(
        "accounts.User", null=True, blank=True, on_delete=models.SET_NULL,
        related_name="sponsored_resolutions",
        help_text="The councillor or Town Clerk sponsoring this resolution — can be assigned later",
    )
    department = models.ForeignKey("departments.Department", on_delete=models.PROTECT)
    date_proposed = models.DateField()
    date_decided = models.DateField(null=True, blank=True)
    requires_ministry_approval = models.BooleanField(
        default=False, help_text="Tick for budget/major resolutions per the Urban Councils Act"
    )
    attached_document = models.ForeignKey(
        "documents.Document", null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    history = HistoricalRecords()

    class Meta:
        ordering = ["-date_proposed"]
        indexes = [models.Index(fields=["date_proposed"]), models.Index(fields=["status"])]

    def save(self, *args, **kwargs):
        if not self.number:
            year = self.date_proposed.year if self.date_proposed else timezone.now().year
            prefix = f"RES-{year}-"
            # Counts existing resolutions for that year and picks the next
            # slot — since the prefix itself contains the year, this
            # naturally starts back at 001 the moment the calendar rolls
            # over to a new year, with zero manual reset needed.
            existing_count = Resolution.objects.filter(number__startswith=prefix).count()
            self.number = f"{prefix}{existing_count + 1:03d}"
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.number}: {self.title}"

    @property
    def vote_tally(self):
        votes = self.votes.all()
        return {
            "yes": votes.filter(choice="yes").count(),
            "no": votes.filter(choice="no").count(),
            "abstain": votes.filter(choice="abstain").count(),
        }


class Vote(models.Model):
    CHOICES = [("yes", "Yes"), ("no", "No"), ("abstain", "Abstain")]

    resolution = models.ForeignKey(Resolution, on_delete=models.CASCADE, related_name="votes")
    member = models.ForeignKey("accounts.User", on_delete=models.PROTECT, related_name="votes_cast")
    choice = models.CharField(max_length=10, choices=CHOICES)
    cast_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ("resolution", "member")

    def __str__(self):
        return f"{self.member} voted {self.choice} on {self.resolution.number}"
