from django.contrib.auth import get_user_model, login
from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import UserCreationForm
from django.db import IntegrityError, transaction
from django.core.paginator import Paginator
from django.db.models import Count, Q
from django.shortcuts import redirect, render
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_protect
from django.views.decorators.http import require_GET, require_http_methods


@never_cache
@csrf_protect
@require_http_methods(["GET", "POST"])
def register(request):
    if request.user.is_authenticated:
        return redirect("account")
    form = UserCreationForm(request.POST if request.method == "POST" else None)
    if request.method == "POST" and form.is_valid():
        try:
            with transaction.atomic():
                user = form.save()
        except IntegrityError:
            # A concurrent registration may win after form validation.
            if not get_user_model().objects.filter(username=form.cleaned_data["username"]).exists():
                raise
            form.add_error("username", "Это имя пользователя уже занято.")
        else:
            login(request, user)
            return redirect("account")
    return render(request, "accounts/register.html", {"form": form})


@never_cache
@login_required
@require_GET
def account(request):
    from assessment.services import percentage
    from learning.models import LearningQuestion, SelfAssessment

    marks = SelfAssessment.objects.filter(user=request.user)
    counts = marks.aggregate(known=Count("pk", filter=Q(status="known")),
                             repeat=Count("pk", filter=Q(status="repeat")))
    counts["unmarked"] = max(0, LearningQuestion.objects.count() - counts["known"] - counts["repeat"])
    marked = Paginator(marks.select_related("question__topic__subject").order_by("-changed_at", "-pk"), 20).get_page(
        request.GET.get("marks_page"))
    attempts = request.user.assessment_attempts.annotate(
        total=Count("tasks", distinct=True),
        score=Count("tasks", distinct=True, filter=Q(tasks__response__correct=True)))
    attempted = Paginator(attempts.order_by("-created_at", "pk"), 20).get_page(request.GET.get("attempts_page"))
    for attempt in attempted:
        attempt.percent = percentage(attempt.score, attempt.total) if attempt.finished_at else None
    return render(request, "accounts/account.html", {"counts": counts, "marks": marked, "attempts": attempted})
