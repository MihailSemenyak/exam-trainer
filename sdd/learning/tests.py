from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.db.models.deletion import ProtectedError
from django.test import TestCase

from .models import AnswerOption, CatalogEpoch, LearningQuestion, SelfAssessment, Subject, Topic


class LearningModelTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.subject = Subject.objects.create(title="Математика")
        cls.topic = Topic.objects.create(subject=cls.subject, title="Алгебра")
        cls.question = LearningQuestion.objects.create(topic=cls.topic, prompt="Вопрос", answer="Ответ")
        cls.user = get_user_model().objects.create_user("student")

    def rejected(self, operation):
        with self.assertRaises(IntegrityError), transaction.atomic():
            operation()

    def test_subject_and_topic_uniqueness_in_database(self):
        self.rejected(lambda: Subject.objects.create(title="Математика"))
        self.rejected(lambda: Topic.objects.create(subject=self.subject, title="Алгебра"))
        other = Subject.objects.create(title="Другой предмет")
        Topic.objects.create(subject=other, title="Алгебра")

    def test_nonblank_text_constraints_reject_orm_writes(self):
        for field in ["prompt", "answer"]:
            with self.subTest(field=field):
                self.rejected(lambda: LearningQuestion.objects.filter(pk=self.question.pk).update(**{field: " \n\t"}))
        self.rejected(lambda: Subject.objects.create(title=" "))
        self.rejected(lambda: Topic.objects.create(subject=self.subject, title=""))
        self.rejected(lambda: AnswerOption.objects.create(question=self.question, text="\t"))

    def test_positions_are_nonnegative_and_order_is_stable(self):
        self.rejected(lambda: LearningQuestion.objects.filter(pk=self.question.pk).update(position=-1))
        self.rejected(lambda: AnswerOption.objects.create(question=self.question, text="A", position=-1))
        later = LearningQuestion.objects.create(topic=self.topic, prompt="Позже", answer="Ответ", position=2)
        self.assertEqual(list(self.topic.questions.values_list("pk", flat=True)), [self.question.pk, later.pk])

    def test_progress_unique_per_user_and_question(self):
        SelfAssessment.objects.create(user=self.user, question=self.question, status="known")
        self.rejected(lambda: SelfAssessment.objects.create(user=self.user, question=self.question, status="repeat"))
        self.rejected(lambda: SelfAssessment.objects.filter(user=self.user).update(status="other"))
        other = get_user_model().objects.create_user("other")
        SelfAssessment.objects.create(user=other, question=self.question, status="repeat")
        self.assertEqual(SelfAssessment.objects.count(), 2)

    def test_nonempty_containers_are_protected(self):
        with self.assertRaises(ProtectedError):
            self.subject.delete()
        with self.assertRaises(ProtectedError):
            self.topic.delete()
        self.assertTrue(LearningQuestion.objects.filter(pk=self.question.pk).exists())

    def test_question_deletion_cascades_options_and_progress(self):
        AnswerOption.objects.create(question=self.question, text="Вариант")
        SelfAssessment.objects.create(user=self.user, question=self.question, status="known")
        self.question.delete()
        self.assertFalse(AnswerOption.objects.exists())
        self.assertFalse(SelfAssessment.objects.exists())
        self.topic.delete()
        self.subject.delete()

    def test_epoch_seed_and_database_constraints(self):
        self.assertEqual(CatalogEpoch.objects.get(pk=1).revision, 0)
        self.rejected(lambda: CatalogEpoch.objects.create(pk=2, revision=0))
        self.rejected(lambda: CatalogEpoch.objects.filter(pk=1).update(revision=-1))
        self.rejected(lambda: CatalogEpoch.objects.create(pk=1, revision=0))

    def test_model_validation_rejects_whitespace(self):
        self.question.prompt = " \t"
        with self.assertRaises(ValidationError):
            self.question.full_clean()
