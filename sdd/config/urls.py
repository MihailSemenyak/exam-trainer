from django.contrib import admin
from django.contrib.auth import views as auth_views
from django.urls import path

from .views import home, readiness
from .accounts import account, register

admin.site.site_header = "Экзаменатор — управление"

urlpatterns = [
    path("", home, name="home"),
    path("health/", readiness, name="readiness"),
    path("admin/", admin.site.urls),
    path("accounts/register/", register, name="register"),
    path("accounts/login/", auth_views.LoginView.as_view(template_name="accounts/login.html"), name="login"),
    path("accounts/logout/", auth_views.LogoutView.as_view(), name="logout"),
    path("me/", account, name="account"),
]
