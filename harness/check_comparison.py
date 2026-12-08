"""Read-only comparison probes run only after independent SDD freeze."""
import json

from sdd_runtime import ROOT, Runtime


def main():
    runtime = Runtime("vibe")
    with runtime.database("compare") as database:
        measured = json.loads(runtime.shell('''import json
from django.db import connection
from django.test import Client,override_settings
from django.test.utils import CaptureQueriesContext
from study.models import Subject,Topic,Question
def measure():
    with override_settings(ALLOWED_HOSTS=['testserver']):
        with CaptureQueriesContext(connection) as queries:
            response=Client().get('/')
        assert response.status_code==200
    return {'queries':len(queries),'sql':[q['sql'] for q in queries]}
subject=Subject.objects.create(title='Сравнение')
topic=Topic.objects.create(subject=subject,title='Тема 0')
Question.objects.create(topic=topic,text='Вопрос 0',answer='Ответ')
small=measure()
topics=[topic]+[Topic.objects.create(subject=subject,title=f'Тема {i}') for i in range(1,30)]
Question.objects.bulk_create([Question(topic=topics[i%30],text=f'Вопрос {i}',answer='Ответ') for i in range(1,1000)])
large=measure()
assert small['queries']==large['queries']
print(json.dumps({'vibe_sql_1_topic':small,'vibe_sql_30_topics_1000_questions':large}))
''', database=database).splitlines()[-1])
    measured.update(result="PASS", scope="Anonymous full catalogue render; no cross-application latency claim",
                    temporary_vibe_database_removed=True, sdd_freeze_tag="sdd-v1")
    (ROOT / "docs/evidence/comparison-queries.json").write_text(json.dumps(measured, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({key: value["queries"] for key, value in measured.items() if isinstance(value, dict)}, indent=2))


if __name__ == "__main__":
    main()
