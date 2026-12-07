from django.shortcuts import get_object_or_404, render
from django.views.decorators.http import require_GET

from .forms import CatalogSearchForm
from .models import Topic
from .selectors import catalog_snapshot, search_catalog


@require_GET
def catalog(request):
    form = CatalogSearchForm(request.GET)
    if not form.is_valid():
        return render(request, "learning/catalog.html", {"form": form, "invalid_query": True}, status=400)
    query = form.cleaned_data["q"]
    subjects = search_catalog(catalog_snapshot(), query)
    topics = [topic for subject in subjects for topic in subject["topics"]]
    return render(request, "learning/catalog.html", {
        "form": form, "subjects": subjects, "query": query,
        "topic_count": len(topics), "question_count": sum(topic["question_count"] for topic in topics),
    })


@require_GET
def topic(request, pk):
    selected = get_object_or_404(Topic.objects.select_related("subject"), pk=pk)
    questions = list(selected.questions.order_by("position", "pk").values("id", "prompt", "position"))
    return render(request, "learning/topic.html", {"topic": selected, "questions": questions})
