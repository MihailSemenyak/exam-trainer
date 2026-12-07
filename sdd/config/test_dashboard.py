from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from assessment.models import Attempt, AttemptResponse, AttemptTask
from learning.models import LearningQuestion, SelfAssessment, Subject, Topic


class DashboardTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(username="owner")
        self.other = get_user_model().objects.create_user(username="other")
        subject = Subject.objects.create(title="Предмет")
        self.topic = Topic.objects.create(subject=subject, title="Тема")
        self.questions = [LearningQuestion.objects.create(topic=self.topic, prompt=f"Вопрос {i}", answer="Ответ") for i in range(25)]
        self.client.force_login(self.user)

    def test_only_own_marks_and_unmarked_counts(self):
        SelfAssessment.objects.create(user=self.user, question=self.questions[0], status="known")
        SelfAssessment.objects.create(user=self.other, question=self.questions[1], status="repeat")
        response = self.client.get(reverse("account"), {"user_id": self.other.pk})
        self.assertEqual(response.context["counts"], {"known": 1, "repeat": 0, "unmarked": 24})
        self.assertEqual([m.user_id for m in response.context["marks"]], [self.user.pk])
        self.assertIn("no-store", response.headers["Cache-Control"])

    def test_independent_pagination_20_and_empty_states(self):
        self.assertContains(self.client.get(reverse("account")), "Вы пока не отмечали карточки")
        for question in self.questions:
            SelfAssessment.objects.create(user=self.user, question=question, status="repeat")
            Attempt.objects.create(user=self.user, topic_label="Моя тема")
        response = self.client.get(reverse("account"))
        self.assertEqual((len(response.context["marks"]), len(response.context["attempts"])), (20, 20))
        response = self.client.get(reverse("account"), {"marks_page": 2, "attempts_page": 2})
        self.assertEqual((len(response.context["marks"]), len(response.context["attempts"])), (5, 5))
        self.assertEqual(self.client.get(reverse("account"), {"marks_page": "bad"}).status_code, 200)

    def test_owned_attempt_results_and_resume_survive_login(self):
        attempt = Attempt.objects.create(user=self.user, topic=self.topic, topic_label="История моей темы")
        task = AttemptTask.objects.create(attempt=attempt, ordinal=1, prompt_copy="Q",
            options=[{"key": "1", "text": "A"}, {"key": "2", "text": "B"}], correct_key="1")
        foreign = Attempt.objects.create(user=self.other, topic_label="ЧУЖАЯ_ИСТОРИЯ")
        response = self.client.get(reverse("account"))
        self.assertContains(response, reverse("attempt", args=[attempt.pk]))
        self.assertNotContains(response, "ЧУЖАЯ_ИСТОРИЯ")
        self.assertEqual(self.client.get(reverse("attempt", args=[foreign.pk])).status_code, 404)
        self.client.logout()
        self.client.force_login(self.user)
        self.assertContains(self.client.get(reverse("attempt", args=[attempt.pk])), "Q")
        AttemptResponse.objects.create(task=task, chosen_key="1", correct=True)
        attempt.finished_at = timezone.now()
        attempt.save()
        response = self.client.get(reverse("account"))
        self.assertContains(response, "100%")
        self.assertContains(response, reverse("attempt_result", args=[attempt.pk]))
