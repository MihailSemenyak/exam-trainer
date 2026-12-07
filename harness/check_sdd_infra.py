"""T-01 integration checks against the independent, running SDD Compose project."""

import json
from pathlib import Path
import re
import subprocess
import time
import urllib.error
import urllib.request

from check_docker import docker_environment, docker_executable

ROOT = Path(__file__).resolve().parents[1]
BASE = "http://127.0.0.1:8001"


def main():
    docker = docker_executable()

    def run(*arguments):
        result = subprocess.run([docker, *arguments], cwd=ROOT / "sdd",
            env=docker_environment(docker), capture_output=True, text=True,
            encoding="utf-8", errors="replace", timeout=180, check=True)
        return result.stdout.strip()

    def compose(*arguments):
        return run("compose", *arguments)

    def get(path):
        try:
            response = urllib.request.urlopen(BASE + path, timeout=8)
        except urllib.error.HTTPError as error:
            response = error
        with response:
            return response.status, response.read().decode("utf-8"), dict(response.headers)

    # Config includes credentials: keep it in memory and publish only selected safe fields.
    config = json.loads(compose("config", "--format", "json"))
    assert config["name"] == "exam-sdd"
    services = config["services"]
    assert set(services) == {"web", "db", "migrate", "cache"}
    for service in ["db", "cache", "migrate"]:
        assert not services[service].get("ports")
    ports = services["web"]["ports"]
    assert len(ports) == 1 and str(ports[0]["published"]) == "8001"
    assert ports[0]["host_ip"] == "127.0.0.1"
    volume = services["db"]["volumes"][0]["source"]
    assert config["volumes"][volume]["name"] == "exam-sdd_postgres_data"
    assert services["web"]["depends_on"]["migrate"]["condition"] == "service_completed_successfully"
    assert services["web"]["depends_on"]["cache"]["condition"] == "service_started"
    migrate_id = compose("ps", "--all", "-q", "migrate")
    migration_state = json.loads(run("inspect", migrate_id))[0]["State"]
    assert migration_state["Status"] == "exited" and migration_state["ExitCode"] == 0
    assert compose("exec", "-T", "web", "id", "-u") != "0"

    probe = '''import importlib.metadata as m, json, uuid
from django.conf import settings
from django.core.cache import cache
from django.db import connection
from django.db.migrations.executor import MigrationExecutor
key='t01-smoke:'+uuid.uuid4().hex
try:
    cache.set(key, 'sdd-connected', timeout=60)
    assert cache.get(key)=='sdd-connected'
finally:
    cache.delete(key)
assert not MigrationExecutor(connection).migration_plan(MigrationExecutor(connection).loader.graph.leaf_nodes())
print(json.dumps({'debug':settings.DEBUG,'database_engine':settings.DATABASES['default']['ENGINE'],'database_name':settings.DATABASES['default']['NAME'],'cache_backend':settings.CACHES['default']['BACKEND'],'cache_roundtrip':True,'packages':{p:m.version(p) for p in ['Django','gunicorn','psycopg','redis','whitenoise']}}))
'''
    runtime = json.loads(compose("exec", "-T", "web", "python", "manage.py", "shell", "-c", probe).splitlines()[-1])
    assert runtime["debug"] is False and runtime["database_name"] == "exam_sdd"
    status, body, _ = get("/health/")
    assert status == 200 and json.loads(body) == {"status": "ready"}
    status, body, _ = get("/")
    assert status == 200 and "Экзаменатор" in body
    css = re.search(r'href="(/static/[^\"]+)"', body).group(1)
    status, stylesheet, headers = get(css)
    assert status == 200 and "text/css" in headers.get("Content-Type", "")
    assert "color-scheme" in stylesheet

    try:
        compose("stop", "cache")
        assert get("/health/")[0] == 200
        assert get("/")[0] == 200
    finally:
        compose("up", "-d", "--wait", "--wait-timeout", "90", "cache")

    try:
        compose("stop", "db")
        started = time.monotonic()
        status, body, _ = get("/health/")
        database_failure_seconds = round(time.monotonic() - started, 3)
        assert status == 503 and json.loads(body) == {"status": "unavailable"}
    finally:
        compose("up", "-d", "--wait", "--wait-timeout", "90", "db")
    assert get("/health/")[0] == 200
    result = {
        "task": "T-01", "result": "PASS", "project": config["name"],
        "database_volume": config["volumes"][volume]["name"],
        "web_binding": "127.0.0.1:8001", "private_services": ["db", "cache"],
        "migration_service_exit_code": 0, "non_root_web": True,
        "runtime": runtime, "http": {"home": 200, "health": 200, "stylesheet": 200},
        "cache_stopped": {"home": 200, "health": 200},
        "database_stopped": {"health": 503, "details_disclosed": False,
                             "response_seconds": database_failure_seconds},
        "services_restored": True,
        "scope": "Infrastructure only; catalogue cache invalidation and user scenarios not implemented",
    }
    (ROOT / "docs/evidence/sdd-t01-infra.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
