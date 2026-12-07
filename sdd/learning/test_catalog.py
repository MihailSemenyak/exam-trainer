from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import connections, transaction
from django.db.models.deletion import ProtectedError
from django.test import Client, TestCase, TransactionTestCase
from django.urls import reverse

from .catalog import active_write, catalog_committed, catalog_write
from .models import AnswerOption, CatalogEpoch, LearningQuestion, Subject, Topic
from .services import delete_entry, save_question, save_subject, save_topic


def revision():
    return CatalogEpoch.objects.get(pk=1).revision


def valid_options(count=2):
    return [{"text": f"Вариант {i}", "correct": i == 0, "position": i} for i in range(count)]


class CatalogServiceTests(TestCase):
    def setUp(self):
        self.subject = Subject.objects.create(title="Предмет")
        self.topic = Topic.objects.create(subject=self.subject, title="Тема")

    def save_question(self, options, **kwargs):
        return save_question(topic_id=self.topic.pk, prompt="Вопрос", answer="Ответ", options=options, **kwargs)

    def test_create_and_replace_full_option_set(self):
        question = self.save_question([])
        self.assertEqual(revision(), 1)
        self.save_question(valid_options(), pk=question.pk)
        self.assertEqual(question.options.count(), 2)
        self.assertEqual(revision(), 2)
        self.save_question(valid_options(6), pk=question.pk)
        self.assertEqual(question.options.count(), 6)
        self.assertEqual(question.options.filter(correct=True).count(), 1)
        self.assertEqual(revision(), 3)

    def test_invalid_option_sets_do_not_write_or_bump_revision(self):
        invalid = [valid_options(1), valid_options(7),
                   [{"text": "A"}, {"text": "B"}],
                   [{"text": "A", "correct": True}, {"text": "B", "correct": True}],
                   [{"text": "A", "correct": "false"}, {"text": "B"}],
                   [{"text": " ", "correct": True}, {"text": "B"}],
                   [{"text": "A", "correct": True, "position": -1}, {"text": "B"}],
                   [{"text": "A", "correct": True, "id": 9}, {"text": "B"}]]
        for options in invalid:
            with self.subTest(options=options), self.assertRaises(ValidationError):
                self.save_question(options)
        self.assertFalse(LearningQuestion.objects.exists())
        self.assertFalse(AnswerOption.objects.exists())
        self.assertEqual(revision(), 0)
        self.assertIsNone(active_write())

    def test_invalid_edit_preserves_question_and_existing_options(self):
        question = self.save_question(valid_options())
        before = list(question.options.values())
        with self.assertRaises(ValidationError):
            save_question(topic_id=self.topic.pk, pk=question.pk, prompt="Изменено", answer=" ", options=[])
        question.refresh_from_db()
        self.assertEqual(question.prompt, "Вопрос")
        self.assertEqual(list(question.options.values()), before)
        self.assertEqual(revision(), 1)

    def test_service_deletion_protects_containers(self):
        question = self.save_question([])
        for model, pk in [(Subject, self.subject.pk), (Topic, self.topic.pk)]:
            with self.assertRaises(ProtectedError):
                delete_entry(model, pk)
        self.assertEqual(revision(), 1)
        delete_entry(LearningQuestion, question.pk)
        delete_entry(Topic, self.topic.pk)
        delete_entry(Subject, self.subject.pk)
        self.assertEqual(revision(), 4)

    def test_option_write_failure_restores_parent_options_and_epoch(self):
        question = self.save_question(valid_options())
        before = list(question.options.values())
        with patch("learning.services.AnswerOption.objects.create", side_effect=RuntimeError("write failure")):
            with self.assertRaises(RuntimeError):
                save_question(pk=question.pk, topic_id=self.topic.pk, prompt="Changed",
                              answer="Changed answer", options=valid_options(3))
        question.refresh_from_db()
        self.assertEqual(question.prompt, "Вопрос")
        self.assertEqual(list(question.options.values()), before)
        self.assertEqual(revision(), 1)

    def test_subject_topic_services_validate_and_update(self):
        subject = save_subject(title="Новый")
        topic = save_topic(subject_id=subject.pk, title="Новая")
        save_topic(pk=topic.pk, subject_id=subject.pk, title="Обновлено")
        topic.refresh_from_db()
        self.assertEqual(topic.title, "Обновлено")
        self.assertEqual(revision(), 3)
        with self.assertRaises(ValidationError):
            save_subject(title="Новый")
        self.assertEqual(revision(), 3)


class CatalogTransactionTests(TransactionTestCase):
    def setUp(self):
        CatalogEpoch.objects.get_or_create(pk=1, defaults={"revision": 0})
        self.events = []

        def receive(sender, **kwargs):
            self.events.append((kwargs["previous_revision"], kwargs["revision"],
                                connections["default"].in_atomic_block))

        self.receive = receive
        catalog_committed.connect(receive, weak=False)

    def tearDown(self):
        catalog_committed.disconnect(self.receive)

    def test_commit_event_is_deferred_to_outer_commit(self):
        with transaction.atomic():
            save_subject(title="Committed")
            self.assertEqual(revision(), 1)
            self.assertEqual(self.events, [])
        self.assertEqual(self.events, [(0, 1, False)])
        self.assertIsNone(active_write())

    def test_outer_rollback_reverts_data_epoch_and_callback(self):
        with self.assertRaises(RuntimeError):
            with transaction.atomic():
                save_subject(title="Rollback")
                raise RuntimeError("rollback")
        self.assertFalse(Subject.objects.exists())
        self.assertEqual(revision(), 0)
        self.assertEqual(self.events, [])

    def test_nested_savepoint_rollback_clears_dirty_state(self):
        with catalog_write():
            try:
                with catalog_write():
                    save_subject(title="Discard")
                    raise RuntimeError("nested rollback")
            except RuntimeError:
                pass
        self.assertFalse(Subject.objects.exists())
        self.assertEqual(revision(), 0)
        self.assertEqual(self.events, [])

    def test_nested_rollback_preserves_successful_outer_write(self):
        with catalog_write():
            save_subject(title="Keep")
            try:
                with catalog_write():
                    save_subject(title="Discard")
                    raise RuntimeError("nested rollback")
            except RuntimeError:
                pass
            save_subject(title="Keep too")
        self.assertEqual(Subject.objects.count(), 2)
        self.assertEqual(revision(), 1)
        self.assertEqual(self.events, [(0, 1, False)])

    def test_external_savepoint_rollback_does_not_leave_revision_or_callback(self):
        with catalog_write():
            try:
                with transaction.atomic():
                    save_subject(title="Discard")
                    raise RuntimeError("plain atomic rollback")
            except RuntimeError:
                pass
        self.assertEqual(revision(), 0)
        self.assertFalse(Subject.objects.exists())
        self.assertEqual(self.events, [])

    def test_explicit_rollback_flag_and_subsequent_write(self):
        with catalog_write():
            with transaction.atomic():
                save_subject(title="Discard")
                transaction.set_rollback(True)
            save_subject(title="Keep")
        self.assertEqual(list(Subject.objects.values_list("title", flat=True)), ["Keep"])
        self.assertEqual(revision(), 1)
        self.assertEqual(self.events, [(0, 1, False)])

    def test_other_connection_sees_old_generation_until_commit(self):
        def read_revision():
            try:
                return revision()
            finally:
                connections.close_all()

        with transaction.atomic():
            save_subject(title="Pending")
            with ThreadPoolExecutor(max_workers=1) as pool:
                self.assertEqual(pool.submit(read_revision).result(timeout=10), 0)
        self.assertEqual(revision(), 1)

    def test_parallel_writers_do_not_lose_revision_updates(self):
        barrier = Barrier(2)

        def write(index):
            try:
                barrier.wait(timeout=10)
                return save_subject(title=f"Concurrent {index}").pk
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(write, range(2)))
        self.assertEqual(len(set(results)), 2)
        self.assertEqual(revision(), 2)


class CatalogAdminTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = get_user_model().objects.create_superuser("catalogadmin", password="Only-Tests-9283")
        cls.subject = Subject.objects.create(title="Админский предмет")
        cls.topic = Topic.objects.create(subject=cls.subject, title="Админская тема")

    def setUp(self):
        self.client.force_login(self.admin)

    def question_data(self, options, question=None, deleted=()):
        initial = list(question.options.all()) if question else []
        data = {"topic": self.topic.pk, "prompt": "Новый вопрос", "answer": "Ответ",
                "explanation": "", "position": 0, "options-TOTAL_FORMS": str(len(options)),
                "options-INITIAL_FORMS": str(len(initial)), "options-MIN_NUM_FORMS": "0",
                "options-MAX_NUM_FORMS": "6", "_save": "Сохранить"}
        for index, option in enumerate(options):
            prefix = f"options-{index}-"
            data[prefix + "text"] = option["text"]
            data[prefix + "position"] = option.get("position", index)
            if option.get("correct"):
                data[prefix + "correct"] = "on"
            if index < len(initial):
                data[prefix + "id"] = initial[index].pk
            if index in deleted:
                data[prefix + "DELETE"] = "on"
        return data

    def add_question(self, options):
        return self.client.post(reverse("admin:learning_learningquestion_add"), self.question_data(options))

    def test_valid_inline_add_and_edit_bump_once_per_post(self):
        self.assertEqual(self.add_question(valid_options()).status_code, 302)
        question = LearningQuestion.objects.get()
        self.assertEqual(question.options.count(), 2)
        self.assertEqual(revision(), 1)
        response = self.client.post(reverse("admin:learning_learningquestion_change", args=[question.pk]),
                                   self.question_data(valid_options(), question))
        self.assertEqual(response.status_code, 302)
        self.assertEqual(revision(), 2)

    def test_invalid_inline_does_not_save_parent_or_revision(self):
        for options in [valid_options(1), valid_options(7),
                        [{"text": "A"}, {"text": "B"}],
                        [{"text": "A", "correct": True}, {"text": "B", "correct": True}]]:
            with self.subTest(options=options):
                response = self.add_question(options)
                self.assertEqual(response.status_code, 200)
        self.assertFalse(LearningQuestion.objects.exists())
        self.assertEqual(revision(), 0)

    def test_deleted_inline_rows_are_excluded_from_validation(self):
        self.add_question(valid_options(3))
        question = LearningQuestion.objects.get()
        data = self.question_data(valid_options(3), question, deleted=(0,))
        data.pop("options-0-correct")
        data["options-1-correct"] = "on"
        response = self.client.post(reverse("admin:learning_learningquestion_change", args=[question.pk]), data)
        self.assertEqual(response.status_code, 302)
        self.assertEqual(question.options.count(), 2)
        self.assertEqual(question.options.filter(correct=True).count(), 1)
        self.assertEqual(revision(), 2)

    def test_deleting_one_of_two_options_is_rejected(self):
        self.add_question(valid_options())
        question = LearningQuestion.objects.get()
        response = self.client.post(reverse("admin:learning_learningquestion_change", args=[question.pk]),
                                   self.question_data(valid_options(), question, deleted=(1,)))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(question.options.count(), 2)
        self.assertEqual(revision(), 1)

    def test_card_only_question_and_bulk_delete(self):
        self.assertEqual(self.add_question([]).status_code, 302)
        question = LearningQuestion.objects.get()
        response = self.client.post(reverse("admin:learning_learningquestion_changelist"),
            {"action": "delete_selected", "_selected_action": [question.pk], "post": "yes"})
        self.assertEqual(response.status_code, 302)
        self.assertFalse(LearningQuestion.objects.exists())
        self.assertEqual(revision(), 2)

    def test_subject_topic_writes_and_single_delete(self):
        self.assertEqual(self.client.post(reverse("admin:learning_subject_add"),
            {"title": "Новый предмет", "description": "", "_save": "Сохранить"}).status_code, 302)
        subject = Subject.objects.get(title="Новый предмет")
        self.assertEqual(self.client.post(reverse("admin:learning_topic_add"),
            {"subject": subject.pk, "title": "Новая тема", "description": "", "_save": "Сохранить"}).status_code, 302)
        topic = Topic.objects.get(subject=subject)
        self.assertEqual(self.client.post(reverse("admin:learning_topic_delete", args=[topic.pk]),
            {"post": "yes"}).status_code, 302)
        self.assertEqual(revision(), 3)

    def test_bulk_delete_of_missing_selection_does_not_bump_epoch(self):
        self.client.post(reverse("admin:learning_learningquestion_changelist"),
            {"action": "delete_selected", "_selected_action": [999999], "post": "yes"})
        self.assertEqual(revision(), 0)

    def test_protected_subject_delete_does_not_bump_epoch(self):
        response = self.client.post(reverse("admin:learning_subject_delete", args=[self.subject.pk]), {"post": "yes"})
        self.assertEqual(response.status_code, 200)
        self.assertTrue(Subject.objects.filter(pk=self.subject.pk).exists())
        self.assertEqual(revision(), 0)

    def test_save_formset_exception_rolls_back_parent_and_epoch(self):
        with patch("learning.admin.QuestionAdmin.save_formset", side_effect=RuntimeError("injected failure")):
            with self.assertRaises(RuntimeError):
                self.add_question(valid_options())
        self.assertFalse(LearningQuestion.objects.exists())
        self.assertEqual(revision(), 0)

    def test_staff_without_permissions_cannot_write(self):
        staff = get_user_model().objects.create_user("limited", is_staff=True)
        self.client.force_login(staff)
        self.assertEqual(self.add_question(valid_options()).status_code, 403)
        self.assertFalse(LearningQuestion.objects.exists())
        self.assertEqual(revision(), 0)

    def test_csrf_required_for_admin_post(self):
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.admin)
        self.assertEqual(client.post(reverse("admin:learning_subject_add"),
            {"title": "Без CSRF"}).status_code, 403)
        self.assertEqual(revision(), 0)
