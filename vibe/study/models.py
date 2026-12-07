from django.conf import settings
from django.db import models


class Subject(models.Model):
    title = models.CharField("Предмет", max_length=120, unique=True)
    description = models.TextField("Описание", blank=True)

    class Meta:
        ordering = ["title"]
        verbose_name = "предмет"
        verbose_name_plural = "предметы"

    def __str__(self):
        return self.title


class Topic(models.Model):
    subject = models.ForeignKey(Subject, on_delete=models.CASCADE, related_name="topics", verbose_name="Предмет")
    title = models.CharField("Тема", max_length=150)
    description = models.TextField("Описание", blank=True)

    class Meta:
        ordering = ["subject__title", "title"]
        constraints = [models.UniqueConstraint(fields=["subject", "title"], name="unique_subject_topic")]
        verbose_name = "тема"
        verbose_name_plural = "темы"

    def __str__(self):
        return f"{self.subject}: {self.title}"


class Question(models.Model):
    topic = models.ForeignKey(Topic, on_delete=models.CASCADE, related_name="questions", verbose_name="Тема")
    text = models.TextField("Вопрос")
    answer = models.TextField("Ответ карточки")
    explanation = models.TextField("Пояснение", blank=True)

    class Meta:
        ordering = ["pk"]
        verbose_name = "вопрос"
        verbose_name_plural = "вопросы"

    def __str__(self):
        return self.text[:90]


class CardProgress(models.Model):
    class State(models.TextChoices):
        KNOWN = "known", "Знаю"
        REPEAT = "repeat", "Повторить"

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    question = models.ForeignKey(Question, on_delete=models.CASCADE, related_name="progress")
    state = models.CharField(max_length=8, choices=State.choices)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["user", "question"], name="one_progress_per_user_question"),
            models.CheckConstraint(condition=models.Q(state__in=["known", "repeat"]), name="valid_card_state"),
        ]


class Choice(models.Model):
    question = models.ForeignKey(Question, on_delete=models.CASCADE, related_name="choices")
    text = models.CharField("Вариант ответа", max_length=500)
    is_correct = models.BooleanField("Правильный", default=False)

    class Meta:
        ordering = ["pk"]
        verbose_name = "вариант ответа"
        verbose_name_plural = "варианты ответа"

    def __str__(self):
        return self.text


class QuizAttempt(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="quiz_attempts")
    topic = models.ForeignKey(Topic, on_delete=models.SET_NULL, null=True)
    topic_title = models.CharField(max_length=280)
    started_at = models.DateTimeField(auto_now_add=True)
    completed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-started_at"]

    @property
    def score(self):
        return self.items.filter(is_correct=True).count()


class QuizItem(models.Model):
    attempt = models.ForeignKey(QuizAttempt, on_delete=models.CASCADE, related_name="items")
    position = models.PositiveIntegerField()
    question = models.ForeignKey(Question, on_delete=models.SET_NULL, null=True)
    text = models.TextField()
    explanation = models.TextField(blank=True)
    choices = models.JSONField()
    correct_choice = models.PositiveBigIntegerField()
    selected_choice = models.PositiveBigIntegerField(null=True)
    is_correct = models.BooleanField(null=True)

    class Meta:
        ordering = ["position"]
        constraints = [models.UniqueConstraint(fields=["attempt", "position"], name="unique_quiz_position")]
