"""Private self-assessment writes; never part of the shared catalogue cache."""
from django.core.exceptions import ValidationError
from django.db import transaction

from .models import LearningQuestion, SelfAssessment


@transaction.atomic
def assess_question(*, user, question_id, status):
    if not user.is_authenticated:
        raise ValidationError("Войдите для сохранения отметки.")
    if status not in SelfAssessment.Status.values:
        raise ValidationError("Выберите «Знаю» или «Повторить».")
    # Also serializes concurrent first inserts and protects against question deletion.
    question = LearningQuestion.objects.select_for_update().get(pk=question_id)
    SelfAssessment.objects.update_or_create(user=user, question=question, defaults={"status": status})
    return question
