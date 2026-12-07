from django.urls import path
from . import views

urlpatterns = [
    path("", views.catalog, name="catalog"),
    path("health/", views.health, name="health"),
    path("accounts/signup/", views.signup, name="signup"),
    path("topics/<int:pk>/", views.topic, name="topic"),
    path("topics/<int:pk>/practice/", views.practice, name="practice"),
    path("cards/<int:pk>/", views.card, name="card"),
    path("cards/<int:pk>/mark/", views.mark_card, name="mark_card"),
    path("progress/", views.progress, name="progress"),
    path("topics/<int:pk>/quiz/start/", views.quiz_start, name="quiz_start"),
    path("quiz/<int:pk>/", views.quiz, name="quiz"),
    path("quiz/<int:pk>/answer/", views.quiz_answer, name="quiz_answer"),
    path("quiz/<int:pk>/result/", views.quiz_result, name="quiz_result"),
]
