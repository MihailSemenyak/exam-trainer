import uuid

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator, RegexValidator
from django.db import models

nonblank = RegexValidator(r"\S", "Введите непустой текст.")


def validate_snapshot_options(value):
    if not isinstance(value, list) or not 2 <= len(value) <= 6:
        raise ValidationError("Снимок должен содержать от 2 до 6 вариантов.")
    keys = set()
    for option in value:
        if not isinstance(option, dict) or set(option) != {"key", "text"}:
            raise ValidationError("Вариант содержит только key и text.")
        key, text = option["key"], option["text"]
        if not isinstance(key, str) or not key.strip() or len(key) > 40 or key in keys:
            raise ValidationError("Ключи вариантов должны быть непустыми и уникальными.")
        if not isinstance(text, str) or not text.strip() or len(text) > 500:
            raise ValidationError("Текст варианта должен содержать от 1 до 500 символов.")
        keys.add(key)


class Attempt(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="assessment_attempts")
    topic = models.ForeignKey("learning.Topic", on_delete=models.SET_NULL, null=True, blank=True, related_name="attempts")
    topic_label = models.CharField(max_length=300, validators=[nonblank])
    created_at = models.DateTimeField(auto_now_add=True)
    finished_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at", "pk"]
        constraints = [
            models.CheckConstraint(condition=models.Q(topic_label__regex=r"\S"), name="attempt_label_nonblank"),
            models.CheckConstraint(condition=models.Q(finished_at__isnull=True) | models.Q(finished_at__gte=models.F("created_at")), name="attempt_finish_after_start"),
        ]


class AttemptTask(models.Model):
    attempt = models.ForeignKey(Attempt, on_delete=models.CASCADE, related_name="tasks")
    ordinal = models.IntegerField(validators=[MinValueValidator(1)])
    prompt_copy = models.TextField(validators=[nonblank])
    options = models.JSONField(validators=[validate_snapshot_options])
    correct_key = models.CharField(max_length=40, validators=[nonblank])
    explanation_copy = models.TextField(blank=True)
    source = models.ForeignKey("learning.LearningQuestion", on_delete=models.SET_NULL, null=True, blank=True, related_name="attempt_tasks")

    class Meta:
        ordering = ["ordinal", "pk"]
        constraints = [
            models.UniqueConstraint(fields=["attempt", "ordinal"], name="task_ordinal_per_attempt"),
            models.CheckConstraint(condition=models.Q(ordinal__gte=1), name="task_ordinal_positive"),
            models.CheckConstraint(condition=models.Q(prompt_copy__regex=r"\S"), name="task_prompt_nonblank"),
            models.CheckConstraint(condition=models.Q(correct_key__regex=r"\S"), name="task_correct_key_nonblank"),
        ]

    def clean(self):
        super().clean()
        validate_snapshot_options(self.options)
        if self.correct_key not in {option["key"] for option in self.options}:
            raise ValidationError({"correct_key": "Правильный ключ отсутствует в снимке."})


class AttemptResponse(models.Model):
    task = models.OneToOneField(AttemptTask, on_delete=models.CASCADE, related_name="response")
    chosen_key = models.CharField(max_length=40, validators=[nonblank])
    correct = models.BooleanField()
    answered_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.CheckConstraint(condition=models.Q(chosen_key__regex=r"\S"), name="response_chosen_key_nonblank")]

    def clean(self):
        super().clean()
        if not self.task_id:
            return
        try:
            task = self.task
        except AttemptTask.DoesNotExist:
            return  # full_clean reports the invalid foreign key separately.
        validate_snapshot_options(task.options)
        if self.chosen_key not in {option["key"] for option in task.options}:
            raise ValidationError({"chosen_key": "Выбранный ключ отсутствует в снимке."})
        if self.correct != (self.chosen_key == task.correct_key):
            raise ValidationError({"correct": "Оценка не соответствует снимку задания."})
