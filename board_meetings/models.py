from django.db import models
from core.models import TimeStampedModel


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

    class Meta:
        ordering = ["-scheduled_date"]

    def __str__(self):
        return f"{self.title} ({self.scheduled_date:%Y-%m-%d})"


class AgendaItem(models.Model):
    meeting = models.ForeignKey(Meeting, on_delete=models.CASCADE, related_name="agenda_items")
    order = models.PositiveIntegerField()
    title = models.CharField(max_length=255)
    presenter = models.ForeignKey(
        "accounts.User", null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    notes = models.TextField(blank=True)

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

    number = models.CharField(max_length=50, unique=True, help_text="e.g. RES-2026-014")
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
        "accounts.User", on_delete=models.PROTECT, related_name="sponsored_resolutions"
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

    class Meta:
        ordering = ["-date_proposed"]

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
