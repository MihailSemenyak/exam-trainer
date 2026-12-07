from django import forms


class CatalogSearchForm(forms.Form):
    q = forms.CharField(label="Найти предмет или тему", required=False, max_length=100,
        widget=forms.TextInput(attrs={"placeholder": "Например, алгебра", "autocomplete": "off"}))
