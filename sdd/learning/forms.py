from django import forms

from .models import SelfAssessment


class CatalogSearchForm(forms.Form):
    q = forms.CharField(label="Найти предмет или тему", required=False, max_length=100,
        widget=forms.TextInput(attrs={"placeholder": "Например, алгебра", "autocomplete": "off"}))


class SelfAssessmentForm(forms.Form):
    status = forms.ChoiceField(choices=SelfAssessment.Status.choices,
        error_messages={"required": "Выберите «Знаю» или «Повторить».",
                        "invalid_choice": "Выберите «Знаю» или «Повторить»."})
