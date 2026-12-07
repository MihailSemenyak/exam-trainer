"""Attempt snapshots and serialized answers. Authorization is explicit in services."""
from decimal import Decimal, ROUND_HALF_UP

from django.core.exceptions import ValidationError
from django.db import OperationalError, connection, transaction
from django.utils import timezone

from learning.models import CatalogEpoch, Topic
from learning.services import validate_options
from .models import Attempt, AttemptResponse, AttemptTask


class EmptyTopic(ValidationError):
    pass


def create_attempt(*, user, topic_id):
    if not user.is_authenticated:
        raise ValidationError("Войдите для начала теста.")
    if connection.in_atomic_block:
        raise RuntimeError("Snapshot creation requires its own transaction.")
    for retry in range(3):
        try:
            return _create_snapshot(user=user, topic_id=topic_id)
        except OperationalError as error:
            if getattr(error.__cause__, "sqlstate", None) not in {"40001", "40P01"} or retry == 2:
                raise


def _create_snapshot(*, user, topic_id):
    with transaction.atomic():
        with connection.cursor() as cursor:
            cursor.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ")
        # All supported catalogue writers acquire this same lock before entities.
        CatalogEpoch.objects.select_for_update().get(pk=1)
        topic = Topic.objects.select_related("subject").get(pk=topic_id)
        eligible = []
        for question in topic.questions.order_by("position", "pk").prefetch_related("options"):
            options = list(question.options.all())
            try:
                validate_options([{"text": o.text, "correct": o.correct, "position": o.position} for o in options])
            except ValidationError:
                continue
            if options:
                eligible.append((question, options))
        if not eligible:
            raise EmptyTopic("В этой теме пока нет вопросов с корректными вариантами для теста.")
        attempt = Attempt(user=user, topic=topic, topic_label=f"{topic.subject.title} · {topic.title}")
        attempt.full_clean()
        attempt.save()
        for ordinal, (question, options) in enumerate(eligible, 1):
            snapshot = [{"key": str(i), "text": option.text} for i, option in enumerate(options, 1)]
            task = AttemptTask(attempt=attempt, ordinal=ordinal, prompt_copy=question.prompt,
                options=snapshot, correct_key=next(str(i) for i, o in enumerate(options, 1) if o.correct),
                explanation_copy=question.explanation, source=question)
            task.full_clean()
            task.save()
        return attempt


@transaction.atomic
def submit_answer(*, user, attempt_id, task_id, chosen_key):
    attempt = Attempt.objects.select_for_update().get(pk=attempt_id, user=user)
    current = attempt.tasks.filter(response__isnull=True).order_by("ordinal", "pk").first()
    if attempt.finished_at or current is None:
        return attempt
    # Stale/duplicate submission never applies to the next task.
    if attempt.tasks.filter(pk=task_id, response__isnull=False).exists():
        return attempt
    if current.pk != task_id or chosen_key not in {option["key"] for option in current.options}:
        raise ValidationError("Выберите вариант текущего вопроса.")
    response = AttemptResponse(task=current, chosen_key=chosen_key, correct=chosen_key == current.correct_key)
    response.full_clean()
    response.save()
    if not attempt.tasks.filter(response__isnull=True).exists():
        attempt.finished_at = timezone.now()
        attempt.save(update_fields=["finished_at"])
    return attempt


def percentage(correct, total):
    return int((Decimal(100) * correct / total).quantize(Decimal("1"), rounding=ROUND_HALF_UP)) if total else 0
