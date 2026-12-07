"""Verify app data survive restarting both PostgreSQL and web containers."""

import json
from pathlib import Path
import subprocess
import uuid

from check_docker import docker_environment, docker_executable

ROOT = Path(__file__).resolve().parents[1]


def main():
    docker = docker_executable()
    user = "persist_" + uuid.uuid4().hex[:12]

    def compose(*arguments):
        result = subprocess.run([docker, "compose", *arguments], cwd=ROOT / "vibe",
            env=docker_environment(docker), capture_output=True, text=True,
            encoding="utf-8", errors="replace", timeout=180, check=True)
        return result.stdout.strip()

    def shell(source):
        return compose("exec", "-T", "web", "python", "manage.py", "shell", "-c", source)

    create = f"""from django.contrib.auth import get_user_model
from study.models import CardProgress, Question
from study.services import start_quiz, submit_answer
u=get_user_model().objects.create_user({user!r})
q=Question.objects.select_related('topic__subject').first()
CardProgress.objects.create(user=u, question=q, state='known')
a=start_quiz(u, q.topic)
i=a.items.first()
submit_answer(u, a.pk, i.pk, i.correct_choice)
print('Created persistence fixture')
"""
    snapshot = f"""import json
from django.contrib.auth import get_user_model
from study.models import CardProgress, Question, QuizAttempt
u=get_user_model().objects.get(username={user!r})
a=QuizAttempt.objects.get(user=u)
print(json.dumps({{'questions':Question.objects.count(),'user_id':u.pk,'card_state':CardProgress.objects.get(user=u).state,'attempt_id':a.pk,'answered':a.items.filter(selected_choice__isnull=False).count(),'score':a.score,'total':a.items.count()}}))
"""
    try:
        print(shell(create))
        before = json.loads(shell(snapshot).splitlines()[-1])
        print(compose("restart", "db", "web"))
        print(compose("up", "-d", "--wait", "--wait-timeout", "120"))
        after = json.loads(shell(snapshot).splitlines()[-1])
        if before != after:
            raise RuntimeError(f"Persistence mismatch: {before!r} != {after!r}")
        result = {"result": "PASS", "restarted": ["db", "web"], "before": before, "after": after}
    finally:
        print(shell(f"from django.contrib.auth import get_user_model; print(get_user_model().objects.filter(username={user!r}).delete())"))
    (ROOT / "docs/evidence/vibe-persistence.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
