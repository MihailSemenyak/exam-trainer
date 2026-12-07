from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import UserCreationForm
from django.db import connection
from django.db.models import Count, Prefetch, Q
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_GET, require_POST

from .models import CardProgress, Question, QuizAttempt, Subject, Topic
from .services import start_quiz, submit_answer


@require_GET
def health(request):
    with connection.cursor() as cursor:
        cursor.execute("SELECT 1")
    return HttpResponse("ok", content_type="text/plain")


def signup(request):
    if request.user.is_authenticated:
        return redirect("catalog")
    form = UserCreationForm(request.POST if request.method == "POST" else None)
    if request.method == "POST" and form.is_valid():
        user = form.save()
        login(request, user)
        messages.success(request, "Аккаунт создан. Выберите тему для первой тренировки.")
        return redirect("catalog")
    return render(request, "registration/signup.html", {"form": form})


@require_GET
def catalog(request):
    query = request.GET.get("q", "").strip()[:100]
    topics = Topic.objects.select_related("subject").annotate(question_count=Count("questions"))
    if query:
        topics = topics.filter(Q(title__icontains=query) | Q(subject__title__icontains=query))
    subjects = Subject.objects.prefetch_related(Prefetch("topics", queryset=topics))
    if query:
        subjects = subjects.filter(topics__in=topics).distinct()
    return render(request, "study/catalog.html", {
        "subjects": subjects, "query": query,
        "total_questions": Question.objects.count(), "total_topics": Topic.objects.count(),
    })


@require_GET
def topic(request, pk):
    selected = get_object_or_404(Topic.objects.select_related("subject"), pk=pk)
    questions = list(selected.questions.all())
    progress = dict(CardProgress.objects.filter(user=request.user, question__topic=selected)
                    .values_list("question_id", "state")) if request.user.is_authenticated else {}
    for question in questions:
        question.progress_state = progress.get(question.pk)
    return render(request, "study/topic.html", {"topic": selected, "questions": questions})


@login_required
@require_GET
def practice(request, pk):
    selected = get_object_or_404(Topic, pk=pk)
    question = selected.questions.first()
    if not question:
        messages.info(request, "В этой теме пока нет карточек.")
        return redirect("topic", pk=pk)
    return redirect("card", pk=question.pk)


@login_required
@require_GET
def card(request, pk):
    question = get_object_or_404(Question.objects.select_related("topic__subject"), pk=pk)
    questions = question.topic.questions
    return render(request, "study/card.html", {
        "question": question, "revealed": request.GET.get("show") == "1",
        "position": questions.filter(pk__lte=pk).count(), "total": questions.count(),
        "progress": CardProgress.objects.filter(user=request.user, question=question).first(),
    })


@login_required
@require_POST
def mark_card(request, pk):
    question = get_object_or_404(Question, pk=pk)
    state = request.POST.get("state")
    if state not in CardProgress.State.values:
        return HttpResponse("Недопустимая отметка", status=400)
    CardProgress.objects.update_or_create(user=request.user, question=question, defaults={"state": state})
    next_question = question.topic.questions.filter(pk__gt=pk).first()
    if next_question:
        return redirect("card", pk=next_question.pk)
    messages.success(request, "Тренировка завершена. Отметки сохранены в вашем прогрессе.")
    return redirect("topic", pk=question.topic_id)


@login_required
@require_GET
def progress(request):
    entries = CardProgress.objects.filter(user=request.user).select_related("question__topic__subject")
    counts = entries.aggregate(known=Count("id", filter=Q(state="known")),
                               repeat=Count("id", filter=Q(state="repeat")))
    return render(request, "study/progress.html", {
        "entries": entries.order_by("-updated_at"), "known": counts["known"],
        "repeat": counts["repeat"], "untouched": Question.objects.count() - entries.count(),
        "attempts": request.user.quiz_attempts.annotate(
            total=Count("items"), correct=Count("items", filter=Q(items__is_correct=True)))[:20],
    })


@login_required
@require_POST
def quiz_start(request, pk):
    selected = get_object_or_404(Topic.objects.select_related("subject"), pk=pk)
    attempt = start_quiz(request.user, selected)
    if not attempt:
        messages.info(request, "В этой теме пока нет вопросов с вариантами ответа.")
        return redirect("topic", pk=pk)
    return redirect("quiz", pk=attempt.pk)


def render_quiz(request, attempt, error=None, status=200):
    item = attempt.items.filter(selected_choice__isnull=True).first()
    if not item:
        return redirect("quiz_result", pk=attempt.pk)
    return render(request, "study/quiz.html", {"attempt": attempt, "item": item,
        "total": attempt.items.count(), "error": error}, status=status)


@login_required
@require_GET
def quiz(request, pk):
    attempt = get_object_or_404(QuizAttempt, pk=pk, user=request.user)
    if attempt.completed_at:
        return redirect("quiz_result", pk=pk)
    return render_quiz(request, attempt)


@login_required
@require_POST
def quiz_answer(request, pk):
    try:
        attempt, outcome = submit_answer(request.user, pk, request.POST.get("item"), request.POST.get("choice"))
    except QuizAttempt.DoesNotExist:
        from django.http import Http404
        raise Http404
    if outcome == "invalid":
        return render_quiz(request, attempt, "Выберите один из предложенных вариантов.", 400)
    return redirect("quiz_result" if attempt.completed_at else "quiz", pk=pk)


@login_required
@require_GET
def quiz_result(request, pk):
    attempt = get_object_or_404(QuizAttempt, pk=pk, user=request.user)
    if not attempt.completed_at:
        return redirect("quiz", pk=pk)
    items = list(attempt.items.all())
    for item in items:
        item.selected_text = next(c["text"] for c in item.choices if c["id"] == item.selected_choice)
        item.correct_text = next(c["text"] for c in item.choices if c["id"] == item.correct_choice)
    score = sum(bool(item.is_correct) for item in items)
    return render(request, "study/result.html", {"attempt": attempt, "items": items,
        "score": score, "total": len(items), "percentage": round(100 * score / len(items)) if items else 0})
