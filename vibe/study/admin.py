from django.contrib import admin
from django.core.exceptions import ValidationError
from django.forms.models import BaseInlineFormSet
from .models import CardProgress, Choice, Question, Subject, Topic

admin.site.site_header = "Экзаменатор — материалы"
admin.site.site_title = "Экзаменатор"


@admin.register(Subject)
class SubjectAdmin(admin.ModelAdmin):
    list_display = ["title"]
    search_fields = ["title"]


@admin.register(Topic)
class TopicAdmin(admin.ModelAdmin):
    list_display = ["title", "subject"]
    list_filter = ["subject"]
    search_fields = ["title"]
    list_select_related = ["subject"]


class ChoiceFormSet(BaseInlineFormSet):
    def clean(self):
        super().clean()
        if any(self.errors):
            return
        active = [form.cleaned_data for form in self.forms
                  if form.cleaned_data and not form.cleaned_data.get("DELETE")
                  and form.cleaned_data.get("text")]
        if active and (len(active) < 2 or sum(bool(row.get("is_correct")) for row in active) != 1):
            raise ValidationError("Для теста добавьте минимум два варианта и ровно один правильный. Без вариантов вопрос используется только как карточка.")


class ChoiceInline(admin.TabularInline):
    model = Choice
    formset = ChoiceFormSet
    extra = 3


@admin.register(Question)
class QuestionAdmin(admin.ModelAdmin):
    inlines = [ChoiceInline]
    list_display = ["text", "topic"]
    list_filter = ["topic__subject", "topic"]
    search_fields = ["text", "answer"]
    list_select_related = ["topic__subject"]


@admin.register(CardProgress)
class ProgressAdmin(admin.ModelAdmin):
    list_display = ["user", "question", "state", "updated_at"]
    list_filter = ["state"]
    list_select_related = ["user", "question"]
