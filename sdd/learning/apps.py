from django.apps import AppConfig


class LearningConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "learning"
    verbose_name = "Учебные материалы"

    def ready(self):
        from . import catalog_cache  # noqa: F401 — register post-commit receiver
