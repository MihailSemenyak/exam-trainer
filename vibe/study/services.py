from django.db import transaction
from django.utils import timezone

from .models import QuizAttempt, QuizItem


def start_quiz(user, topic):
    """Snapshot valid questions; no empty attempt when the topic is card-only."""
    snapshots = []
    for question in topic.questions.prefetch_related("choices"):
        choices = list(question.choices.all())
        correct = [choice for choice in choices if choice.is_correct]
        if len(choices) >= 2 and len(correct) == 1:
            snapshots.append({
                "question": question, "text": question.text,
                "explanation": question.explanation or question.answer,
                "choices": [{"id": choice.pk, "text": choice.text} for choice in choices],
                "correct_choice": correct[0].pk,
            })
    if not snapshots:
        return None
    with transaction.atomic():
        attempt = QuizAttempt.objects.create(user=user, topic=topic, topic_title=str(topic))
        QuizItem.objects.bulk_create([
            QuizItem(attempt=attempt, position=position, **snapshot)
            for position, snapshot in enumerate(snapshots, start=1)
        ])
    return attempt


@transaction.atomic
def submit_answer(user, attempt_id, item_id, choice_id):
    """Serialize submissions per attempt, including stale/repeated requests."""
    attempt = QuizAttempt.objects.select_for_update().get(pk=attempt_id, user=user)
    if attempt.completed_at:
        return attempt, "finished"
    current = attempt.items.filter(selected_choice__isnull=True).first()
    if not current or str(current.pk) != str(item_id):
        return attempt, "stale"
    if str(choice_id) not in {str(choice["id"]) for choice in current.choices}:
        return attempt, "invalid"
    current.selected_choice = int(choice_id)
    current.is_correct = current.selected_choice == current.correct_choice
    current.save(update_fields=["selected_choice", "is_correct"])
    if not attempt.items.filter(selected_choice__isnull=True).exists():
        attempt.completed_at = timezone.now()
        attempt.save(update_fields=["completed_at"])
    return attempt, "answered"
