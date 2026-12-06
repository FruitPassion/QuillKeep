from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect, render

from notifications.models import Notification
from notifications.queries import forget_unread, notifications_of


@login_required
def notif_mark_read(request, notif_id):
    Notification.objects.filter(user=request.user, id=notif_id).update(is_read=True)
    forget_unread([request.user.pk])
    return redirect("my-notifications")


@login_required
def notif_mark_all_read(request):
    Notification.objects.filter(user=request.user, is_read=False).update(is_read=True)
    forget_unread([request.user.pk])
    return redirect("my-notifications")


@login_required
def my_notifications(request):
    mine = notifications_of(request.user, request)
    notif_count = mine.filter(is_read=False)[:200].count()
    qs = mine.order_by("-created_at")[:200]
    return render(
        request,
        "notifications.html",
        {"notifications": qs, "notif_count": notif_count},
    )
