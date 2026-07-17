"""
Call notify() from any other app to raise a notification for one person,
or notify_many() to broadcast to several at once, e.g.:

    from notifications.services import notify, notify_many
    notify(user, category="workflow", title="Approval needed",
           message="Invoice #123 awaits your approval", link="/workflows/...")
    notify_many(department.users.all(), category="document", ...)

Wire this to also send email via Celery once Redis is configured.
"""

from .models import Notification


def notify(recipient, category, title, message, link=""):
    if recipient is None:
        return None
    return Notification.objects.create(
        recipient=recipient, category=category, title=title, message=message, link=link
    )


def notify_many(recipients, category, title, message, link=""):
    """Bulk-creates notifications for many recipients in one query instead
    of looping individual .create() calls — used for meeting/resolution
    broadcasts that can reach dozens of council members at once."""
    recipients = list(recipients)
    if not recipients:
        return []
    return Notification.objects.bulk_create([
        Notification(recipient=r, category=category, title=title, message=message, link=link)
        for r in recipients
    ])
