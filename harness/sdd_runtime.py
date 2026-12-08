"""Shared real-Docker probes, with isolated PostgreSQL databases and cache namespaces."""
from contextlib import contextmanager
import json
from pathlib import Path
import subprocess
import uuid

from check_docker import docker_environment, docker_executable

ROOT = Path(__file__).resolve().parents[1]


class Runtime:
    def __init__(self, track="sdd"):
        if track not in {"sdd", "vibe"}:
            raise ValueError("Unknown application track")
        self.track = track
        self.docker = docker_executable()
        self.environment = docker_environment(self.docker)

    def compose(self, *args, timeout=180):
        result = subprocess.run([self.docker, "compose", *args], cwd=ROOT / self.track, env=self.environment,
            capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout, check=True)
        return result.stdout.strip()

    def manage(self, *args, database=None, namespace=None):
        env = []
        if database:
            env += ["-e", f"POSTGRES_DB={database}"]
        if namespace:
            env += ["-e", f"CATALOG_CACHE_NAMESPACE={namespace}"]
        return self.compose("exec", "-T", *env, "web", "python", "manage.py", *args)

    def shell(self, source, **kwargs):
        return self.manage("shell", "-c", source, **kwargs)

    @contextmanager
    def database(self, label):
        name = f"sdd_{label}_" + uuid.uuid4().hex[:12]
        role = json.loads(self.compose("config", "--format", "json"))["services"]["db"]["environment"]["POSTGRES_USER"]
        self.compose("exec", "-T", "db", "createdb", "-U", role, name)
        try:
            self.manage("migrate", "--noinput", database=name)
            yield name
        finally:
            self.compose("exec", "-T", "db", "dropdb", "-U", role, name)
