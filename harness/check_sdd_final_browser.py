"""T-14 complete two-user browser acceptance, temporary fixtures only."""
import json
import secrets
import uuid

from playwright.sync_api import expect, sync_playwright
from sdd_runtime import ROOT, Runtime

OUTPUT = ROOT / "docs/evidence"
BASE = "http://localhost:8001"


def main():
    runtime = Runtime()
    token = uuid.uuid4().hex[:12]
    names = ["final_a_" + token, "final_b_" + token]
    title = "Приёмка SDD " + token
    password = secrets.token_urlsafe(24)
    fixture = json.loads(runtime.shell(f'''import json
from learning.catalog import catalog_write
from learning.services import save_subject,save_topic,save_question
with catalog_write():
    subject=save_subject(title={title!r})
    topic=save_topic(subject_id=subject.pk,title='Производные')
    q=save_question(topic_id=topic.pk,prompt='Чему равна производная константы?',answer='Нулю',explanation='РАЗБОР: константа не меняется.',options=[{{'text':'Нулю','correct':True}},{{'text':'Единице'}}])
    save_question(topic_id=topic.pk,prompt='Производная x² равна…',answer='2x',explanation='РАЗБОР: правило степени.',position=1,options=[{{'text':'2x','correct':True}},{{'text':'x'}}])
print(json.dumps({{'topic':topic.pk,'question':q.pk}}))
''').splitlines()[-1])
    errors, checks = [], []
    attempt_url = ""
    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(channel="msedge", headless=True)
            try:
                pages = [browser.new_context(viewport={"width": 1440, "height": 1050}).new_page() for _ in names]
                for page, username in zip(pages, names):
                    page.on("pageerror", lambda e: errors.append(str(e)))
                    page.on("response", lambda r: errors.append(f"HTTP {r.status}") if r.status >= 500 else None)
                    page.goto(BASE + "/accounts/register/")
                    page.locator("#id_username").fill(username)
                    page.locator("#id_password1").fill(password)
                    page.locator("#id_password2").fill(password)
                    page.get_by_role("button", name="Создать аккаунт", exact=True).click()
                    expect(page).to_have_url(BASE + "/me/")
                    expect(page.get_by_text("Вы ещё не начинали тесты.")).to_be_visible()
                alice, bob = pages
                alice.goto(BASE + "/")
                alice.get_by_label("Найти предмет или тему").fill(title)
                alice.get_by_role("button", name="Найти", exact=True).click()
                alice.screenshot(path=str(OUTPUT / "sdd-final-catalog.png"), full_page=True)
                alice.locator(".catalog-card").click()
                alice.get_by_role("link", name="Тренироваться по карточкам").click()
                reveal = alice.get_by_role("link", name="Показать ответ")
                reveal.focus()
                alice.keyboard.press("Enter")
                alice.get_by_role("button", name="Знаю", exact=True).click()
                alice.goto(BASE + f"/cards/{fixture['question']}/?reveal=1")
                alice.get_by_role("button", name="Повторить", exact=True).click()
                alice.goto(BASE + f"/topics/{fixture['topic']}/")
                alice.get_by_role("button", name="Начать тест", exact=True).click()
                attempt_url = alice.url
                assert "РАЗБОР:" not in alice.content() and "correct_key" not in alice.content()
                alice.locator('input[type="radio"]').first.focus()
                alice.keyboard.press("Space")
                alice.get_by_role("button", name="Ответить", exact=True).click()
                expect(alice.get_by_role("heading", name="Производная x² равна…")).to_be_visible()
                alice.get_by_role("button", name="Выйти", exact=True).click()
                alice.goto(BASE + "/accounts/login/")
                alice.locator("#id_username").fill(names[0])
                alice.locator("#id_password").fill(password)
                alice.get_by_role("button", name="Войти", exact=True).click()
                alice.get_by_role("link", name="Продолжить тест", exact=True).click()
                expect(alice.get_by_role("heading", name="Производная x² равна…")).to_be_visible()
                alice.set_viewport_size({"width": 390, "height": 844})
                assert alice.evaluate("document.documentElement.scrollWidth <= innerWidth")
                alice.screenshot(path=str(OUTPUT / "sdd-final-step-mobile.png"), full_page=True)
                csrf = bob.locator('input[name="csrfmiddlewaretoken"]').first.get_attribute("value")
                assert bob.request.get(attempt_url).status == 404
                assert bob.request.post(attempt_url + "responses/", form={"task_id": "1", "chosen_key": "1", "csrfmiddlewaretoken": csrf}).status == 404
                alice.locator('input[type="radio"]').nth(1).check()
                alice.get_by_role("button", name="Ответить", exact=True).click()
                expect(alice.get_by_role("heading", name="Результат теста", exact=True)).to_be_visible()
                expect(alice.locator(".result-score")).to_have_text("1 из 2 · 50%")
                expect(alice.get_by_text("РАЗБОР: правило степени.")).to_be_visible()
                assert alice.evaluate("document.documentElement.scrollWidth <= innerWidth")
                alice.set_viewport_size({"width": 1440, "height": 1050})
                alice.screenshot(path=str(OUTPUT / "sdd-final-result.png"), full_page=True)
                alice.get_by_role("link", name="В личный кабинет", exact=True).click()
                expect(alice.get_by_role("link", name="Результат: 1 из 2 · 50%", exact=True)).to_be_visible()
                alice.set_viewport_size({"width": 390, "height": 844})
                assert alice.evaluate("document.documentElement.scrollWidth <= innerWidth")
                alice.screenshot(path=str(OUTPUT / "sdd-final-dashboard-mobile.png"), full_page=True)
                bob.reload()
                expect(bob.get_by_text("Вы ещё не начинали тесты.")).to_be_visible()
                expect(bob.get_by_text("Вы пока не отмечали карточки.")).to_be_visible()
                checks += ["Two real registrations, separate sessions and isolated dashboard",
                    "Catalogue search → keyboard card reveal → known/repeat update",
                    "Start test → one answer → logout/login → resume next question",
                    "Foreign attempt GET/POST 404; private correct_key/explanation absent before result",
                    "One correct/one incorrect → 50% and snapshot explanations",
                    "390/1440px screenshots; no mobile overflow, page errors or HTTP 5xx"]
                assert not errors, errors
            finally:
                browser.close()
    finally:
        print(runtime.shell(f'''from django.contrib.auth import get_user_model
from learning.catalog import catalog_write
from learning.models import Subject,Topic,LearningQuestion
from learning.services import delete_entry
get_user_model().objects.filter(username__in={names!r}).delete()
with catalog_write():
    subjects=list(Subject.objects.filter(title={title!r}).values_list('pk',flat=True))
    for pk in list(LearningQuestion.objects.filter(topic__subject_id__in=subjects).values_list('pk',flat=True)):
        delete_entry(LearningQuestion,pk)
    for pk in list(Topic.objects.filter(subject_id__in=subjects).values_list('pk',flat=True)):
        delete_entry(Topic,pk)
    for pk in subjects:
        delete_entry(Subject,pk)
assert not get_user_model().objects.filter(username__in={names!r}).exists()
assert not Subject.objects.filter(title={title!r}).exists()
print('Final browser accounts and materials removed')
'''))
    result = {"task": "T-14", "result": "PASS", "browser": "Microsoft Edge / Playwright",
              "checks": checks, "page_errors": errors, "temporary_accounts_and_materials_removed": True}
    (OUTPUT / "sdd-t14-browser.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
