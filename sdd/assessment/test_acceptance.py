"""Cross-feature acceptance on PostgreSQL, with real CSRF and live source deletion."""
from django.contrib.auth import get_user_model
from django.test import Client, TransactionTestCase
from django.urls import reverse

from learning.models import CatalogEpoch, LearningQuestion, SelfAssessment, Subject, Topic
from learning.services import delete_entry, save_question
from .models import Attempt, AttemptResponse


class AcceptanceTests(TransactionTestCase):
    def setUp(self):
        CatalogEpoch.objects.get_or_create(pk=1)
        subject = Subject.objects.create(title="Приёмка")
        self.topic = Topic.objects.create(subject=subject, title="Независимые снимки")
        self.questions = [save_question(topic_id=self.topic.pk, prompt=f"Вопрос {i}", answer="Ответ",
            explanation=f"Историческое пояснение {i}", position=i,
            options=[{"text": "Верно", "correct": True}, {"text": "Неверно"}]) for i in range(2)]

    def register(self, username):
        client = Client(enforce_csrf_checks=True)
        client.get(reverse("register"))
        response = client.post(reverse("register"), {"username": username,
            "password1": "Test-Acceptance-7294!", "password2": "Test-Acceptance-7294!",
            "csrfmiddlewaretoken": client.cookies["csrftoken"].value})
        self.assertEqual(response.status_code, 302)
        return client

    def post(self, client, url, data=None):
        return client.post(url, {**(data or {}), "csrfmiddlewaretoken": client.cookies["csrftoken"].value})

    def test_register_practice_resume_delete_sources_and_finish_snapshot(self):
        alice, bob = self.register("accept_alice"), self.register("accept_bob")
        question = self.questions[0]
        alice.get(reverse("card", args=[question.pk]), {"reveal": 1})
        self.post(alice, reverse("assessment", args=[question.pk]), {"status": "known"})
        self.post(alice, reverse("assessment", args=[question.pk]), {"status": "repeat"})
        self.assertEqual(SelfAssessment.objects.count(), 1)
        self.assertEqual(bob.get(reverse("account")).context["counts"]["repeat"], 0)
        start = self.post(alice, reverse("attempt_start", args=[self.topic.pk]))
        attempt = Attempt.objects.get()
        tasks = list(attempt.tasks.all())
        self.post(alice, reverse("attempt_respond", args=[attempt.pk]), {"task_id": tasks[0].pk, "chosen_key": "1"})
        self.post(alice, reverse("logout"))
        alice.get(reverse("login"))
        self.post(alice, reverse("login"), {"username": "accept_alice", "password": "Test-Acceptance-7294!"})
        self.assertContains(alice.get(start.url), "Вопрос 1")
        self.assertEqual(bob.get(start.url).status_code, 404)
        self.assertEqual(self.post(bob, reverse("attempt_respond", args=[attempt.pk]),
            {"task_id": tasks[1].pk, "chosen_key": "1"}).status_code, 404)
        for question in self.questions:
            delete_entry(LearningQuestion, question.pk)
        delete_entry(Topic, self.topic.pk)
        self.post(alice, reverse("attempt_respond", args=[attempt.pk]), {"task_id": tasks[1].pk, "chosen_key": "2"})
        result = alice.get(reverse("attempt_result", args=[attempt.pk]))
        self.assertContains(result, "50%")
        self.assertContains(result, "Историческое пояснение 1")
        self.assertContains(alice.get(reverse("account")), "Независимые снимки")
        self.assertEqual(AttemptResponse.objects.count(), 2)
        self.assertFalse(SelfAssessment.objects.exists())
        self.assertEqual(get_user_model().objects.count(), 2)
