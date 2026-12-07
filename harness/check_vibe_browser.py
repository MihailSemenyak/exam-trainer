"""Real Edge checks against the running vibe app; generated users are removed."""

import json
from pathlib import Path
import re
import secrets
import subprocess
import sys
import uuid

from playwright.sync_api import expect, sync_playwright
from check_docker import docker_environment, docker_executable

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "docs/evidence"
BASE = "http://localhost:8000"


def main():
    users = ["browser_" + uuid.uuid4().hex[:12] for _ in range(2)]
    password = secrets.token_urlsafe(24)
    checks = []
    errors = []

    def signup(page, username):
        page.goto(BASE + "/accounts/signup/")
        page.locator("#id_username").fill(username)
        page.locator("#id_password1").fill(password)
        page.locator("#id_password2").fill(password)
        page.get_by_role("button", name=re.compile("Создать аккаунт")).click()
        expect(page.get_by_text(username, exact=True)).to_be_visible()

    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(channel="msedge", headless=True)
            context = browser.new_context(viewport={"width": 1440, "height": 1050})
            page = context.new_page()
            page.on("pageerror", lambda error: errors.append(str(error)))
            page.on("response", lambda response: errors.append(f"HTTP {response.status}: {response.url}")
                    if response.status >= 500 else None)
            response = page.goto(BASE)
            assert response.status == 200
            expect(page.get_by_role("heading", name="С чего начнём?")).to_be_visible()
            assert page.locator(".topic-card").count() == 6
            assert page.locator("body").evaluate("el => getComputedStyle(el).backgroundColor") == "rgb(248, 248, 242)"
            page.screenshot(path=str(OUTPUT / "vibe-desktop.png"), full_page=True)
            checks.append("Desktop catalogue: 6 topics, HTTP 200, CSS loaded")

            mobile = browser.new_context(viewport={"width": 390, "height": 844}, is_mobile=True,
                                         device_scale_factor=1, has_touch=True)
            mobile_page = mobile.new_page()
            mobile_page.goto(BASE)
            assert mobile_page.evaluate("document.documentElement.scrollWidth <= innerWidth")
            mobile_page.screenshot(path=str(OUTPUT / "vibe-mobile.png"), full_page=True)
            checks.append("Mobile catalogue: 390px, no horizontal overflow")
            mobile.close()

            signup(page, users[0])
            page.get_by_role("link", name=re.compile("Процессы и потоки")).click()
            topic_url = page.url
            page.get_by_role("link", name=re.compile("Тренировать карточки")).click()
            expect(page.get_by_role("link", name=re.compile("Показать ответ"))).to_be_visible()
            assert page.locator(".answer").count() == 0
            page.get_by_role("link", name=re.compile("Показать ответ")).click()
            expect(page.locator(".answer")).to_be_visible()
            page.screenshot(path=str(OUTPUT / "vibe-card.png"), full_page=True)
            page.get_by_role("button", name="✓ Знаю", exact=True).click()
            page.get_by_role("link", name="Мой прогресс", exact=True).click()
            expect(page.locator(".stat.green strong")).to_have_text("1")
            checks.append("Signup, card reveal, POST mark and persisted personal progress")

            page.goto(topic_url)
            page.get_by_role("button", name=re.compile("Проверить себя")).click()
            attempt_url = page.url
            answers = ["У процесса своё адресное пространство", "Чтобы удалить процесс",
                       "Ожидание события или ресурса"]
            for answer in answers:
                page.get_by_label(answer, exact=True).check()
                page.get_by_role("button", name=re.compile("Ответить")).click()
            expect(page.get_by_role("heading", name="Разбор ответов")).to_be_visible()
            expect(page.locator(".result-score")).to_contain_text("2")
            expect(page.get_by_text("67% правильных ответов.", exact=False)).to_be_visible()
            page.screenshot(path=str(OUTPUT / "vibe-result.png"), full_page=True)
            checks.append("Three-question quiz: two correct, one wrong, result 2/3 (67%)")
            page.get_by_role("link", name="Мой прогресс", exact=True).click()
            expect(page.locator(".attempt-row")).to_contain_text("2 / 3")

            second = browser.new_context(viewport={"width": 1440, "height": 1050})
            second_page = second.new_page()
            signup(second_page, users[1])
            second_page.get_by_role("link", name="Мой прогресс", exact=True).click()
            expect(second_page.locator(".stat.green strong")).to_have_text("0")
            assert second_page.locator(".attempt-row").count() == 0
            assert second_page.request.get(attempt_url).status == 404
            checks.append("Second account: zero progress, no attempts, foreign attempt returns 404")

            page.locator("nav").get_by_role("button", name="Выйти").click()
            page.goto(BASE + "/accounts/login/")
            page.locator("#id_username").fill(users[0])
            page.locator("#id_password").fill(password)
            page.get_by_role("button", name=re.compile("Войти")).click()
            page.get_by_role("link", name="Мой прогресс", exact=True).click()
            expect(page.locator(".stat.green strong")).to_have_text("1")
            expect(page.locator(".attempt-row")).to_contain_text("2 / 3")
            checks.append("Logout/login: card state and completed result persist")
            assert not errors, errors
            browser.close()
    finally:
        docker = docker_executable()
        cleanup = "from django.contrib.auth import get_user_model; " + (
            f"print(get_user_model().objects.filter(username__in={users!r}).delete())")
        subprocess.run([docker, "compose", "exec", "-T", "web", "python", "manage.py", "shell", "-c", cleanup],
            cwd=ROOT / "vibe", env=docker_environment(docker), check=True)
    result = {"result": "PASS", "browser": "Microsoft Edge (Playwright)",
              "checks": checks, "page_errors": errors, "generated_users_removed": True}
    (OUTPUT / "vibe-browser.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
