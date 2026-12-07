from django.contrib import admin
from django.contrib.auth import views as auth_views
from django.urls import path

from .views import readiness
from .accounts import account, register
from learning.views import catalog, topic

admin.site.site_header = "Экзаменатор — управление"

urlpatterns = [
    path("", catalog, name="home"),
    path("topics/<int:pk>/", topic, name="topic"),
    path("health/", readiness, name="readiness"),
    path("admin/", admin.site.urls),
    path("accounts/register/", register, name="register"),
    path("accounts/login/", auth_views.LoginView.as_view(template_name="accounts/login.html"), name="login"),
    path("accounts/logout/", auth_views.LogoutView.as_view(), name="logout"),
    path("me/", account, name="account"),
]
