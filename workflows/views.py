from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.shortcuts import render, redirect, get_object_or_404
from .models import WorkflowInstance, WorkflowStep, WorkflowAction
from .forms import WorkflowStartForm
from notifications.services import notify


@login_required
def workflow_list(request):
    instances = WorkflowInstance.objects.select_related("template", "document", "department", "current_step")
    return render(request, "workflows/list.html", {"instances": instances})


@login_required
def workflow_start(request):
    if request.method == "POST":
        form = WorkflowStartForm(request.POST, user=request.user)
        if form.is_valid():
            template = form.cleaned_data["template"]
            document = form.cleaned_data["document"]
            first_step = template.steps.order_by("order").first()
            if not first_step:
                messages.error(request, f"'{template.name}' has no steps configured yet — add steps in admin first.")
                return redirect("workflows:list")

            instance = WorkflowInstance.objects.create(
                template=template,
                document=document,
                current_step=first_step,
                department=document.department,
                created_by=request.user,
            )
            _notify_role_holders(
                first_step.required_role, category="workflow",
                title=f"Approval needed: {template.name}",
                message=f"'{document.title}' is awaiting your action at step '{first_step.name}'.",
                link=f"/workflows/{instance.pk}/",
            )
            messages.success(request, f"Started '{template.name}' on '{document.title}'.")
            return redirect("workflows:detail", pk=instance.pk)
    else:
        form = WorkflowStartForm(user=request.user)
    return render(request, "workflows/start.html", {"form": form})


@login_required
def workflow_detail(request, pk):
    instance = get_object_or_404(
        WorkflowInstance.objects.select_related("template", "document", "current_step"), pk=pk
    )
    steps = list(instance.template.steps.order_by("order"))
    actions = list(instance.actions.select_related("step", "created_by").order_by("created_at"))

    action_by_step = {a.step_id: a for a in actions}
    step_rows = []
    for step in steps:
        action = action_by_step.get(step.id)
        if action:
            status = "Approved" if action.action == "approved" else "Rejected"
        elif instance.current_step_id == step.id and instance.status == "in_progress":
            status = "Current"
        else:
            status = "Pending"
        step_rows.append({"step": step, "status": status})

    can_act = (
        instance.status == "in_progress"
        and instance.current_step
        and (request.user.is_superuser or request.user.has_role(instance.current_step.required_role.name))
    )
    return render(request, "workflows/detail.html", {
        "instance": instance, "step_rows": step_rows, "actions": actions, "can_act": can_act,
    })


@login_required
def workflow_action(request, pk):
    instance = get_object_or_404(WorkflowInstance, pk=pk)
    if request.method != "POST" or instance.status != "in_progress" or not instance.current_step:
        return redirect("workflows:detail", pk=pk)

    step = instance.current_step
    if not (request.user.is_superuser or request.user.has_role(step.required_role.name)):
        messages.error(request, "You don't hold the required role to act on this step.")
        return redirect("workflows:detail", pk=pk)

    decision = request.POST.get("decision")
    comment = request.POST.get("comment", "")

    if decision not in ("approved", "rejected"):
        return redirect("workflows:detail", pk=pk)

    WorkflowAction.objects.create(
        instance=instance, step=step, action=decision, comment=comment, created_by=request.user,
    )

    if decision == "rejected":
        instance.status = "rejected"
        instance.current_step = None
        instance.save(update_fields=["status", "current_step"])
        if instance.document.created_by:
            notify(
                instance.document.created_by, category="workflow",
                title=f"Rejected at '{step.name}'",
                message=f"'{instance.document.title}' was rejected during '{instance.template.name}'.",
                link=f"/workflows/{instance.pk}/",
            )
        messages.warning(request, f"Rejected at step '{step.name}'.")
    else:
        next_step = instance.template.steps.filter(order__gt=step.order).order_by("order").first()
        if next_step:
            instance.current_step = next_step
            instance.save(update_fields=["current_step"])
            _notify_role_holders(
                next_step.required_role, category="workflow",
                title=f"Approval needed: {instance.template.name}",
                message=f"'{instance.document.title}' is awaiting your action at step '{next_step.name}'.",
                link=f"/workflows/{instance.pk}/",
            )
            messages.success(request, f"Approved '{step.name}'. Moved to '{next_step.name}'.")
        else:
            instance.status = "approved"
            instance.current_step = None
            instance.save(update_fields=["status", "current_step"])
            if instance.document.created_by:
                notify(
                    instance.document.created_by, category="workflow",
                    title="Workflow approved",
                    message=f"'{instance.document.title}' completed '{instance.template.name}' — fully approved.",
                    link=f"/workflows/{instance.pk}/",
                )
            messages.success(request, f"Approved final step. '{instance.template.name}' is now fully approved.")

    return redirect("workflows:detail", pk=pk)


def _notify_role_holders(role, **kwargs):
    for user in role.users.all():
        notify(user, **kwargs)
