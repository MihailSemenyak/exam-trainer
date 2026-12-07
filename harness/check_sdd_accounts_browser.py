"""T-04: browser auth/CSRF checks against the running SDD app."""
import json
from pathlib import Path
import secrets
import subprocess
import uuid

from playwright.sync_api import expect, sync_playwright
from check_docker import docker_environment, docker_executable

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "docs/evidence"
BASE = "http://localhost:8001"


def main():
    users = ["sddauth_" + uuid.uuid4().hex[:12] for _ in range(2)]
    password = secrets.token_urlsafe(24)
    checks, errors = [], []

    def register(page, username):
        page.goto(BASE + "/accounts/register/")
        page.locator("#id_username").fill(username)
        page.locator("#id_password1").fill(password)
        page.locator("#id_password2").fill(password)
        page.get_by_role("button", name="Создать аккаунт", exact=True).click()
        expect(page).to_have_url(BASE + "/me/")
        expect(page.locator(".account-name")).to_have_text(username)

    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(channel="msedge", headless=True)
            try:
                context = browser.new_context(viewport={"width": 1440, "height": 1050})
                page = context.new_page()
                page.on("pageerror", lambda error: errors.append(str(error)))
                page.on("response", lambda response: errors.append(f"HTTP {response.status}: {response.url}")
                        if response.status >= 500 else None)
                assert page.goto(BASE + "/accounts/register/").status == 200
                expect(page.locator("label[for=id_username]")).to_be_visible()
                page.screenshot(path=str(OUTPUT / "sdd-t04-register-desktop.png"), full_page=True)
                page.set_viewport_size({"width": 390, "height": 844})
                assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
                page.screenshot(path=str(OUTPUT / "sdd-t04-register-mobile.png"), full_page=True)
                checks.append("Registration form: desktop/mobile 390px, labels, no horizontal overflow")
                page.set_viewport_size({"width": 1440, "height": 1050})
                register(page, users[0])
                page.screenshot(path=str(OUTPUT / "sdd-t04-account.png"), full_page=True)
                checks.append("Browser registration creates session and opens protected account")
                assert page.request.get(BASE + "/accounts/logout/").status == 405
                assert page.request.post(BASE + "/accounts/logout/").status == 403
                page.reload()
                expect(page.locator(".account-name")).to_have_text(users[0])
                checks.append("GET logout and POST without CSRF rejected; session preserved")
                page.get_by_role("button", name="Выйти", exact=True).click()
                expect(page).to_have_url(BASE + "/")
                page.goto(BASE + "/me/")
                expect(page).to_have_url(BASE + "/accounts/login/?next=/me/")
                page.locator("#id_username").fill(users[0])
                page.locator("#id_password").fill(password)
                page.get_by_role("button", name="Войти", exact=True).click()
                expect(page).to_have_url(BASE + "/me/")
                checks.append("CSRF logout, guest redirect and login return work in real browser")
                page.goto(BASE + "/accounts/login/?next=https://outside.invalid/")
                page.locator("#id_username").fill(users[0])
                page.locator("#id_password").fill(password)
                page.get_by_role("button", name="Войти", exact=True).click()
                expect(page).to_have_url(BASE + "/me/")
                checks.append("External next ignored after browser login")
                second = browser.new_context(viewport={"width": 1440, "height": 1050})
                second_page = second.new_page()
                register(second_page, users[1])
                expect(second_page.locator(".account-name")).to_have_text(users[1])
                page.reload()
                expect(page.locator(".account-name")).to_have_text(users[0])
                checks.append("Two browser contexts keep independent account sessions")
                assert not errors, errors
            finally:
                browser.close()
    finally:
        docker = docker_executable()
        source = f"from django.contrib.auth import get_user_model; print(get_user_model().objects.filter(username__in={users!r}).delete())"
        subprocess.run([docker, "compose", "exec", "-T", "web", "python", "manage.py", "shell", "-c", source],
            cwd=ROOT / "sdd", env=docker_environment(docker), check=True)
    result = {"task": "T-04", "result": "PASS", "browser": "Microsoft Edge / Playwright",
              "checks": checks, "page_errors": errors, "temporary_accounts_removed": True}
    (OUTPUT / "sdd-t04-browser.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
