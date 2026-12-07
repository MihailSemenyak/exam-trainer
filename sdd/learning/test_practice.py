from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import close_old_connections, connection
from django.test import Client, TestCase, TransactionTestCase
from django.urls import reverse

from assessment.models import Attempt
from .models import CatalogEpoch, LearningQuestion, SelfAssessment, Subject, Topic
from .practice import assess_question


class PracticeTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.alice = get_user_model().objects.create_user(username="alice")
        cls.bob = get_user_model().objects.create_user(username="bob")
        subject = Subject.objects.create(title="Математика")
        cls.topic = Topic.objects.create(subject=subject, title="Алгебра")
        cls.empty = Topic.objects.create(subject=subject, title="Пусто")
        cls.first = LearningQuestion.objects.create(topic=cls.topic, prompt="Первый <вопрос>",
            answer="СЕКРЕТ <ответ>", explanation="ПОЯСНЕНИЕ <текст>", position=0)
        cls.second = LearningQuestion.objects.create(topic=cls.topic, prompt="Второй",
            answer="Ответ 2", position=0)

    def setUp(self):
        self.client.force_login(self.alice)

    def card_url(self, question=None):
        return reverse("card", args=[(question or self.first).pk])

    def mark_url(self, question=None):
        return reverse("assessment", args=[(question or self.first).pk])

    def test_guest_cannot_read_or_write_private_pages(self):
        client = Client()
        for name, pk in [("cards", self.topic.pk), ("cards_done", self.topic.pk),
                         ("card", self.first.pk), ("assessment", self.first.pk)]:
            url = reverse(name, args=[pk])
            response = client.post(url, {"status": "known"}) if name == "assessment" else client.get(url)
            self.assertEqual(response.status_code, 302)
            self.assertTrue(response.url.startswith(reverse("login") + "?next="))
        self.assertFalse(SelfAssessment.objects.exists())

    def test_start_redirect_and_stable_order_with_tied_positions(self):
        self.assertRedirects(self.client.get(reverse("cards", args=[self.topic.pk])), self.card_url())
        response = self.client.post(self.mark_url(), {"status": "known"})
        self.assertRedirects(response, self.card_url(self.second))

    def test_reveal_is_explicit_escaped_and_read_only(self):
        revision = CatalogEpoch.objects.get().revision
        for reveal in [None, "0", "yes"]:
            response = self.client.get(self.card_url(), {} if reveal is None else {"reveal": reveal})
            self.assertContains(response, "Первый &lt;вопрос&gt;")
            self.assertNotContains(response, "СЕКРЕТ")
            self.assertNotContains(response, "ПОЯСНЕНИЕ")
            self.assertIn("no-store", response.headers["Cache-Control"])
        response = self.client.get(self.card_url(), {"reveal": "1"})
        self.assertContains(response, "СЕКРЕТ &lt;ответ&gt;")
        self.assertContains(response, "ПОЯСНЕНИЕ &lt;текст&gt;")
        self.assertFalse(SelfAssessment.objects.exists())
        self.assertEqual(CatalogEpoch.objects.get().revision, revision)

    def test_repeat_post_and_changed_status_keep_one_row_and_same_next(self):
        revision = CatalogEpoch.objects.get().revision
        for status in ["known", "known", "repeat", "repeat"]:
            response = self.client.post(self.mark_url(), {"status": status})
            self.assertEqual(response.url, self.card_url(self.second))
            self.assertEqual(SelfAssessment.objects.count(), 1)
            self.assertEqual(SelfAssessment.objects.get().status, status)
        self.assertEqual(CatalogEpoch.objects.get().revision, revision)

    def test_untrusted_owner_question_and_next_are_ignored(self):
        response = self.client.post(self.mark_url(), {"status": "known", "user_id": self.bob.pk,
            "question_id": self.second.pk, "next": "https://example.com/"})
        mark = SelfAssessment.objects.get()
        self.assertEqual((mark.user_id, mark.question_id), (self.alice.pk, self.first.pk))
        self.assertEqual(response.url, self.card_url(self.second))

    def test_two_users_read_and_write_only_own_marks_and_totals(self):
        self.client.post(self.mark_url(), {"status": "known"})
        bob = Client()
        bob.force_login(self.bob)
        self.assertNotContains(bob.get(self.card_url()), "Ваша отметка")
        bob.post(self.mark_url(), {"status": "repeat"})
        self.assertContains(self.client.get(self.card_url()), "Ваша отметка: Знаю")
        self.assertContains(bob.get(self.card_url()), "Ваша отметка: Повторить")
        for client, expected in [(self.client, (1, 0, 1)), (bob, (0, 1, 1))]:
            response = client.get(reverse("cards_done", args=[self.topic.pk]))
            self.assertEqual(tuple(response.context[key] for key in ["known", "repeat", "unmarked"]), expected)
            self.assertIn("no-store", response.headers["Cache-Control"])
        self.assertEqual(SelfAssessment.objects.count(), 2)

    def test_invalid_missing_status_returns_400_without_update(self):
        self.client.post(self.mark_url(), {"status": "known"})
        for payload in [{}, {"status": "other"}, {"status": "<script>"}]:
            response = self.client.post(self.mark_url(), payload)
            self.assertEqual(response.status_code, 400)
            self.assertContains(response, "Выберите", status_code=400)
            self.assertEqual(SelfAssessment.objects.get().status, "known")

    def test_get_cannot_mark_and_post_cannot_read(self):
        self.assertEqual(self.client.get(self.mark_url(), {"status": "known"}).status_code, 405)
        for name, pk in [("card", self.first.pk), ("cards", self.topic.pk), ("cards_done", self.topic.pk)]:
            self.assertEqual(self.client.post(reverse(name, args=[pk])).status_code, 405)
        self.assertFalse(SelfAssessment.objects.exists())

    def test_csrf_required_and_valid_token_accepted(self):
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.alice)
        self.assertEqual(client.post(self.mark_url(), {"status": "known"}).status_code, 403)
        self.assertFalse(SelfAssessment.objects.exists())
        client.get(self.card_url(), {"reveal": "1"})
        token = client.cookies["csrftoken"].value
        response = client.post(self.mark_url(), {"status": "known", "csrfmiddlewaretoken": token})
        self.assertEqual(response.status_code, 302)
        self.assertEqual(SelfAssessment.objects.get().user_id, self.alice.pk)

    def test_last_card_finishes_and_retry_does_not_create_attempt(self):
        response = self.client.post(self.mark_url(self.second), {"status": "repeat"})
        self.assertRedirects(response, reverse("cards_done", args=[self.topic.pk]))
        self.assertContains(self.client.get(response.url), "Карточки темы закончились")
        self.assertRedirects(self.client.get(reverse("cards", args=[self.topic.pk])), self.card_url())
        self.assertEqual(SelfAssessment.objects.count(), 1)
        self.assertFalse(Attempt.objects.exists())

    def test_skipping_and_empty_topic_do_not_write(self):
        response = self.client.get(self.card_url())
        self.assertEqual(response.context["next_url"], self.card_url(self.second))
        for name in ["cards", "cards_done"]:
            response = self.client.get(reverse(name, args=[self.empty.pk]))
            self.assertContains(response, "В этой теме пока нет вопросов")
            self.assertIn("no-store", response.headers["Cache-Control"])
        self.assertFalse(SelfAssessment.objects.exists())
        self.assertFalse(Attempt.objects.exists())

    def test_missing_deleted_question_and_topic_are_404(self):
        pk = self.second.pk
        self.second.delete()
        self.assertEqual(self.client.get(reverse("card", args=[pk])).status_code, 404)
        self.assertEqual(self.client.post(reverse("assessment", args=[pk]), {"status": "known"}).status_code, 404)
        for name in ["cards", "cards_done"]:
            self.assertEqual(self.client.get(reverse(name, args=[999999])).status_code, 404)

    def test_service_rejects_bad_status(self):
        with self.assertRaises(ValidationError):
            assess_question(user=self.alice, question_id=self.first.pk, status="bad")
        self.assertFalse(SelfAssessment.objects.exists())


class ConcurrentAssessmentTests(TransactionTestCase):
    def test_concurrent_first_marks_and_repeat_keep_single_row(self):
        self.assertEqual(connection.vendor, "postgresql")
        user = get_user_model().objects.create_user(username="concurrent")
        subject = Subject.objects.create(title="Concurrent")
        topic = Topic.objects.create(subject=subject, title="Topic")
        question = LearningQuestion.objects.create(topic=topic, prompt="Q", answer="A")
        barrier = Barrier(2)

        def mark(status):
            close_old_connections()
            try:
                actor = get_user_model().objects.get(pk=user.pk)
                barrier.wait(timeout=10)
                assess_question(user=actor, question_id=question.pk, status=status)
            finally:
                close_old_connections()

        with ThreadPoolExecutor(max_workers=2) as pool:
            jobs = [pool.submit(mark, status) for status in ["known", "repeat"]]
            for job in jobs:
                job.result(timeout=20)
        self.assertEqual(SelfAssessment.objects.count(), 1)
        self.assertIn(SelfAssessment.objects.get().status, ["known", "repeat"])
        assess_question(user=user, question_id=question.pk, status="known")
        self.assertEqual(SelfAssessment.objects.count(), 1)
        self.assertEqual(SelfAssessment.objects.get().status, "known")
