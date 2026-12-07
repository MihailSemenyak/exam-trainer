from django.contrib import admin
from django.forms.models import BaseInlineFormSet

from .catalog import active_write, catalog_write
from .models import AnswerOption, LearningQuestion, Subject, Topic
from .services import validate_options


class CatalogAdmin(admin.ModelAdmin):
    """Wrap whole POST, including form validation, inline saves and delete actions."""
    def changeform_view(self, request, object_id=None, form_url="", extra_context=None):
        if request.method == "POST":
            with catalog_write():
                return super().changeform_view(request, object_id, form_url, extra_context)
        return super().changeform_view(request, object_id, form_url, extra_context)

    def delete_view(self, request, object_id, extra_context=None):
        if request.method == "POST":
            with catalog_write():
                return super().delete_view(request, object_id, extra_context)
        return super().delete_view(request, object_id, extra_context)

    def changelist_view(self, request, extra_context=None):
        if request.method == "POST":
            with catalog_write():
                return super().changelist_view(request, extra_context)
        return super().changelist_view(request, extra_context)

    def get_queryset(self, request):
        queryset = super().get_queryset(request)
        if request.method == "POST" and active_write() is not None:
            queryset = queryset.select_for_update(of=("self",))
        return queryset

    def save_model(self, request, obj, form, change):
        super().save_model(request, obj, form, change)
        active_write().touch()

    def delete_model(self, request, obj):
        super().delete_model(request, obj)
        active_write().touch()

    def delete_queryset(self, request, queryset):
        # Epoch is already locked by changelist_view; entity order is deterministic.
        objects = list(queryset.order_by("pk").select_for_update(of=("self",)))
        if not objects:
            return
        super().delete_queryset(request, queryset)
        active_write().touch()


class OptionFormSet(BaseInlineFormSet):
    def clean(self):
        super().clean()
        if any(self.errors):
            return
        options = [{"text": row["text"], "correct": row.get("correct", False),
                    "position": row.get("position", 0)}
                   for form in self.forms
                   if (row := form.cleaned_data) and not row.get("DELETE") and row.get("text")]
        validate_options(options)


class OptionInline(admin.TabularInline):
    model = AnswerOption
    formset = OptionFormSet
    extra = 2
    max_num = 6
    fields = ["text", "position", "correct"]


@admin.register(Subject)
class SubjectAdmin(CatalogAdmin):
    list_display = ["title"]
    search_fields = ["title"]


@admin.register(Topic)
class TopicAdmin(CatalogAdmin):
    list_display = ["title", "subject"]
    list_select_related = ["subject"]
    list_filter = ["subject"]
    search_fields = ["title", "subject__title"]


@admin.register(LearningQuestion)
class QuestionAdmin(CatalogAdmin):
    list_display = ["prompt", "topic", "position"]
    list_select_related = ["topic__subject"]
    list_filter = ["topic__subject", "topic"]
    search_fields = ["prompt", "topic__title"]
    inlines = [OptionInline]
