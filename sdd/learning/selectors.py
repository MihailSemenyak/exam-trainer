"""Read models for catalogue pages; common payload is ready for future caching."""
from django.db.models import Count

from .models import Subject, Topic


def catalog_snapshot():
    from .catalog_cache import read_catalog
    return read_catalog()


def database_snapshot():
    subjects = list(Subject.objects.order_by("title", "pk").values("id", "title", "description"))
    if not subjects:
        return []
    by_id = {subject["id"]: {**subject, "topics": []} for subject in subjects}
    topics = Topic.objects.order_by("title", "pk").values(
        "id", "subject_id", "title", "description").annotate(question_count=Count("questions"))
    for topic in topics:
        # Concurrent deletion/creation may change the catalogue between the two SELECTs.
        if topic["subject_id"] in by_id:
            by_id[topic["subject_id"]]["topics"].append(topic)
    return list(by_id.values())


def search_catalog(subjects, query):
    needle = query.casefold()
    if not needle:
        return subjects
    result = []
    for subject in subjects:
        topics = subject["topics"] if needle in subject["title"].casefold() else [
            topic for topic in subject["topics"] if needle in topic["title"].casefold()]
        if topics or needle in subject["title"].casefold():
            result.append({**subject, "topics": topics})
    return result
