from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

from django.contrib.auth import get_user_model
from django.db import connections
from django.test import Client, TransactionTestCase
from django.urls import reverse

from learning.models import CatalogEpoch, Subject, Topic
from learning.services import save_question
from .models import Attempt, AttemptResponse
from .services import create_attempt, percentage, submit_answer


class AttemptFlowTests(TransactionTestCase):
    def setUp(self):
        CatalogEpoch.objects.get_or_create(pk=1)
        self.user = get_user_model().objects.create_user(username="test_owner")
        self.other = get_user_model().objects.create_user(username="other")
        subject = Subject.objects.create(title="Тест")
        self.topic = Topic.objects.create(subject=subject, title="Тема")
        for i in range(2):
            save_question(topic_id=self.topic.pk, prompt=f"Вопрос {i}", answer="Ответ",
                explanation="СЕКРЕТ_ПОЯСНЕНИЯ", position=i,
                options=[{"text": f"Да {i}", "correct": True}, {"text": f"Нет {i}"}])
        self.attempt = create_attempt(user=self.user, topic_id=self.topic.pk)
        self.tasks = list(self.attempt.tasks.all())
        self.client.force_login(self.user)

    def url(self, name="attempt"):
        return reverse(name, args=[self.attempt.pk])

    def answer(self, task=None, key="1", client=None):
        return (client or self.client).post(self.url("attempt_respond"),
            {"task_id": (task or self.tasks[0]).pk, "chosen_key": key})

    def test_correct_incorrect_finish_and_review(self):
        self.assertEqual(self.answer().status_code, 302)
        self.assertEqual(self.answer(self.tasks[1], "2").status_code, 302)
        self.attempt.refresh_from_db()
        self.assertIsNotNone(self.attempt.finished_at)
        result = self.client.get(self.url("attempt_result"))
        self.assertEqual((result.context["correct"], result.context["total"], result.context["percent"]), (1, 2, 50))
        self.assertContains(result, "СЕКРЕТ_ПОЯСНЕНИЯ")
        self.assertEqual(self.client.get(self.url()).url, self.url("attempt_result"))

    def test_step_omits_private_key_and_explanation_and_result_redirects(self):
        response = self.client.get(self.url())
        self.assertNotContains(response, "correct_key")
        self.assertNotContains(response, "СЕКРЕТ_ПОЯСНЕНИЯ")
        self.assertEqual(set(response.context["task"]), {"id", "ordinal", "prompt", "options"})
        self.assertIn("no-store", response.headers["Cache-Control"])
        self.assertEqual(self.client.get(self.url("attempt_result")).url, self.url())

    def test_future_foreign_missing_and_invalid_option_do_not_write(self):
        for task_id, key in [(self.tasks[1].pk, "1"), (999999, "1"), (self.tasks[0].pk, "foreign")]:
            response = self.client.post(self.url("attempt_respond"), {"task_id": task_id, "chosen_key": key})
            self.assertEqual(response.status_code, 400)
        self.assertEqual(self.client.post(self.url("attempt_respond"), {}).status_code, 400)
        self.assertEqual(self.client.post(self.url("attempt_respond"), {"task_id": self.tasks[0].pk, "chosen_key": ["1", "2"]}).status_code, 400)
        self.assertFalse(AttemptResponse.objects.exists())

    def test_repeat_is_stale_not_next_answer_even_with_changed_key(self):
        self.answer()
        self.answer(key="2")
        self.assertEqual(AttemptResponse.objects.count(), 1)
        self.assertTrue(AttemptResponse.objects.get().correct)
        self.assertFalse(AttemptResponse.objects.filter(task=self.tasks[1]).exists())
        self.answer(self.tasks[1])
        self.answer(self.tasks[1], "2")
        self.assertEqual(AttemptResponse.objects.count(), 2)

    def test_ownership_guest_and_csrf(self):
        other = Client()
        other.force_login(self.other)
        for name in ["attempt", "attempt_result"]:
            self.assertEqual(other.get(self.url(name)).status_code, 404)
        self.assertEqual(self.answer(client=other).status_code, 404)
        csrf = Client(enforce_csrf_checks=True)
        csrf.force_login(self.user)
        self.assertEqual(self.answer(client=csrf).status_code, 403)
        self.assertEqual(csrf.post(reverse("attempt_start", args=[self.topic.pk])).status_code, 403)
        guest = Client()
        self.assertEqual(guest.get(self.url()).status_code, 302)
        self.assertFalse(AttemptResponse.objects.exists())

    def test_methods_and_empty_start(self):
        start = reverse("attempt_start", args=[self.topic.pk])
        self.assertEqual(self.client.get(start).status_code, 405)
        self.assertEqual(self.client.get(self.url("attempt_respond")).status_code, 405)
        self.assertEqual(self.client.post(self.url()).status_code, 405)
        empty = Topic.objects.create(subject=self.topic.subject, title="Пусто")
        self.assertContains(self.client.post(reverse("attempt_start", args=[empty.pk])), "Тест пока недоступен")
        self.assertEqual(Attempt.objects.count(), 1)
        response = self.client.post(start)
        self.assertEqual(response.status_code, 302)
        self.assertEqual(Attempt.objects.count(), 2)

    def test_percentage_half_up(self):
        self.assertEqual(percentage(1, 8), 13)
        self.assertEqual(percentage(5, 8), 63)
        self.assertEqual(percentage(0, 0), 0)

    def test_parallel_answers_take_only_one_and_do_not_advance_twice(self):
        barrier = Barrier(2)

        def answer(key):
            try:
                actor = get_user_model().objects.get(pk=self.user.pk)
                barrier.wait(timeout=10)
                submit_answer(user=actor, attempt_id=self.attempt.pk, task_id=self.tasks[0].pk, chosen_key=key)
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=2) as pool:
            jobs = [pool.submit(answer, key) for key in ["1", "2"]]
            for job in jobs:
                job.result(timeout=20)
        self.assertEqual(AttemptResponse.objects.count(), 1)
        self.assertEqual(AttemptResponse.objects.get().task_id, self.tasks[0].pk)
        self.attempt.refresh_from_db()
        self.assertIsNone(self.attempt.finished_at)
