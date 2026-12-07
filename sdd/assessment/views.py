from django import forms
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_protect
from django.views.decorators.http import require_GET, require_POST

from learning.models import Topic
from .models import Attempt
from .services import EmptyTopic, create_attempt, percentage, submit_answer


class AnswerForm(forms.Form):
    task_id = forms.IntegerField(min_value=1)
    chosen_key = forms.CharField(max_length=40)


@never_cache
@login_required
@csrf_protect
@require_POST
def start(request, pk):
    try:
        attempt = create_attempt(user=request.user, topic_id=pk)
    except Topic.DoesNotExist as error:
        raise Http404 from error
    except EmptyTopic as error:
        return render(request, "assessment/empty.html", {"topic": get_object_or_404(Topic, pk=pk), "message": error.messages[0]})
    return redirect("attempt", pk=attempt.pk)


def _step(request, attempt, error=None, status=200):
    task = attempt.tasks.filter(response__isnull=True).order_by("ordinal", "pk").first()
    if attempt.finished_at or task is None:
        return redirect("attempt_result", pk=attempt.pk)
    # Explicit public projection. Never give the model/correct_key to the template.
    return render(request, "assessment/step.html", {"attempt_id": attempt.pk,
        "label": attempt.topic_label, "total": attempt.tasks.count(), "error": error,
        "task": {"id": task.pk, "ordinal": task.ordinal, "prompt": task.prompt_copy, "options": task.options}}, status=status)


@never_cache
@login_required
@require_GET
def step(request, pk):
    return _step(request, get_object_or_404(Attempt, pk=pk, user=request.user))


@never_cache
@login_required
@csrf_protect
@require_POST
def respond(request, pk):
    attempt = get_object_or_404(Attempt, pk=pk, user=request.user)
    form = AnswerForm(request.POST)
    if not form.is_valid() or len(request.POST.getlist("chosen_key")) != 1:
        return _step(request, attempt, "Выберите один вариант текущего вопроса.", 400)
    try:
        submit_answer(user=request.user, attempt_id=pk, **form.cleaned_data)
    except Attempt.DoesNotExist as error:
        raise Http404 from error
    except ValidationError as error:
        return _step(request, attempt, error.messages[0], 400)
    return redirect("attempt", pk=pk)


@never_cache
@login_required
@require_GET
def result(request, pk):
    attempt = get_object_or_404(Attempt, pk=pk, user=request.user)
    if not attempt.finished_at:
        return redirect("attempt", pk=pk)
    tasks = list(attempt.tasks.select_related("response").order_by("ordinal", "pk"))
    correct = sum(task.response.correct for task in tasks)
    rows = [{"prompt": task.prompt_copy, "correct": task.response.correct,
        "chosen": next(o["text"] for o in task.options if o["key"] == task.response.chosen_key),
        "answer": next(o["text"] for o in task.options if o["key"] == task.correct_key),
        "explanation": task.explanation_copy} for task in tasks]
    return render(request, "assessment/result.html", {"attempt": attempt, "rows": rows,
        "correct": correct, "total": len(tasks), "percent": percentage(correct, len(tasks))})
