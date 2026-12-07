from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.contrib.auth.forms import UserCreationForm
from django.contrib.sessions.models import Session
from django.db import IntegrityError
from django.test import Client, TestCase
from django.urls import reverse


class AccountTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.password = "Strong-Learning-Password-952"
        cls.user = get_user_model().objects.create_user("learner", password=cls.password)
        cls.other = get_user_model().objects.create_user("other", password=cls.password)

    def registration(self, **overrides):
        return {"username": "newlearner", "password1": self.password,
                "password2": self.password, **overrides}

    def test_registration_hashes_password_and_does_not_grant_privileges(self):
        response = self.client.post(reverse("register"), self.registration(
            is_staff="on", is_superuser="on", user_permissions=[1], groups=[1]))
        self.assertRedirects(response, reverse("account"))
        user = get_user_model().objects.get(username="newlearner")
        self.assertTrue(user.check_password(self.password))
        self.assertNotEqual(user.password, self.password)
        self.assertFalse(user.is_staff or user.is_superuser)
        self.assertFalse(user.user_permissions.exists() or user.groups.exists())
        self.assertEqual(int(self.client.session["_auth_user_id"]), user.pk)
        self.assertTrue(response.cookies["sessionid"]["httponly"])
        self.assertEqual(response.cookies["sessionid"]["samesite"], "Lax")

    def test_registration_rejects_duplicate_weak_mismatched_and_invalid_names(self):
        cases = [self.registration(username="learner"),
                 self.registration(password1="123", password2="123"),
                 self.registration(password2="Mismatch-9834"),
                 self.registration(username="<script>"), self.registration(username="")]
        for data in cases:
            with self.subTest(data=data):
                response = self.client.post(reverse("register"), data)
                self.assertEqual(response.status_code, 200)
                self.assertTrue(response.context["form"].errors)
        self.assertEqual(get_user_model().objects.count(), 2)
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_registration_get_does_not_create_account(self):
        self.assertEqual(self.client.get(reverse("register")).status_code, 200)
        self.assertEqual(get_user_model().objects.count(), 2)

    def test_authenticated_registration_does_not_switch_user(self):
        self.client.force_login(self.user)
        self.assertRedirects(self.client.post(reverse("register"), self.registration()), reverse("account"))
        self.assertEqual(get_user_model().objects.count(), 2)
        self.assertEqual(int(self.client.session["_auth_user_id"]), self.user.pk)

    def test_duplicate_race_after_validation_is_a_form_error(self):
        # Simulate the validation/insert window; PostgreSQL enforces the real UNIQUE constraint.
        with patch.object(UserCreationForm, "clean_username", return_value="learner"), \
             patch.object(UserCreationForm, "validate_unique", return_value=None):
            response = self.client.post(reverse("register"), self.registration())
        self.assertEqual(response.status_code, 200)
        self.assertIn("username", response.context["form"].errors)
        self.assertEqual(get_user_model().objects.count(), 2)

    def test_unrelated_integrity_error_is_not_hidden_as_duplicate(self):
        with patch.object(UserCreationForm, "save", side_effect=IntegrityError("injected")):
            with self.assertRaises(IntegrityError):
                self.client.post(reverse("register"), self.registration())
        self.assertFalse(get_user_model().objects.filter(username="newlearner").exists())

    def test_login_rotates_session_and_accepts_safe_next(self):
        session = self.client.session
        session["before_login"] = True
        session.save()
        old_key = session.session_key
        response = self.client.post(reverse("login"), {"username": "learner", "password": self.password,
                                                       "next": "/me/?section=account"})
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.url, "/me/?section=account")
        self.assertNotEqual(self.client.session.session_key, old_key)
        self.assertFalse(Session.objects.filter(session_key=old_key).exists())

    def test_login_rejects_external_and_malformed_next(self):
        for target in ["https://outside.invalid/", "//outside.invalid/", "///outside.invalid/",
                       "\\\\outside.invalid/", "http://testserver:8002/", "javascript:alert(1)"]:
            with self.subTest(target=target):
                client = Client()
                response = client.post(reverse("login"), {"username": "learner", "password": self.password,
                                                          "next": target})
                self.assertEqual(response.status_code, 302)
                self.assertEqual(response.url, reverse("account"))

    def test_wrong_password_and_inactive_user_cannot_login(self):
        response = self.client.post(reverse("login"), {"username": "learner", "password": "wrong"})
        self.assertEqual(response.status_code, 200)
        self.assertNotIn("_auth_user_id", self.client.session)
        self.user.is_active = False
        self.user.save()
        response = self.client.post(reverse("login"), {"username": "learner", "password": self.password})
        self.assertEqual(response.status_code, 200)
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_protected_account_redirects_guest_and_returns_after_login(self):
        response = self.client.get(reverse("account"))
        self.assertRedirects(response, reverse("login") + "?next=/me/")
        self.assertIn("no-store", response.headers["Cache-Control"])
        response = self.client.post(reverse("login") + "?next=/me/", {"username": "learner", "password": self.password})
        self.assertRedirects(response, reverse("account"))

    def test_accounts_are_isolated_and_not_cacheable(self):
        self.client.force_login(self.user)
        other_client = Client()
        other_client.force_login(self.other)
        response = self.client.get(reverse("account"), {"user": self.other.pk})
        self.assertContains(response, "learner")
        self.assertNotContains(response, ">other<")
        self.assertIn("no-store", response.headers["Cache-Control"])
        self.assertContains(other_client.get(reverse("account")), "other")

    def test_normal_user_cannot_access_admin_or_change_material(self):
        self.client.force_login(self.user)
        self.assertEqual(self.client.get(reverse("admin:index")).status_code, 302)
        self.assertEqual(self.client.post(reverse("admin:learning_subject_add"),
            {"title": "Forbidden", "description": ""}).status_code, 302)
        from learning.models import Subject
        self.assertFalse(Subject.objects.filter(title="Forbidden").exists())

    def test_logout_requires_post_and_invalidates_old_session(self):
        self.client.force_login(self.user)
        old_key = self.client.session.session_key
        self.assertEqual(self.client.get(reverse("logout")).status_code, 405)
        self.assertEqual(self.client.get(reverse("account")).status_code, 200)
        self.assertRedirects(self.client.post(reverse("logout")), reverse("home"))
        self.assertFalse(Session.objects.filter(session_key=old_key).exists())
        replay = Client()
        replay.cookies["sessionid"] = old_key
        self.assertEqual(replay.get(reverse("account")).status_code, 302)

    def test_logout_rejects_external_redirect(self):
        self.client.force_login(self.user)
        response = self.client.post(reverse("logout"), {"next": "https://outside.invalid/"})
        self.assertEqual(response.url, reverse("home"))

    def test_account_username_is_escaped(self):
        self.user.username = '<img src=x onerror="alert(1)">'
        self.user.save()
        self.client.force_login(self.user)
        response = self.client.get(reverse("account"))
        self.assertNotContains(response, '<img src=x')
        self.assertContains(response, "&lt;img")

    def test_failed_registration_does_not_echo_password(self):
        response = self.client.post(reverse("register"), self.registration(password2="Mismatch-8347"))
        self.assertNotContains(response, self.password)

    def test_unsupported_methods_do_not_mutate_account(self):
        self.assertEqual(self.client.put(reverse("register")).status_code, 405)
        self.assertEqual(self.client.get(reverse("logout")).status_code, 405)
        self.assertEqual(get_user_model().objects.count(), 2)
        self.client.force_login(self.user)
        self.assertEqual(self.client.post(reverse("account")).status_code, 405)


class AccountCsrfTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.password = "Strong-Learning-Password-952"
        cls.user = get_user_model().objects.create_user("csrflearner", password=cls.password)

    def setUp(self):
        self.client = Client(enforce_csrf_checks=True)

    def token(self, url):
        response = self.client.get(url)
        self.assertContains(response, 'name="csrfmiddlewaretoken"')
        return self.client.cookies["csrftoken"].value

    def test_missing_csrf_blocks_register_login_and_logout(self):
        self.assertEqual(self.client.post(reverse("register"), {"username": "blocked",
            "password1": self.password, "password2": self.password}).status_code, 403)
        self.assertEqual(self.client.post(reverse("login"), {"username": "csrflearner",
            "password": self.password}).status_code, 403)
        self.client.force_login(self.user)
        self.assertEqual(self.client.post(reverse("logout")).status_code, 403)
        self.assertEqual(self.client.get(reverse("account")).status_code, 200)
        self.assertEqual(get_user_model().objects.count(), 1)

    def test_real_csrf_registration_login_logout_cycle(self):
        token = self.token(reverse("register"))
        response = self.client.post(reverse("register"), {"username": "csrfnew",
            "password1": self.password, "password2": self.password, "csrfmiddlewaretoken": token})
        self.assertRedirects(response, reverse("account"))
        rotated = self.client.cookies["csrftoken"].value
        self.assertNotEqual(rotated, token)
        self.assertEqual(self.client.post(reverse("logout"), {"csrfmiddlewaretoken": token}).status_code, 403)
        self.assertRedirects(self.client.post(reverse("logout"), {"csrfmiddlewaretoken": rotated}), reverse("home"))
        token = self.token(reverse("login"))
        self.assertRedirects(self.client.post(reverse("login"), {"username": "csrfnew", "password": self.password,
            "csrfmiddlewaretoken": token}), reverse("account"))

    def test_foreign_origin_and_mismatched_token_are_rejected(self):
        token = self.token(reverse("login"))
        data = {"username": "csrflearner", "password": self.password, "csrfmiddlewaretoken": token}
        self.assertEqual(self.client.post(reverse("login"), data,
            HTTP_ORIGIN="https://outside.invalid").status_code, 403)
        data["csrfmiddlewaretoken"] = "a" * 32
        self.assertEqual(self.client.post(reverse("login"), data).status_code, 403)
        self.assertNotIn("_auth_user_id", self.client.session)
