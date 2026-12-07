from concurrent.futures import ThreadPoolExecutor
from threading import Event
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.db import connection, connections
from django.test import TransactionTestCase

from learning.models import AnswerOption, CatalogEpoch, LearningQuestion, Subject, Topic
from learning.services import delete_entry, save_question
from .models import Attempt, AttemptTask
from .services import EmptyTopic, create_attempt


class SnapshotTests(TransactionTestCase):
    def setUp(self):
        CatalogEpoch.objects.get_or_create(pk=1)
        self.user = get_user_model().objects.create_user(username="snapshot")
        self.subject = Subject.objects.create(title="Математика")
        self.topic = Topic.objects.create(subject=self.subject, title="Пределы")
        self.question = save_question(topic_id=self.topic.pk, prompt="Старый вопрос", answer="Ответ",
            explanation="Старое пояснение", options=[{"text": "Да", "correct": True}, {"text": "Нет"}])

    def test_snapshot_is_independent_and_new_attempt_uses_edits(self):
        attempt = create_attempt(user=self.user, topic_id=self.topic.pk)
        task = attempt.tasks.get()
        before = (task.prompt_copy, task.options, task.correct_key, task.explanation_copy)
        save_question(pk=self.question.pk, topic_id=self.topic.pk, prompt="Новый вопрос", answer="Новый",
            options=[{"text": "Другой", "correct": True}, {"text": "Ещё"}])
        new = create_attempt(user=self.user, topic_id=self.topic.pk)
        self.assertEqual(new.tasks.get().prompt_copy, "Новый вопрос")
        delete_entry(LearningQuestion, self.question.pk)
        delete_entry(Topic, self.topic.pk)
        task.refresh_from_db()
        attempt.refresh_from_db()
        self.assertIsNone(task.source_id)
        self.assertIsNone(attempt.topic_id)
        self.assertEqual(before, (task.prompt_copy, task.options, task.correct_key, task.explanation_copy))
        self.assertIn("Пределы", attempt.topic_label)

    def test_empty_invalid_and_card_only_are_excluded(self):
        LearningQuestion.objects.create(topic=self.topic, prompt="Карточка", answer="Ответ")
        invalid = LearningQuestion.objects.create(topic=self.topic, prompt="Испорчен", answer="Ответ")
        AnswerOption.objects.create(question=invalid, text="Один", correct=True)
        self.assertEqual(create_attempt(user=self.user, topic_id=self.topic.pk).tasks.count(), 1)
        delete_entry(LearningQuestion, self.question.pk)
        with self.assertRaises(EmptyTopic):
            create_attempt(user=self.user, topic_id=self.topic.pk)
        self.assertEqual(Attempt.objects.count(), 1)

    def test_task_write_failure_rolls_back_whole_attempt(self):
        with patch.object(AttemptTask, "save", side_effect=RuntimeError("probe")):
            with self.assertRaises(RuntimeError):
                create_attempt(user=self.user, topic_id=self.topic.pk)
        self.assertFalse(Attempt.objects.exists())

    def test_snapshot_holds_writer_until_consistent_copy_is_saved(self):
        copied, writer_started = Event(), Event()
        original_save = AttemptTask.save

        def delayed_save(task, *args, **kwargs):
            self.assertEqual(connection.vendor, "postgresql")
            with connection.cursor() as cursor:
                cursor.execute("SHOW transaction_isolation")
                self.assertEqual(cursor.fetchone()[0], "repeatable read")
            copied.set()
            self.assertTrue(writer_started.wait(10))
            return original_save(task, *args, **kwargs)

        def writer():
            try:
                self.assertTrue(copied.wait(10))
                writer_started.set()
                save_question(pk=self.question.pk, topic_id=self.topic.pk, prompt="После", answer="После",
                    options=[{"text": "После", "correct": True}, {"text": "Нет"}])
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=1) as pool, patch.object(AttemptTask, "save", delayed_save):
            future = pool.submit(writer)
            attempt = create_attempt(user=self.user, topic_id=self.topic.pk)
            future.result(timeout=20)
        self.assertEqual(attempt.tasks.get().prompt_copy, "Старый вопрос")
        self.assertEqual(attempt.tasks.get().options[0]["text"], "Да")
        self.question.refresh_from_db()
        self.assertEqual(self.question.prompt, "После")
