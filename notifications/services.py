"""
Call notify() from any other app to raise a notification, e.g. from
workflows/signals.py:

    from notifications.services import notify
    notify(user, category="workflow", title="Approval needed",
           message="Invoice #123 awaits your approval", link="/workflows/...")

Wire this to also send email via Celery once Redis is configured.
"""

from .models import Notification


def notify(recipient, category, title, message, link=""):
    return Notification.objects.create(
        recipient=recipient, category=category, title=title, message=message, link=link
    )
