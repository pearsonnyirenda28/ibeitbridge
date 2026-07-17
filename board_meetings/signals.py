"""
Notifies on Resolution status changes via signals rather than putting the
logic in individual views. Why: a Resolution's status can be changed from
several different places — the resolution_create view, the Admin Console's
generic edit form, or Django admin directly — and a notification should
fire no matter which path was used. Putting it in a signal means there's
exactly one place this logic lives, and it can never be silently skipped
by a future view someone adds without remembering to call notify().
"""

from django.db.models.signals import pre_save, post_save
from django.dispatch import receiver
from .models import Resolution

STATUS_MESSAGES = {
    "committee_review": "is now under committee review",
    "proposed": "has been proposed to full council",
    "full_council_vote": "is now open for a full council vote",
    "passed": "has PASSED",
    "rejected": "has been rejected",
    "pending_ministry_approval": "is pending Ministry of Local Government approval",
    "ministry_approved": "has been approved by the Ministry",
    "rescinded": "has been RESCINDED by the Ministry",
}


@receiver(pre_save, sender=Resolution)
def _stash_previous_status(sender, instance, **kwargs):
    """Remembers the pre-save status on the instance so post_save can tell
    whether it actually changed, without an extra DB query."""
    if instance.pk:
        try:
            instance._previous_status = Resolution.objects.only("status").get(pk=instance.pk).status
        except Resolution.DoesNotExist:
            instance._previous_status = None
    else:
        instance._previous_status = None


@receiver(post_save, sender=Resolution)
def _notify_on_status_change(sender, instance, created, **kwargs):
    if created:
        return  # resolution_create view already sends the "drafted" notification
    previous = getattr(instance, "_previous_status", None)
    if previous == instance.status or instance.status not in STATUS_MESSAGES:
        return

    from notifications.services import notify, notify_many
    from .views import _attendance_roster  # reuse the same roster logic as meetings

    recipients = set(_attendance_roster(instance.meeting))
    if instance.sponsor:
        recipients.add(instance.sponsor)

    notify_many(
        recipients, category="board_meeting",
        title=f"Resolution {instance.number} update",
        message=f"{instance.number}: '{instance.title}' {STATUS_MESSAGES[instance.status]}.",
        link=f"/board-meetings/resolutions/{instance.pk}/",
    )
