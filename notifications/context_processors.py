def unread_count(request):
    """Injects the current user's unread notification count into every
    template, used for the nav badge in base.html."""
    if request.user.is_authenticated:
        count = request.user.notifications.filter(is_read=False).count()
    else:
        count = 0
    return {"UNREAD_NOTIFICATIONS": count}
