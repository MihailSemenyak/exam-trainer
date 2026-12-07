from django.conf import settings
from django.core.validators import MinValueValidator, RegexValidator
from django.db import models

nonblank = RegexValidator(r"\S", "Введите непустой текст.")


class Subject(models.Model):
    title = models.CharField("Предмет", max_length=120, unique=True, validators=[nonblank])
    description = models.TextField("Описание", blank=True)

    class Meta:
        ordering = ["title", "pk"]
        verbose_name = "предмет"
        verbose_name_plural = "предметы"
        constraints = [models.CheckConstraint(condition=models.Q(title__regex=r"\S"), name="subject_title_nonblank")]

    def __str__(self):
        return self.title


class Topic(models.Model):
    subject = models.ForeignKey(Subject, on_delete=models.PROTECT, related_name="topics", verbose_name="Предмет")
    title = models.CharField("Тема", max_length=160, validators=[nonblank])
    description = models.TextField("Описание", blank=True)

    class Meta:
        ordering = ["title", "pk"]
        verbose_name = "тема"
        verbose_name_plural = "темы"
        constraints = [
            models.UniqueConstraint(fields=["subject", "title"], name="topic_title_per_subject"),
            models.CheckConstraint(condition=models.Q(title__regex=r"\S"), name="topic_title_nonblank"),
        ]

    def __str__(self):
        return f"{self.subject}: {self.title}"


class LearningQuestion(models.Model):
    topic = models.ForeignKey(Topic, on_delete=models.PROTECT, related_name="questions", verbose_name="Тема")
    prompt = models.TextField("Вопрос", validators=[nonblank])
    answer = models.TextField("Ответ", validators=[nonblank])
    explanation = models.TextField("Пояснение", blank=True)
    position = models.IntegerField("Позиция", default=0, validators=[MinValueValidator(0)])

    class Meta:
        ordering = ["position", "pk"]
        verbose_name = "учебный вопрос"
        verbose_name_plural = "учебные вопросы"
        constraints = [
            models.CheckConstraint(condition=models.Q(prompt__regex=r"\S"), name="question_prompt_nonblank"),
            models.CheckConstraint(condition=models.Q(answer__regex=r"\S"), name="question_answer_nonblank"),
            models.CheckConstraint(condition=models.Q(position__gte=0), name="question_position_nonnegative"),
        ]

    def __str__(self):
        return self.prompt[:100]


class AnswerOption(models.Model):
    question = models.ForeignKey(LearningQuestion, on_delete=models.CASCADE, related_name="options")
    text = models.CharField("Вариант", max_length=500, validators=[nonblank])
    position = models.IntegerField("Позиция", default=0, validators=[MinValueValidator(0)])
    correct = models.BooleanField("Правильный", default=False)

    class Meta:
        ordering = ["position", "pk"]
        verbose_name = "вариант ответа"
        verbose_name_plural = "варианты ответа"
        constraints = [
            models.CheckConstraint(condition=models.Q(text__regex=r"\S"), name="option_text_nonblank"),
            models.CheckConstraint(condition=models.Q(position__gte=0), name="option_position_nonnegative"),
        ]

    def __str__(self):
        return self.text


class SelfAssessment(models.Model):
    class Status(models.TextChoices):
        KNOWN = "known", "Знаю"
        REPEAT = "repeat", "Повторить"

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="self_assessments")
    question = models.ForeignKey(LearningQuestion, on_delete=models.CASCADE, related_name="self_assessments")
    status = models.CharField(max_length=6, choices=Status.choices)
    changed_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["user", "question"], name="self_assessment_per_user_question"),
            models.CheckConstraint(condition=models.Q(status__in=["known", "repeat"]), name="self_assessment_valid_status"),
        ]


class CatalogEpoch(models.Model):
    id = models.SmallIntegerField(primary_key=True, default=1, editable=False)
    revision = models.BigIntegerField(default=0, validators=[MinValueValidator(0)])

    class Meta:
        constraints = [
            models.CheckConstraint(condition=models.Q(id=1), name="catalog_epoch_singleton"),
            models.CheckConstraint(condition=models.Q(revision__gte=0), name="catalog_revision_nonnegative"),
        ]


class DemoMaterial(models.Model):
    """Stable seed identity; nullable references preserve edits and deletions."""
    key = models.CharField(max_length=80, primary_key=True)
    subject = models.ForeignKey(Subject, null=True, blank=True, on_delete=models.SET_NULL)
    topic = models.ForeignKey(Topic, null=True, blank=True, on_delete=models.SET_NULL)
    question = models.ForeignKey(LearningQuestion, null=True, blank=True, on_delete=models.SET_NULL)

    class Meta:
        constraints = [models.CheckConstraint(condition=(
            models.Q(subject__isnull=True, topic__isnull=True) |
            models.Q(subject__isnull=True, question__isnull=True) |
            models.Q(topic__isnull=True, question__isnull=True)), name="demo_reference_at_most_one")]
