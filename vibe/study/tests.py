from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.db import IntegrityError, close_old_connections, connections, transaction
from django.forms.models import inlineformset_factory
from django.test import Client, TestCase, TransactionTestCase
from django.urls import reverse

from .admin import ChoiceFormSet
from .models import CardProgress, Choice, Question, QuizAttempt, Subject, Topic
from .services import start_quiz, submit_answer


def materials():
    subject = Subject.objects.create(title="Тестовый предмет")
    topic = Topic.objects.create(subject=subject, title="Тестовая тема")
    questions = []
    for number in range(2):
        question = Question.objects.create(topic=topic, text=f"Вопрос {number}",
            answer=f"Ответ {number}", explanation="Объяснение")
        Choice.objects.create(question=question, text="Верно", is_correct=True)
        Choice.objects.create(question=question, text="Неверно")
        questions.append(question)
    return topic, questions


class ApplicationTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = get_user_model().objects.create_user("learner", password="Test-Strong-9473")
        cls.other = get_user_model().objects.create_user("other", password="Test-Strong-9473")
        cls.topic, cls.questions = materials()

    def setUp(self):
        self.client.force_login(self.user)

    def test_public_catalog_search_and_empty_results(self):
        self.client.logout()
        response = self.client.get(reverse("catalog"))
        self.assertContains(response, self.topic.title)
        self.assertNotContains(response, "Ответ 0")
        self.assertContains(self.client.get(reverse("catalog"), {"q": "Тестовая"}), self.topic.title)
        self.assertContains(self.client.get(reverse("catalog"), {"q": "неттакойтемы"}), "Ничего не найдено")

    def test_empty_topic_and_empty_quiz(self):
        topic = Topic.objects.create(subject=self.topic.subject, title="Пустая")
        self.assertContains(self.client.get(reverse("topic", args=[topic.pk])), "Здесь пока нет вопросов")
        self.assertRedirects(self.client.get(reverse("practice", args=[topic.pk])), reverse("topic", args=[topic.pk]))
        self.client.post(reverse("quiz_start", args=[topic.pk]))
        self.assertFalse(QuizAttempt.objects.exists())

    def test_signup_login_and_logout(self):
        self.client.logout()
        response = self.client.post(reverse("signup"), {"username": "newlearner",
            "password1": "Independent-Password-491", "password2": "Independent-Password-491"})
        self.assertRedirects(response, reverse("catalog"))
        self.assertEqual(self.client.get(reverse("progress")).status_code, 200)
        self.assertEqual(self.client.get(reverse("logout")).status_code, 405)
        self.client.post(reverse("logout"))
        self.assertEqual(self.client.get(reverse("progress")).status_code, 302)
        self.assertRedirects(self.client.post(reverse("login"), {"username": "newlearner",
            "password": "Independent-Password-491"}), reverse("catalog"))

    def test_signup_rejects_duplicate_and_weak_password(self):
        self.client.logout()
        self.client.post(reverse("signup"), {"username": "learner", "password1": "123", "password2": "123"})
        self.assertEqual(get_user_model().objects.count(), 2)

    def test_protected_pages_require_login(self):
        self.client.logout()
        for route, args in [("card", [self.questions[0].pk]), ("progress", []),
                            ("practice", [self.topic.pk]), ("quiz", [999])]:
            self.assertEqual(self.client.get(reverse(route, args=args)).status_code, 302)

    def test_reveal_does_not_change_progress(self):
        url = reverse("card", args=[self.questions[0].pk])
        self.assertNotContains(self.client.get(url), "Ответ 0")
        self.assertContains(self.client.get(url, {"show": "1"}), "Ответ 0")
        self.assertFalse(CardProgress.objects.exists())

    def test_mark_update_is_unique_and_user_scoped(self):
        url = reverse("mark_card", args=[self.questions[0].pk])
        self.client.post(url, {"state": "known"})
        self.client.post(url, {"state": "repeat"})
        self.assertEqual(CardProgress.objects.count(), 1)
        self.assertEqual(CardProgress.objects.get(user=self.user).state, "repeat")
        self.client.force_login(self.other)
        page = self.client.get(reverse("progress"))
        self.assertEqual(page.context["repeat"], 0)
        self.assertEqual(page.context["untouched"], 2)
        self.client.post(url, {"state": "known"})
        self.assertEqual(CardProgress.objects.count(), 2)
        self.assertEqual(CardProgress.objects.get(user=self.user).state, "repeat")

    def test_mark_rejects_get_invalid_value_and_missing_card(self):
        url = reverse("mark_card", args=[self.questions[0].pk])
        self.assertEqual(self.client.get(url).status_code, 405)
        self.assertEqual(self.client.post(url, {"state": "made-up"}).status_code, 400)
        self.assertEqual(self.client.post(reverse("mark_card", args=[999]), {"state": "known"}).status_code, 404)
        self.assertFalse(CardProgress.objects.exists())

    def test_progress_database_constraint(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            CardProgress.objects.create(user=self.user, question=self.questions[0], state="invalid")

    def test_quiz_requires_post_to_start_and_answer(self):
        self.assertEqual(self.client.get(reverse("quiz_start", args=[self.topic.pk])).status_code, 405)
        attempt = start_quiz(self.user, self.topic)
        self.assertEqual(self.client.get(reverse("quiz_answer", args=[attempt.pk])).status_code, 405)

    def test_quiz_scores_correct_and_wrong_answers(self):
        self.client.post(reverse("quiz_start", args=[self.topic.pk]))
        attempt = QuizAttempt.objects.get()
        for position, item in enumerate(attempt.items.all()):
            choice = item.correct_choice if position == 0 else next(c["id"] for c in item.choices if c["id"] != item.correct_choice)
            response = self.client.post(reverse("quiz_answer", args=[attempt.pk]), {"item": item.pk, "choice": choice})
            self.assertEqual(response.status_code, 302)
        attempt.refresh_from_db()
        self.assertIsNotNone(attempt.completed_at)
        self.assertEqual(attempt.score, 1)
        page = self.client.get(reverse("quiz_result", args=[attempt.pk]))
        self.assertEqual(page.context["score"], 1)
        self.assertContains(page, "50%")
        self.assertContains(page, "Правильный ответ")

    def test_quiz_rejects_foreign_choice_and_future_question(self):
        attempt = start_quiz(self.user, self.topic)
        first, second = list(attempt.items.all())
        url = reverse("quiz_answer", args=[attempt.pk])
        self.assertEqual(self.client.post(url, {"item": first.pk, "choice": second.correct_choice}).status_code, 400)
        self.assertEqual(self.client.post(url, {"item": first.pk}).status_code, 400)
        self.client.post(url, {"item": second.pk, "choice": second.correct_choice})
        self.assertEqual(attempt.items.filter(selected_choice__isnull=False).count(), 0)
        self.assertRedirects(self.client.get(reverse("quiz_result", args=[attempt.pk])), reverse("quiz", args=[attempt.pk]))

    def test_repeated_answer_cannot_change_score_or_advance_next(self):
        attempt = start_quiz(self.user, self.topic)
        first, second = list(attempt.items.all())
        url = reverse("quiz_answer", args=[attempt.pk])
        self.client.post(url, {"item": first.pk, "choice": first.correct_choice})
        wrong = next(c["id"] for c in first.choices if c["id"] != first.correct_choice)
        self.client.post(url, {"item": first.pk, "choice": wrong})
        self.assertEqual(attempt.score, 1)
        self.assertEqual(attempt.items.filter(selected_choice__isnull=False).count(), 1)
        self.client.post(url, {"item": second.pk, "choice": second.correct_choice})
        self.client.post(url, {"item": second.pk, "choice": wrong})
        self.assertEqual(attempt.score, 2)

    def test_foreign_attempt_is_not_readable_or_writable(self):
        attempt = start_quiz(self.user, self.topic)
        item = attempt.items.first()
        self.client.force_login(self.other)
        for route in ["quiz", "quiz_result"]:
            self.assertEqual(self.client.get(reverse(route, args=[attempt.pk])).status_code, 404)
        self.assertEqual(self.client.post(reverse("quiz_answer", args=[attempt.pk]),
            {"item": item.pk, "choice": item.correct_choice}).status_code, 404)
        self.assertFalse(attempt.items.filter(selected_choice__isnull=False).exists())

    def test_snapshot_survives_material_edits_and_deletion(self):
        attempt = start_quiz(self.user, self.topic)
        items = list(attempt.items.all())
        self.topic.delete()
        for item in items:
            submit_answer(self.user, attempt.pk, item.pk, item.correct_choice)
        self.assertContains(self.client.get(reverse("quiz_result", args=[attempt.pk])), "Вопрос 0")
        self.assertEqual(attempt.score, 2)

    def test_card_only_question_not_in_quiz(self):
        self.questions[0].choices.all().delete()
        attempt = start_quiz(self.user, self.topic)
        self.assertEqual(attempt.items.count(), 1)

    def test_csrf_required_for_state_changes(self):
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.user)
        self.assertEqual(client.post(reverse("mark_card", args=[self.questions[0].pk]), {"state": "known"}).status_code, 403)
        self.assertEqual(client.post(reverse("quiz_start", args=[self.topic.pk])).status_code, 403)

    def test_user_cannot_access_admin(self):
        self.assertEqual(self.client.get(reverse("admin:index")).status_code, 302)

    def test_material_text_is_escaped(self):
        self.questions[0].text = '<script>alert("x")</script>'
        self.questions[0].save()
        page = self.client.get(reverse("topic", args=[self.topic.pk]))
        self.assertNotContains(page, '<script>alert("x")</script>')
        self.assertContains(page, "&lt;script&gt;")

    def test_admin_inline_rejects_multiple_correct_answers(self):
        factory = inlineformset_factory(Question, Choice, formset=ChoiceFormSet,
            fields=["text", "is_correct"], extra=2)
        formset = factory(instance=Question(), data={
            "choices-TOTAL_FORMS": "2", "choices-INITIAL_FORMS": "0",
            "choices-0-text": "A", "choices-0-is_correct": "on",
            "choices-1-text": "B", "choices-1-is_correct": "on",
        }, prefix="choices")
        self.assertFalse(formset.is_valid())
        self.assertIn("ровно один", str(formset.non_form_errors()))

    def test_seed_is_idempotent_and_preserves_edits(self):
        call_command("seed_demo", verbosity=0)
        count = Question.objects.count()
        question = Question.objects.exclude(topic=self.topic).first()
        question.answer = "Исправлено администратором"
        question.save()
        call_command("seed_demo", verbosity=0)
        question.refresh_from_db()
        self.assertEqual(Question.objects.count(), count)
        self.assertEqual(question.answer, "Исправлено администратором")


class ConcurrentQuizTests(TransactionTestCase):
    def test_parallel_duplicate_submissions_only_count_once(self):
        user = get_user_model().objects.create_user("concurrent")
        topic, _ = materials()
        attempt = start_quiz(user, topic)
        item = attempt.items.first()
        barrier = Barrier(2)

        def answer():
            close_old_connections()
            try:
                barrier.wait(timeout=10)
                return submit_answer(user, attempt.pk, item.pk, item.correct_choice)[1]
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(lambda _: answer(), range(2)))
        self.assertCountEqual(results, ["answered", "stale"])
        self.assertEqual(attempt.score, 1)
        self.assertEqual(attempt.items.filter(selected_choice__isnull=False).count(), 1)
