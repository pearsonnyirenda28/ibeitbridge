from django.contrib.auth.decorators import login_required
from django.shortcuts import render
from .models import WorkflowInstance


@login_required
def workflow_list(request):
    instances = WorkflowInstance.objects.select_related("template", "document", "department")
    return render(request, "workflows/list.html", {"instances": instances})
