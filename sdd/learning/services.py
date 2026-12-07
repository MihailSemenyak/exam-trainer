"""Validated catalogue writes; HTTP authorization belongs to each caller."""
from django.core.exceptions import ValidationError

from .catalog import catalog_write
from .models import AnswerOption, LearningQuestion, Subject, Topic


def validate_options(options):
    if not isinstance(options, (list, tuple)):
        raise ValidationError("Передайте полный список вариантов.")
    if options and (not 2 <= len(options) <= 6):
        raise ValidationError("Нужно от 2 до 6 вариантов либо ни одного для карточки.")
    normalized = []
    for index, value in enumerate(options):
        if not isinstance(value, dict) or set(value) - {"text", "position", "correct"}:
            raise ValidationError("Недопустимые поля варианта.")
        text = value.get("text")
        correct = value.get("correct", False)
        position = value.get("position", index)
        if not isinstance(text, str) or not text.strip() or len(text.strip()) > 500:
            raise ValidationError("Текст варианта должен содержать от 1 до 500 символов.")
        if not isinstance(correct, bool):
            raise ValidationError("Признак правильности должен быть логическим.")
        if isinstance(position, bool) or not isinstance(position, int) or position < 0:
            raise ValidationError("Позиция должна быть неотрицательным целым числом.")
        normalized.append({"text": text.strip(), "correct": correct, "position": position})
    if normalized and sum(option["correct"] for option in normalized) != 1:
        raise ValidationError("Отметьте ровно один правильный вариант.")
    return normalized


def _save_entry(model, pk, fields):
    with catalog_write() as write:
        obj = model.objects.select_for_update().get(pk=pk) if pk is not None else model()
        for field, value in fields.items():
            setattr(obj, field, value)
        obj.full_clean()
        obj.save()
        write.touch()
        return obj


def save_subject(*, title, description="", pk=None):
    return _save_entry(Subject, pk, {"title": title, "description": description})


def save_topic(*, subject_id, title, description="", pk=None):
    return _save_entry(Topic, pk, {"subject_id": subject_id, "title": title, "description": description})


def save_question(*, topic_id, prompt, answer, options, explanation="", position=0, pk=None):
    """Replace the full option set; old attempt snapshots do not depend on these IDs."""
    with catalog_write():
        normalized = validate_options(options)
        question = _save_entry(LearningQuestion, pk, {"topic_id": topic_id, "prompt": prompt,
            "answer": answer, "explanation": explanation, "position": position})
        question.options.all().delete()
        for option in normalized:
            AnswerOption.objects.create(question=question, **option)
        return question


def delete_entry(model, pk):
    if model not in {Subject, Topic, LearningQuestion}:
        raise ValueError("Unsupported catalogue model")
    with catalog_write() as write:
        obj = model.objects.select_for_update().get(pk=pk)
        result = obj.delete()
        write.touch()
        return result
