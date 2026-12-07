from django.db import connection
from django.test import TestCase, override_settings
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from assessment.models import Attempt
from .models import AnswerOption, LearningQuestion, SelfAssessment, Subject, Topic


@override_settings(CATALOG_CACHE_ENABLED=False)
class CatalogPageTests(TestCase):
    def materials(self):
        subject = Subject.objects.create(title="Физика", description="Основы")
        first = Topic.objects.create(subject=subject, title="Механика")
        second = Topic.objects.create(subject=subject, title="Оптика")
        question = LearningQuestion.objects.create(topic=first, prompt="Публичный вопрос",
            answer="СЕКРЕТ_ОТВЕТ", explanation="СЕКРЕТ_ПОЯСНЕНИЕ")
        AnswerOption.objects.create(question=question, text="ВАРИАНТ_ПРАВИЛЬНЫЙ", correct=True)
        AnswerOption.objects.create(question=question, text="ВАРИАНТ_НЕВЕРНЫЙ")
        return subject, first, second, question

    def test_empty_catalog_and_counts(self):
        with self.assertNumQueries(1):
            response = self.client.get(reverse("home"))
        self.assertContains(response, "Предметы пока не добавлены")
        self.assertEqual(response.context["topic_count"], 0)
        self.assertEqual(response.context["question_count"], 0)

    def test_subject_without_topics_is_visible(self):
        Subject.objects.create(title="Новый предмет")
        response = self.client.get(reverse("home"))
        self.assertContains(response, "Новый предмет")
        self.assertContains(response, "В этом предмете пока нет тем")

    def test_guest_catalog_counts_questions_without_option_multiplication(self):
        _, topic, _, _ = self.materials()
        response = self.client.get(reverse("home"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["topic_count"], 2)
        self.assertEqual(response.context["question_count"], 1)
        topics = response.context["subjects"][0]["topics"]
        self.assertEqual(next(row["question_count"] for row in topics if row["id"] == topic.pk), 1)
        self.assertContains(response, reverse("topic", args=[topic.pk]))
        self.assertNotContains(response, "СЕКРЕТ_ОТВЕТ")
        self.assertNotContains(response, "ВАРИАНТ_ПРАВИЛЬНЫЙ")

    def test_subject_search_is_case_insensitive_and_trimmed(self):
        self.materials()
        response = self.client.get(reverse("home"), {"q": "  фИЗиКа  "})
        self.assertContains(response, "Механика")
        self.assertContains(response, "Оптика")
        self.assertEqual(response.context["topic_count"], 2)
        self.assertEqual(response.context["query"], "фИЗиКа")

    def test_topic_search_only_includes_matching_topics(self):
        self.materials()
        response = self.client.get(reverse("home"), {"q": "МЕХАН"})
        self.assertContains(response, "Механика")
        self.assertNotContains(response, "Оптика")
        self.assertEqual(response.context["topic_count"], 1)
        self.assertEqual(response.context["question_count"], 1)

    def test_search_subject_without_topics(self):
        Subject.objects.create(title="Пустой предмет")
        response = self.client.get(reverse("home"), {"q": "пустой"})
        self.assertContains(response, "Пустой предмет")
        self.assertContains(response, "В этом предмете пока нет тем")

    def test_missing_query_is_escaped(self):
        response = self.client.get(reverse("home"), {"q": '<script>alert("x")</script>'})
        self.assertContains(response, "Ничего не найдено")
        self.assertNotContains(response, '<script>alert("x")</script>')
        self.assertContains(response, "&lt;script&gt;")

    def test_overlong_query_is_rejected_without_catalog_queries(self):
        with self.assertNumQueries(0):
            response = self.client.get(reverse("home"), {"q": "x" * 101})
        self.assertContains(response, "Проверьте поисковый запрос", status_code=400)

    def test_whitespace_query_returns_catalog(self):
        self.materials()
        response = self.client.get(reverse("home"), {"q": " \t "})
        self.assertEqual(response.context["topic_count"], 2)
        self.assertEqual(response.context["query"], "")

    def test_missing_topic_is_404(self):
        self.assertEqual(self.client.get(reverse("topic", args=[999999])).status_code, 404)

    def test_empty_topic_does_not_create_progress_or_attempt(self):
        _, _, empty, _ = self.materials()
        response = self.client.get(reverse("topic", args=[empty.pk]))
        self.assertContains(response, "В этой теме пока нет вопросов")
        self.assertFalse(Attempt.objects.exists())
        self.assertFalse(SelfAssessment.objects.exists())

    def test_topic_questions_ordered_without_answer_or_options(self):
        _, topic, _, question = self.materials()
        question.position = 2
        question.save()
        earlier = LearningQuestion.objects.create(topic=topic, prompt="Ранний вопрос", answer="Другой ответ", position=0)
        response = self.client.get(reverse("topic", args=[topic.pk]))
        self.assertEqual([row["id"] for row in response.context["questions"]], [earlier.pk, question.pk])
        self.assertContains(response, "Публичный вопрос")
        for value in ["СЕКРЕТ_ОТВЕТ", "СЕКРЕТ_ПОЯСНЕНИЕ", "ВАРИАНТ_ПРАВИЛЬНЫЙ", "Другой ответ"]:
            self.assertNotContains(response, value)

    def test_catalog_has_no_n_plus_one_at_1_and_30_topics(self):
        subject = Subject.objects.create(title="Предмет 00")
        Topic.objects.create(subject=subject, title="Тема 00")
        with CaptureQueriesContext(connection) as small:
            response = self.client.get(reverse("home"))
        self.assertEqual(response.status_code, 200)
        for index in range(1, 30):
            subject = Subject.objects.create(title=f"Предмет {index:02}")
            topic = Topic.objects.create(subject=subject, title=f"Тема {index:02}")
            LearningQuestion.objects.create(topic=topic, prompt="Вопрос", answer="Ответ")
        with CaptureQueriesContext(connection) as large:
            response = self.client.get(reverse("home"))
        self.assertEqual(response.context["topic_count"], 30)
        self.assertEqual(len(small), 2)
        self.assertEqual(len(large), 2)
        with self.assertNumQueries(2):
            self.client.get(reverse("home"), {"q": "Тема"})

    def test_topic_has_no_n_plus_one_at_1_and_30_questions(self):
        _, topic, _, _ = self.materials()
        with self.assertNumQueries(2):
            self.client.get(reverse("topic", args=[topic.pk]))
        for index in range(29):
            LearningQuestion.objects.create(topic=topic, prompt=f"Вопрос {index}", answer="Ответ")
        with self.assertNumQueries(2):
            response = self.client.get(reverse("topic", args=[topic.pk]))
        self.assertEqual(len(response.context["questions"]), 30)

    def test_public_read_pages_reject_post_and_do_not_mutate_data(self):
        _, topic, _, _ = self.materials()
        self.assertEqual(self.client.post(reverse("home")).status_code, 405)
        self.assertEqual(self.client.post(reverse("topic", args=[topic.pk])).status_code, 405)
        self.assertFalse(SelfAssessment.objects.exists())
        self.assertFalse(Attempt.objects.exists())

    def test_material_text_is_escaped(self):
        subject, topic, _, question = self.materials()
        subject.description = '<img src=x onerror="alert(1)">'
        subject.save()
        question.prompt = '<script>alert("q")</script>'
        question.save()
        self.assertNotContains(self.client.get(reverse("home")), '<img src=x')
        response = self.client.get(reverse("topic", args=[topic.pk]))
        self.assertNotContains(response, '<script>alert("q")</script>')
        self.assertContains(response, "&lt;script&gt;")
