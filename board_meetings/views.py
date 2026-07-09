from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.shortcuts import render, redirect, get_object_or_404
from .models import Meeting, Resolution
from .forms import MeetingForm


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
            messages.success(request, f"Meeting '{meeting.title}' scheduled.")
            return redirect("board_meetings:list")
    else:
        form = MeetingForm()
    return render(request, "board_meetings/meeting_form.html", {"form": form})


@login_required
def resolution_detail(request, pk):
    resolution = get_object_or_404(Resolution, pk=pk)
    return render(request, "board_meetings/resolution_detail.html", {"resolution": resolution})
