from django.contrib import admin
from django.urls import path

from .views import home, readiness

admin.site.site_header = "Экзаменатор — управление"

urlpatterns = [
    path("", home, name="home"),
    path("health/", readiness, name="readiness"),
    path("admin/", admin.site.urls),
]
