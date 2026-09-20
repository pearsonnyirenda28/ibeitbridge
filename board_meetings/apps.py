from django.apps import AppConfig


class BoardMeetingsConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "board_meetings"
    verbose_name = "Board Meeting Management"

    def ready(self):
        import board_meetings.signals  # noqa: F401 — registers the status-change notification hooks
