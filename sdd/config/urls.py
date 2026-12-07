from django.contrib import admin
from django.contrib.auth import views as auth_views
from django.urls import path

from .views import readiness
from .accounts import account, register
from learning.views import assessment, card, cards, cards_done, catalog, topic
from assessment import views as test_views

admin.site.site_header = "Экзаменатор — управление"

urlpatterns = [
    path("", catalog, name="home"),
    path("topics/<int:pk>/", topic, name="topic"),
    path("topics/<int:pk>/cards/", cards, name="cards"),
    path("topics/<int:pk>/cards/done/", cards_done, name="cards_done"),
    path("cards/<int:pk>/", card, name="card"),
    path("cards/<int:pk>/assessment/", assessment, name="assessment"),
    path("topics/<int:pk>/attempts/", test_views.start, name="attempt_start"),
    path("attempts/<uuid:pk>/", test_views.step, name="attempt"),
    path("attempts/<uuid:pk>/responses/", test_views.respond, name="attempt_respond"),
    path("attempts/<uuid:pk>/result/", test_views.result, name="attempt_result"),
    path("health/", readiness, name="readiness"),
    path("admin/", admin.site.urls),
    path("accounts/register/", register, name="register"),
    path("accounts/login/", auth_views.LoginView.as_view(template_name="accounts/login.html"), name="login"),
    path("accounts/logout/", auth_views.LogoutView.as_view(), name="logout"),
    path("me/", account, name="account"),
]
