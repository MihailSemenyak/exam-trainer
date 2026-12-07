from io import StringIO

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import TestCase

from .models import CatalogEpoch, DemoMaterial, LearningQuestion, Subject, Topic
from .services import delete_entry, save_question, save_subject


class SeedTests(TestCase):
    def seed(self):
        call_command("seed_demo", stdout=StringIO())

    def test_seed_twice_preserves_counts_edits_and_accounts(self):
        self.seed()
        self.assertEqual((Subject.objects.count(), Topic.objects.count(), LearningQuestion.objects.count()), (2, 4, 12))
        subject = Subject.objects.first()
        question = LearningQuestion.objects.first()
        save_subject(pk=subject.pk, title="Моя правка")
        save_question(pk=question.pk, topic_id=question.topic_id, prompt="Отредактированный вопрос",
            answer="Мой ответ", options=[])
        revision = CatalogEpoch.objects.get().revision
        self.seed()
        self.assertEqual((Subject.objects.count(), Topic.objects.count(), LearningQuestion.objects.count()), (2, 4, 12))
        self.assertEqual(CatalogEpoch.objects.get().revision, revision)
        subject.refresh_from_db()
        question.refresh_from_db()
        self.assertEqual(subject.title, "Моя правка")
        self.assertEqual(question.prompt, "Отредактированный вопрос")
        self.assertFalse(question.options.exists())
        self.assertFalse(get_user_model().objects.exists())

    def test_deleted_demo_question_is_not_recreated(self):
        self.seed()
        question = LearningQuestion.objects.first()
        key = DemoMaterial.objects.get(question=question).pk
        delete_entry(LearningQuestion, question.pk)
        self.seed()
        self.assertIsNone(DemoMaterial.objects.get(pk=key).question_id)
        self.assertEqual(LearningQuestion.objects.count(), 11)
