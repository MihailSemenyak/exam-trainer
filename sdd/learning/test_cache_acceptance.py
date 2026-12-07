from io import StringIO

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.core.management import call_command
from django.test import TransactionTestCase
from django.urls import reverse

from .catalog_cache import read_catalog
from .models import LearningQuestion
from .services import save_subject, save_topic
from . import test_cache, test_catalog


class CacheAcceptanceTests(TransactionTestCase):
    setUp = test_cache.CacheTests.setUp
    key = test_cache.CacheTests.key
    question_data = test_catalog.CatalogAdminTests.question_data

    def test_admin_inline_add_delete_and_subject_edit_invalidate(self):
        admin = get_user_model().objects.create_superuser(username="cache_admin", password="Test-Cache-7294!")
        self.client.force_login(admin)
        subject = save_subject(title="Кеш админки")
        self.topic = save_topic(subject_id=subject.pk, title="Тема")
        old = self.key()
        self.assertEqual(read_catalog()[0]["topics"][0]["question_count"], 0)
        response = self.client.post(reverse("admin:learning_learningquestion_add"), self.question_data(test_catalog.valid_options()))
        self.assertEqual(response.status_code, 302)
        self.assertIsNone(cache.get(old))
        current = self.key()
        self.assertEqual(read_catalog()[0]["topics"][0]["question_count"], 1)
        question = LearningQuestion.objects.get()
        response = self.client.post(reverse("admin:learning_learningquestion_delete", args=[question.pk]), {"post": "yes"})
        self.assertEqual(response.status_code, 302)
        self.assertIsNone(cache.get(current))
        self.key()
        self.assertEqual(read_catalog()[0]["topics"][0]["question_count"], 0)
        response = self.client.post(reverse("admin:learning_subject_change", args=[subject.pk]),
            {"title": "Новое имя из админки", "description": "", "_save": "Save"})
        self.assertEqual(response.status_code, 302)
        self.key()
        self.assertEqual(read_catalog()[0]["title"], "Новое имя из админки")

    def test_old_refill_after_commit_cannot_be_read_by_new_reader(self):
        subject = save_subject(title="Старое")
        old_key = self.key()
        old_payload = read_catalog()
        save_subject(pk=subject.pk, title="Новое")
        self.assertIsNone(cache.get(old_key))
        cache.set(old_key, old_payload, 60)  # controlled late completion of an old reader
        self.key()
        self.assertEqual(read_catalog()[0]["title"], "Новое")

    def test_seed_commit_invalidates_and_repeat_retains_payload(self):
        old = self.key()
        self.assertEqual(read_catalog(), [])
        call_command("seed_demo", stdout=StringIO())
        self.assertIsNone(cache.get(old))
        current = self.key()
        payload = read_catalog()
        self.assertEqual(len(payload), 2)
        self.assertEqual(sum(t["question_count"] for s in payload for t in s["topics"]), 12)
        call_command("seed_demo", stdout=StringIO())
        self.assertEqual(cache.get(current), payload)
