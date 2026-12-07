from django.contrib.auth.decorators import login_required
from django.db.models import Count, Q
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_protect
from django.views.decorators.http import require_GET, require_POST

from .forms import CatalogSearchForm, SelfAssessmentForm
from .models import LearningQuestion, SelfAssessment, Topic
from .practice import assess_question
from .selectors import catalog_snapshot, search_catalog


@require_GET
def catalog(request):
    form = CatalogSearchForm(request.GET)
    if not form.is_valid():
        return render(request, "learning/catalog.html", {"form": form, "invalid_query": True}, status=400)
    query = form.cleaned_data["q"]
    subjects = search_catalog(catalog_snapshot(), query)
    topics = [topic for subject in subjects for topic in subject["topics"]]
    return render(request, "learning/catalog.html", {
        "form": form, "subjects": subjects, "query": query,
        "topic_count": len(topics), "question_count": sum(topic["question_count"] for topic in topics),
    })


@require_GET
def topic(request, pk):
    selected = get_object_or_404(Topic.objects.select_related("subject"), pk=pk)
    questions = list(selected.questions.order_by("position", "pk").values("id", "prompt", "position"))
    return render(request, "learning/topic.html", {"topic": selected, "questions": questions})


def _next_card(question):
    return LearningQuestion.objects.filter(topic_id=question.topic_id).filter(
        Q(position__gt=question.position) | Q(position=question.position, pk__gt=question.pk)
    ).order_by("position", "pk").first()


def _destination(question):
    following = _next_card(question)
    return reverse("card", args=[following.pk]) if following else reverse("cards_done", args=[question.topic_id])


@never_cache
@login_required
@require_GET
def cards(request, pk):
    selected = get_object_or_404(Topic.objects.select_related("subject"), pk=pk)
    first = selected.questions.order_by("position", "pk").first()
    if first:
        return redirect("card", pk=first.pk)
    return render(request, "learning/cards_done.html", {"topic": selected, "empty": True})


@never_cache
@login_required
@require_GET
def card(request, pk):
    question = get_object_or_404(LearningQuestion.objects.select_related("topic__subject"), pk=pk)
    return _render_card(request, question)


def _render_card(request, question, form=None, status=200):
    revealed = request.GET.get("reveal") == "1"
    assessment = SelfAssessment.objects.filter(user=request.user, question=question).first()
    return render(request, "learning/card.html", {
        "question": question, "revealed": revealed, "assessment": assessment,
        "next_url": _destination(question), "form": form,
    }, status=status)


@never_cache
@login_required
@csrf_protect
@require_POST
def assessment(request, pk):
    form = SelfAssessmentForm(request.POST)
    if not form.is_valid():
        question = get_object_or_404(LearningQuestion.objects.select_related("topic__subject"), pk=pk)
        return _render_card(request, question, form, status=400)
    try:
        question = assess_question(user=request.user, question_id=pk, status=form.cleaned_data["status"])
    except LearningQuestion.DoesNotExist as error:
        raise Http404 from error
    return redirect(_destination(question))


@never_cache
@login_required
@require_GET
def cards_done(request, pk):
    selected = get_object_or_404(Topic.objects.select_related("subject"), pk=pk)
    counts = selected.questions.aggregate(
        total=Count("pk", distinct=True),
        known=Count("pk", distinct=True, filter=Q(self_assessments__user=request.user,
            self_assessments__status=SelfAssessment.Status.KNOWN)),
        repeat=Count("pk", distinct=True, filter=Q(self_assessments__user=request.user,
            self_assessments__status=SelfAssessment.Status.REPEAT)))
    total, known, repeat = counts["total"], counts["known"], counts["repeat"]
    return render(request, "learning/cards_done.html", {
        "topic": selected, "empty": total == 0, "known": known, "repeat": repeat,
        "unmarked": max(0, total - known - repeat),
    })
