"""T-15 clean Compose project + restart persistence. Only this project's volume is removed."""
import json
from pathlib import Path
import subprocess
import time
import urllib.request
import uuid

from sdd_runtime import ROOT, Runtime


def main():
    runtime = Runtime()
    project = "exam-sdd-verify-" + uuid.uuid4().hex[:10]
    override = ROOT / "docs/evidence/local" / (project + ".yaml")
    override.write_text(f'''services:
  web:
    ports: !override
      - "127.0.0.1:18001:8000"
    environment:
      CATALOG_CACHE_NAMESPACE: {project}
''', encoding="utf-8")

    def compose(*args):
        result = subprocess.run([runtime.docker, "compose", "-p", project, "--env-file", str(ROOT / "sdd/.env"),
            "-f", str(ROOT / "sdd/compose.yaml"), "-f", str(override), *args],
            cwd=ROOT, env=runtime.environment, capture_output=True, text=True,
            encoding="utf-8", errors="replace", check=True, timeout=180)
        return result.stdout.strip()

    def shell(source):
        return compose("exec", "-T", "web", "python", "manage.py", "shell", "-c", source)

    config = json.loads(compose("config", "--format", "json"))
    assert config["name"] == project and project.startswith("exam-sdd-verify-")
    assert config["services"]["web"]["ports"][0]["published"] == "18001"
    volume = config["volumes"]["postgres_data"]["name"]
    assert volume == project + "_postgres_data"
    checks = []
    try:
        compose("up", "-d", "--no-build", "--wait", "--wait-timeout", "120")
        checks.append("Fresh dedicated Compose project/volume: migrations and health PASS")
        compose("exec", "-T", "web", "python", "manage.py", "seed_demo")
        compose("exec", "-T", "web", "python", "manage.py", "seed_demo")
        before = json.loads(shell('''import json,secrets
from django.contrib.auth import get_user_model
from learning.models import Subject,Topic,LearningQuestion
from learning.practice import assess_question
from assessment.services import create_attempt,submit_answer
assert (Subject.objects.count(),Topic.objects.count(),LearningQuestion.objects.count())==(2,4,12)
user=get_user_model().objects.create_user(username='persistent_probe',password=secrets.token_urlsafe(24))
get_user_model().objects.create_superuser(username='admin_probe',password=secrets.token_urlsafe(24))
topic=Topic.objects.first()
question=topic.questions.first()
assess_question(user=user,question_id=question.pk,status='repeat')
attempt=create_attempt(user=user,topic_id=topic.pk)
task=attempt.tasks.first()
submit_answer(user=user,attempt_id=attempt.pk,task_id=task.pk,chosen_key=task.correct_key)
print(json.dumps({'user':user.pk,'question':question.pk,'attempt':str(attempt.pk),'responses':1,'status':'repeat'}))
''').splitlines()[-1])
        with urllib.request.urlopen("http://localhost:18001/", timeout=10) as response:
            html = response.read().decode()
            assert response.status == 200 and "Математика" in html
        import re
        static = re.search(r'href="(/static/[^\"]+\.css)"', html).group(1)
        with urllib.request.urlopen("http://localhost:18001" + static, timeout=10) as response:
            assert response.status == 200 and len(response.read()) > 100
        compose("restart", "db", "web")
        compose("up", "-d", "--no-build", "--wait", "--wait-timeout", "120")
        after = json.loads(shell(f'''import json
from django.contrib.auth import get_user_model
from django.test import Client,override_settings
from learning.models import SelfAssessment
from assessment.models import Attempt
user=get_user_model().objects.get(username='persistent_probe')
mark=SelfAssessment.objects.get(user=user)
attempt=Attempt.objects.get(pk={before['attempt']!r},user=user)
assert attempt.finished_at is None and attempt.tasks.count()==3
with override_settings(ALLOWED_HOSTS=['testserver']):
    client=Client();client.force_login(user)
    assert client.get('/me/').status_code==200
    step=client.get(f'/attempts/{{attempt.pk}}/')
    assert step.status_code==200 and 'Вопрос 2 из 3' in step.content.decode()
print(json.dumps({{'user':user.pk,'question':mark.question_id,'attempt':str(attempt.pk),'responses':attempt.tasks.filter(response__isnull=False).count(),'status':mark.status}}))
''').splitlines()[-1])
        assert before == after
        checks += ["seed_demo twice: 2 subjects / 4 topics / 12 questions, no duplicate materials",
                   "DEBUG=false HTTP catalogue and collected static CSS PASS",
                   "User, repeat mark, unfinished 3-task attempt and first response persist across db/web restart",
                   "Dashboard and resume question 2 after restart PASS"]
        result = {"task": "T-15", "result": "PASS", "project": project, "port": 18001,
                  "checks": checks, "before": before, "after": after}
    finally:
        # Validated fixed-prefix project and its exact generated volume, never the main project.
        compose("down", "--volumes", "--remove-orphans")
        override.unlink(missing_ok=True)
    result["dedicated_project_and_volume_removed"] = True
    (ROOT / "docs/evidence/sdd-t15-install.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
