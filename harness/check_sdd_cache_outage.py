"""T-13 actual Valkey stop/recovery; application data stays in an isolated database."""
import json

from sdd_runtime import ROOT, Runtime


def main():
    runtime = Runtime()
    checks = []
    with runtime.database("outage") as database:
        env = {"database": database, "namespace": database}
        runtime.manage("seed_demo", **env)
        source = '''from django.contrib.auth import get_user_model
from learning.catalog_cache import read_catalog
from learning.models import Subject
read_catalog()
get_user_model().objects.create_user(username='outage_probe')
print('Cache warm and isolated user ready')
'''
        runtime.shell(source, **env)
        try:
            runtime.compose("stop", "cache")
            checks.append("Actual cache container stopped")
            runtime.shell('''from django.contrib.auth import get_user_model
from django.test import Client,override_settings
from learning.catalog_cache import read_catalog
from learning.models import Subject,Topic,SelfAssessment
from learning.services import save_subject
from learning.practice import assess_question
from assessment.services import create_attempt,submit_answer
subject=Subject.objects.order_by('pk').first()
save_subject(pk=subject.pk,title='Изменено при отключённом Valkey')
assert any(s['title']=='Изменено при отключённом Valkey' for s in read_catalog())
user=get_user_model().objects.get(username='outage_probe')
topic=Topic.objects.order_by('pk').first()
question=topic.questions.first()
assess_question(user=user,question_id=question.pk,status='repeat')
attempt=create_attempt(user=user,topic_id=topic.pk)
task=attempt.tasks.first()
submit_answer(user=user,attempt_id=attempt.pk,task_id=task.pk,chosen_key=task.correct_key)
assert SelfAssessment.objects.get().status=='repeat'
assert attempt.tasks.filter(response__isnull=False).count()==1
with override_settings(ALLOWED_HOSTS=['testserver']):
    client=Client()
    assert client.get('/').status_code==200
    client.force_login(user)
    assert client.get('/me/').status_code==200
print('Fallback GET, catalogue write, assessment and test answer PASS')
''', **env)
            checks.append("While stopped: HTTP catalogue/account, committed edit, self-assessment and test answer PASS")
        finally:
            runtime.compose("up", "-d", "cache")
        runtime.shell('''from django.core.cache import cache
from learning.catalog_cache import read_catalog,cache_key
from learning.models import CatalogEpoch
payload=read_catalog()
assert any(s['title']=='Изменено при отключённом Valkey' for s in payload)
key=cache_key(CatalogEpoch.objects.get().revision)
assert cache.get(key)==payload
cache.delete(key)
print('Cache recovered with current PostgreSQL revision')
''', **env)
        checks.append("Valkey recovered: latest committed catalogue cached, no stale data")
    result = {"task": "T-13", "result": "PASS", "checks": checks,
              "temporary_database_removed": True, "cache_running_again": True}
    (ROOT / "docs/evidence/sdd-t13-outage.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
