"""T-06 real browser workflow; temporary accounts/materials are always removed."""
import json
from pathlib import Path
import subprocess
import uuid

from playwright.sync_api import expect, sync_playwright
from check_docker import docker_environment, docker_executable

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "docs/evidence"
BASE = "http://localhost:8001"


def main():
    docker = docker_executable()
    token = uuid.uuid4().hex[:12]
    title = "Проверка T06 " + token
    usernames = ["t06_a_" + token, "t06_b_" + token]

    def shell(source):
        result = subprocess.run([docker, "compose", "exec", "-T", "web", "python", "manage.py", "shell", "-c", source],
            cwd=ROOT / "sdd", env=docker_environment(docker), capture_output=True,
            text=True, encoding="utf-8", errors="replace", check=True, timeout=90)
        return result.stdout.strip()

    fixture = json.loads(shell(f'''import json,secrets
from django.contrib.auth import get_user_model
from django.db import transaction
from learning.catalog import catalog_write
from learning.services import save_subject,save_topic,save_question
with transaction.atomic(),catalog_write():
    password=secrets.token_urlsafe(24)
    for name in {usernames!r}:
        get_user_model().objects.create_user(username=name,password=password)
    subject=save_subject(title={title!r})
    topic=save_topic(subject_id=subject.pk,title='Производные')
    empty=save_topic(subject_id=subject.pk,title='Пустая тема')
    first=save_question(topic_id=topic.pk,prompt='Что показывает производная функции?',answer='Скорость изменения функции.',explanation='Геометрически это наклон касательной.',options=[])
    second=save_question(topic_id=topic.pk,prompt='Чему равна производная константы?',answer='Нулю.',options=[],position=1)
print(json.dumps({{'topic':topic.pk,'empty':empty.pk,'first':first.pk,'second':second.pk,'password':password}}))
''').splitlines()[-1])
    checks, errors = [], []
    first_path = f"/cards/{fixture['first']}/"
    done_path = f"/topics/{fixture['topic']}/cards/done/"
    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(channel="msedge", headless=True)
            try:
                contexts = [browser.new_context(viewport={"width": 1440, "height": 1000}) for _ in usernames]
                pages = [context.new_page() for context in contexts]
                for page, username in zip(pages, usernames):
                    page.on("pageerror", lambda error: errors.append(str(error)))
                    page.on("response", lambda response: errors.append(f"HTTP {response.status}") if response.status >= 500 else None)
                    page.goto(BASE + first_path)
                    expect(page).to_have_url(BASE + "/accounts/login/?next=" + first_path)
                    page.locator("#id_username").fill(username)
                    page.locator("#id_password").fill(fixture["password"])
                    page.get_by_role("button", name="Войти", exact=True).click()
                    expect(page.get_by_role("heading", name="Что показывает производная функции?")).to_be_visible()
                    assert "Скорость изменения функции." not in page.content()
                alice, bob = pages
                alice.screenshot(path=str(OUTPUT / "sdd-t06-card-hidden.png"), full_page=True)
                # Keyboard action also verifies that reveal is reachable without a mouse.
                reveal = alice.get_by_role("link", name="Показать ответ")
                reveal.focus()
                alice.keyboard.press("Enter")
                expect(alice.get_by_role("heading", name="Ответ", exact=True)).to_be_visible()
                expect(alice.get_by_text("Геометрически это наклон касательной.")).to_be_visible()
                alice.screenshot(path=str(OUTPUT / "sdd-t06-card-revealed.png"), full_page=True)
                alice.set_viewport_size({"width": 390, "height": 844})
                assert alice.evaluate("document.documentElement.scrollWidth <= innerWidth")
                alice.screenshot(path=str(OUTPUT / "sdd-t06-card-mobile.png"), full_page=True)
                alice.get_by_role("button", name="Знаю", exact=True).click()
                expect(alice.get_by_role("heading", name="Чему равна производная константы?")).to_be_visible()
                for _ in range(2):
                    alice.goto(BASE + first_path + "?reveal=1")
                    alice.get_by_role("button", name="Повторить", exact=True).click()
                    expect(alice).to_have_url(BASE + f"/cards/{fixture['second']}/")
                alice.get_by_role("link", name="Показать ответ").click()
                alice.get_by_role("button", name="Знаю", exact=True).click()
                expect(alice.get_by_role("heading", name="Карточки темы закончились")).to_be_visible()
                expect(alice.locator(".practice-summary")).to_contain_text("Повторить")
                alice.screenshot(path=str(OUTPUT / "sdd-t06-completed.png"), full_page=True)
                checks.append("Hidden/revealed answer, keyboard reveal, mobile 390px, sequential completion")
                bob.reload()
                assert "Ваша отметка" not in bob.content()
                bob.get_by_role("link", name="Показать ответ").click()
                bob.get_by_role("button", name="Знаю", exact=True).click()
                bob.goto(BASE + done_path)
                bob_totals = bob.locator(".practice-summary dd").all_text_contents()
                alice.goto(BASE + done_path)
                alice_totals = alice.locator(".practice-summary dd").all_text_contents()
                assert alice_totals == ["1", "1", "0"], alice_totals
                assert bob_totals == ["1", "0", "1"], bob_totals
                checks.append("Two independent sessions: own marks and own totals; repeat/update keeps same next card")
                alice.goto(BASE + f"/topics/{fixture['empty']}/cards/")
                expect(alice.get_by_role("heading", name="В этой теме пока нет вопросов")).to_be_visible()
                alice.goto(BASE + first_path)
                alice.get_by_role("button", name="Выйти", exact=True).click()
                alice.goto(BASE + first_path)
                expect(alice.get_by_role("heading", name="Продолжим?", exact=True)).to_be_visible()
                checks.append("Empty topic and login/logout protection")
                state = json.loads(shell(f'''import json
from learning.models import SelfAssessment
rows=list(SelfAssessment.objects.filter(user__username__in={usernames!r}).order_by('user__username','question_id').values_list('user__username','question_id','status'))
assert len(rows)==3,rows
assert rows==[({usernames[0]!r},{fixture['first']},'repeat'),({usernames[0]!r},{fixture['second']},'known'),({usernames[1]!r},{fixture['first']},'known')],rows
print(json.dumps({{'rows':len(rows),'isolation':'PASS'}}))
''').splitlines()[-1])
                checks.append("PostgreSQL persisted exactly 3 expected user/question rows after repeated marks")
                assert not errors, errors
            finally:
                browser.close()
    finally:
        print(shell(f'''from django.contrib.auth import get_user_model
from learning.catalog import catalog_write
from learning.services import delete_entry
from learning.models import Subject,Topic,LearningQuestion
get_user_model().objects.filter(username__in={usernames!r}).delete()
with catalog_write():
    subjects=list(Subject.objects.filter(title={title!r}).values_list('pk',flat=True))
    for pk in list(LearningQuestion.objects.filter(topic__subject_id__in=subjects).values_list('pk',flat=True)):
        delete_entry(LearningQuestion,pk)
    for pk in list(Topic.objects.filter(subject_id__in=subjects).values_list('pk',flat=True)):
        delete_entry(Topic,pk)
    for pk in subjects:
        delete_entry(Subject,pk)
assert not get_user_model().objects.filter(username__in={usernames!r}).exists()
assert not Subject.objects.filter(title={title!r}).exists()
print('Temporary T06 accounts and materials removed')
'''))
    result = {"task": "T-06", "result": "PASS", "browser": "Microsoft Edge / Playwright",
              "checks": checks, "page_errors": errors, "persisted_rows": state["rows"],
              "temporary_accounts_and_materials_removed": True}
    (OUTPUT / "sdd-t06-browser.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
