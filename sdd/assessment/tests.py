from datetime import timedelta

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.test import TestCase
from django.utils import timezone

from learning.models import LearningQuestion, SelfAssessment, Subject, Topic
from .models import Attempt, AttemptResponse, AttemptTask


class AssessmentModelTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = get_user_model().objects.create_user("learner")
        cls.subject = Subject.objects.create(title="Физика")
        cls.topic = Topic.objects.create(subject=cls.subject, title="Механика")
        cls.question = LearningQuestion.objects.create(topic=cls.topic, prompt="Вопрос", answer="Ответ")
        cls.attempt = Attempt.objects.create(user=cls.user, topic=cls.topic, topic_label=str(cls.topic))
        cls.task = AttemptTask.objects.create(attempt=cls.attempt, ordinal=1, source=cls.question,
            prompt_copy="Снимок вопроса", explanation_copy="Пояснение",
            options=[{"key": "a", "text": "Верно"}, {"key": "b", "text": "Неверно"}], correct_key="a")

    def rejected(self, operation):
        with self.assertRaises(IntegrityError), transaction.atomic():
            operation()

    def test_task_ordinal_is_unique_and_positive(self):
        self.rejected(lambda: AttemptTask.objects.create(attempt=self.attempt, ordinal=1,
            prompt_copy="Повтор", options=self.task.options, correct_key="a"))
        self.rejected(lambda: AttemptTask.objects.filter(pk=self.task.pk).update(ordinal=0))
        self.rejected(lambda: AttemptTask.objects.filter(pk=self.task.pk).update(prompt_copy=" "))
        self.rejected(lambda: AttemptTask.objects.filter(pk=self.task.pk).update(correct_key=""))

    def test_response_is_one_to_one(self):
        AttemptResponse.objects.create(task=self.task, chosen_key="a", correct=True)
        self.rejected(lambda: AttemptResponse.objects.create(task=self.task, chosen_key="b", correct=False))
        self.rejected(lambda: AttemptResponse.objects.filter(task=self.task).update(chosen_key=" "))

    def test_snapshot_validation_rejects_invalid_structure_and_correct_key(self):
        invalid = [None, {}, [], [{"key": "a", "text": "A"}],
                   [{"key": "a", "text": "A"}, {"key": "a", "text": "B"}],
                   [{"key": "a", "text": "A", "correct": True}, {"key": "b", "text": "B"}],
                   [{"key": "a", "text": " "}, {"key": "b", "text": "B"}],
                   [{"key": str(i), "text": "A"} for i in range(7)]]
        for value in invalid:
            with self.subTest(value=value), self.assertRaises(ValidationError):
                self.task.options = value
                self.task.full_clean()
        self.task.refresh_from_db()
        self.task.correct_key = "unknown"
        with self.assertRaises(ValidationError):
            self.task.full_clean()

    def test_response_validates_membership_and_score(self):
        for key, correct in [("unknown", False), ("a", False), ("b", True)]:
            with self.subTest(key=key), self.assertRaises(ValidationError):
                AttemptResponse(task=self.task, chosen_key=key, correct=correct).full_clean()
        AttemptResponse(task=self.task, chosen_key="a", correct=True).full_clean()

    def test_invalid_foreign_key_is_validation_error(self):
        with self.assertRaises(ValidationError):
            AttemptResponse(task_id=999999, chosen_key="a", correct=True).full_clean()

    def test_finish_cannot_precede_creation(self):
        self.rejected(lambda: Attempt.objects.filter(pk=self.attempt.pk).update(
            finished_at=self.attempt.created_at - timedelta(seconds=1)))
        self.rejected(lambda: Attempt.objects.filter(pk=self.attempt.pk).update(topic_label=" "))
        Attempt.objects.filter(pk=self.attempt.pk).update(finished_at=timezone.now())

    def test_snapshot_survives_source_edit_and_deletion(self):
        self.question.prompt = "Изменено"
        self.question.save()
        self.question.delete()
        self.topic.delete()
        self.subject.delete()
        self.task.refresh_from_db()
        self.attempt.refresh_from_db()
        self.assertIsNone(self.task.source_id)
        self.assertIsNone(self.attempt.topic_id)
        self.assertEqual(self.task.prompt_copy, "Снимок вопроса")
        self.assertEqual(self.task.correct_key, "a")
        self.assertEqual(self.attempt.topic_label, "Физика: Механика")

    def test_user_deletion_cascades_only_owned_records(self):
        other = get_user_model().objects.create_user("other")
        other_attempt = Attempt.objects.create(user=other, topic=self.topic, topic_label="Чужая")
        SelfAssessment.objects.create(user=self.user, question=self.question, status="known")
        AttemptResponse.objects.create(task=self.task, chosen_key="a", correct=True)
        self.user.delete()
        self.assertFalse(AttemptTask.objects.exists())
        self.assertFalse(AttemptResponse.objects.exists())
        self.assertFalse(SelfAssessment.objects.exists())
        self.assertTrue(Attempt.objects.filter(pk=other_attempt.pk).exists())
        self.assertTrue(LearningQuestion.objects.filter(pk=self.question.pk).exists())
