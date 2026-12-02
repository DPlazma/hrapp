"""Top-level /forms/ shareable URLs (mirrors workflows staff form views)."""

from django.urls import path

from workflows import staff_forms

app_name = "staff_forms"

urlpatterns = [
    path("", staff_forms.staff_forms_list, name="list"),
    path("<slug:key>/", staff_forms.staff_form_fill, name="fill"),
]
