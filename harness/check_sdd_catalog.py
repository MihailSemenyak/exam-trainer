"""T-05 query-count evidence from an isolated PostgreSQL database."""
import json
from pathlib import Path
import subprocess
import uuid

from check_docker import docker_environment, docker_executable

ROOT = Path(__file__).resolve().parents[1]


def main():
    docker = docker_executable()
    database = "sdd_t05_" + uuid.uuid4().hex[:16]

    def compose(*arguments):
        result = subprocess.run([docker, "compose", *arguments], cwd=ROOT / "sdd",
            env=docker_environment(docker), capture_output=True, text=True,
            encoding="utf-8", errors="replace", check=True, timeout=180)
        return result.stdout.strip()

    role = json.loads(compose("config", "--format", "json"))["services"]["db"]["environment"]["POSTGRES_USER"]
    compose("exec", "-T", "db", "createdb", "-U", role, database)
    try:
        def management(*arguments):
            return compose("exec", "-T", "-e", f"POSTGRES_DB={database}", "web", "python", "manage.py", *arguments)

        management("migrate", "--noinput")
        probe = '''import json
from django.db import connection
from django.test import Client, override_settings
from django.test.utils import CaptureQueriesContext, setup_test_environment
from learning.catalog import catalog_write
from learning.services import save_subject, save_topic, save_question
setup_test_environment()
client=Client()
def measure(path, **params):
    with CaptureQueriesContext(connection) as captured:
        response=client.get(path, params)
    assert response.status_code==200
    return {'queries':len(captured),'sql':[row['sql'] for row in captured]},response
with override_settings(ALLOWED_HOSTS=['testserver'],CATALOG_CACHE_ENABLED=False):
    empty,response=measure('/')
    assert 'Предметы пока не добавлены' in response.content.decode()
    with catalog_write():
        subject=save_subject(title='Предмет 00')
        topic=save_topic(subject_id=subject.pk,title='Тема 00')
        save_question(topic_id=topic.pk,prompt='Вопрос 00',answer='Ответ',options=[])
    small,response=measure('/')
    assert response.context['topic_count']==1
    topic_small,_=measure(f'/topics/{topic.pk}/')
    with catalog_write():
        for i in range(1,30):
            subject=save_subject(title=f'Предмет {i:02}')
            added=save_topic(subject_id=subject.pk,title=f'Тема {i:02}')
            save_question(topic_id=added.pk,prompt=f'Вопрос {i}',answer='Ответ',options=[])
            save_question(topic_id=topic.pk,prompt=f'Дополнительный {i}',answer='Ответ',options=[])
    large,response=measure('/')
    assert response.context['topic_count']==30
    searched,response=measure('/',q='ТЕМА')
    assert response.context['topic_count']==30
    topic_large,response=measure(f'/topics/{topic.pk}/')
    assert len(response.context['questions'])==30
    assert small['queries']==large['queries']==searched['queries']==2
    assert topic_small['queries']==topic_large['queries']==2
    print(json.dumps({'empty_catalog':empty,'catalog_1_topic':small,'catalog_30_topics':large,'search_30_topics':searched,'topic_1_question':topic_small,'topic_30_questions':topic_large},ensure_ascii=False))
'''
        measured = json.loads(management("shell", "-c", probe).splitlines()[-1])
        result = {"task": "T-05", "result": "PASS", "database_engine": "PostgreSQL",
                  "isolated_database": database, "measurements": measured,
                  "scope": "Anonymous full HTTP render, no cache; latency benchmark remains T-16"}
    finally:
        compose("exec", "-T", "db", "dropdb", "-U", role, database)
    result["temporary_database_removed"] = True
    (ROOT / "docs/evidence/sdd-t05-queries.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({key: value["queries"] for key, value in measured.items()}, indent=2))
    print("PASS: isolated query-count checks; temporary database removed")


if __name__ == "__main__":
    main()
