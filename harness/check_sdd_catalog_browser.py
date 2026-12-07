"""T-05 browser checks using temporary catalogue entries through supported services."""
import json
from pathlib import Path
import subprocess
from urllib.parse import quote
import uuid

from playwright.sync_api import expect, sync_playwright
from check_docker import docker_environment, docker_executable

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "docs/evidence"
BASE = "http://localhost:8001"


def main():
    docker = docker_executable()
    token = uuid.uuid4().hex[:8]
    title = f"Проверка T05 {token}"
    empty_title = f"Без тем {token}"
    topic_title = f"Интегралы {token}"

    def shell(source):
        result = subprocess.run([docker, "compose", "exec", "-T", "web", "python", "manage.py", "shell", "-c", source],
            cwd=ROOT / "sdd", env=docker_environment(docker), capture_output=True,
            text=True, encoding="utf-8", errors="replace", check=True, timeout=90)
        return result.stdout.strip()

    create = f'''import json
from learning.catalog import catalog_write
from learning.services import save_subject, save_topic, save_question
with catalog_write():
    subject=save_subject(title={title!r},description='Временные материалы для проверки интерфейса')
    empty=save_subject(title={empty_title!r},description='W'*180)
    first=save_topic(subject_id=subject.pk,title='Производные',description='Скорость изменения и касательная')
    second=save_topic(subject_id=subject.pk,title={topic_title!r},description='Первообразная и определённый интеграл')
    empty_topic=save_topic(subject_id=subject.pk,title='Пустая тема')
    save_question(topic_id=first.pk,prompt='Что показывает производная функции?',answer='ПРОВЕРКА_СКРЫТОГО_ОТВЕТА',options=[])
    save_question(topic_id=first.pk,prompt='Как связаны производная и касательная?',answer='ПРОВЕРКА_СКРЫТОГО_ОТВЕТА',options=[])
    save_question(topic_id=second.pk,prompt='Что такое первообразная?',answer='ПРОВЕРКА_СКРЫТОГО_ОТВЕТА',options=[])
print(json.dumps({{'first':first.pk,'empty_topic':empty_topic.pk}}))
'''
    fixture = json.loads(shell(create).splitlines()[-1])
    checks, errors = [], []
    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(channel="msedge", headless=True)
            try:
                page = browser.new_page(viewport={"width": 1440, "height": 1050})
                page.on("pageerror", lambda error: errors.append(str(error)))
                page.on("response", lambda response: errors.append(f"HTTP {response.status}: {response.url}")
                        if response.status >= 500 else None)
                assert page.goto(BASE + "/?q=" + quote(title)).status == 200
                assert page.locator(".catalog-card").count() == 3
                expect(page.locator(".catalog-summary")).to_contain_text("Вопросов: 3")
                page.screenshot(path=str(OUTPUT / "sdd-t05-catalog-desktop.png"), full_page=True)
                page.set_viewport_size({"width": 390, "height": 844})
                assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
                page.screenshot(path=str(OUTPUT / "sdd-t05-catalog-mobile.png"), full_page=True)
                checks.append("Guest catalogue: 3 topics, 3 questions, desktop/mobile without horizontal overflow")
                page.set_viewport_size({"width": 1440, "height": 1050})
                page.locator(".catalog-card").filter(
                    has=page.get_by_role("heading", name="Производные", exact=True)).click()
                expect(page.get_by_role("heading", name="Производные", exact=True)).to_be_visible()
                assert page.locator(".topic-questions li").count() == 2
                assert "ПРОВЕРКА_СКРЫТОГО_ОТВЕТА" not in page.content()
                page.screenshot(path=str(OUTPUT / "sdd-t05-topic.png"), full_page=True)
                checks.append("Topic: ordered public question list, no answers in HTML")
                page.goto(BASE + "/")
                page.get_by_label("Найти предмет или тему").fill(topic_title.upper())
                page.get_by_role("button", name="Найти", exact=True).click()
                assert page.locator(".catalog-card").count() == 1
                expect(page.locator(".catalog-card h4")).to_have_text(topic_title)
                checks.append("Search form: Cyrillic case-insensitive topic match")
                page.goto(BASE + "/?q=" + quote("no-match-" + token))
                expect(page.get_by_role("heading", name="Ничего не найдено")).to_be_visible()
                page.goto(BASE + "/?q=" + quote(empty_title))
                expect(page.get_by_text("В этом предмете пока нет тем.")).to_be_visible()
                page.set_viewport_size({"width": 390, "height": 844})
                assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
                page.goto(BASE + f"/topics/{fixture['empty_topic']}/")
                expect(page.get_by_role("heading", name="В этой теме пока нет вопросов")).to_be_visible()
                checks.append("Empty search, subject without topics, long description on mobile and topic without questions")
                assert not errors, errors
            finally:
                browser.close()
    finally:
        cleanup = f'''from learning.catalog import catalog_write
from learning.services import delete_entry
from learning.models import Subject,Topic,LearningQuestion
with catalog_write():
    subjects=list(Subject.objects.filter(title__in={[title, empty_title]!r}).values_list('pk',flat=True))
    for pk in list(LearningQuestion.objects.filter(topic__subject_id__in=subjects).values_list('pk',flat=True)):
        delete_entry(LearningQuestion,pk)
    for pk in list(Topic.objects.filter(subject_id__in=subjects).values_list('pk',flat=True)):
        delete_entry(Topic,pk)
    for pk in subjects:
        delete_entry(Subject,pk)
print('Temporary browser catalogue removed')
'''
        print(shell(cleanup))
    result = {"task": "T-05", "result": "PASS", "browser": "Microsoft Edge / Playwright",
              "checks": checks, "page_errors": errors, "temporary_materials_removed": True}
    (OUTPUT / "sdd-t05-browser.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
