"""T-02: migrate a separate empty PostgreSQL database and test epoch data migration."""

import json
from pathlib import Path
import subprocess
import uuid

from check_docker import docker_environment, docker_executable

ROOT = Path(__file__).resolve().parents[1]


def main():
    docker = docker_executable()
    database = "sdd_t02_" + uuid.uuid4().hex[:16]

    def compose(*arguments):
        result = subprocess.run([docker, "compose", *arguments], cwd=ROOT / "sdd",
            env=docker_environment(docker), capture_output=True, text=True,
            encoding="utf-8", errors="replace", timeout=180, check=True)
        return result.stdout.strip()

    def management(*arguments):
        return compose("exec", "-T", "-e", f"POSTGRES_DB={database}",
                       "web", "python", "manage.py", *arguments)

    def shell(source):
        return json.loads(management("shell", "-c", source).splitlines()[-1])

    # Read configured role without printing the full resolved Compose config (contains secrets).
    config = json.loads(compose("config", "--format", "json"))
    role = config["services"]["db"]["environment"]["POSTGRES_USER"]
    compose("exec", "-T", "db", "createdb", "-U", role, database)
    try:
        initial = shell("import json; from django.db import connection; print(json.dumps(connection.introspection.table_names()))")
        assert initial == []
        print(management("migrate", "--noinput"))
        probe = '''import json
from django.apps import apps
from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from learning.models import CatalogEpoch
models=[model for label in ['learning','assessment'] for model in apps.get_app_config(label).get_models()]
tables=connection.introspection.table_names()
assert all(model._meta.db_table in tables for model in models)
executor=MigrationExecutor(connection)
assert not executor.migration_plan(executor.loader.graph.leaf_nodes())
assert list(CatalogEpoch.objects.values_list('id','revision'))==[(1,0)]
print(json.dumps({'models':[model.__name__ for model in models],'tables':[model._meta.db_table for model in models],'epoch':{'id':1,'revision':0},'unapplied_migrations':0}))
'''
        migrated = shell(probe)
        print(management("migrate", "--noinput"))
        assert shell(probe) == migrated
        print(management("migrate", "learning", "0001", "--noinput"))
        assert shell("import json; from learning.models import CatalogEpoch; print(json.dumps(CatalogEpoch.objects.count()))") == 0
        print(management("migrate", "--noinput"))
        assert shell(probe) == migrated
        result = {"task": "T-02", "result": "PASS", "database_engine": "PostgreSQL",
                  "isolated_database": database, "initial_tables": initial, "migrated": migrated,
                  "repeated_migrate": "PASS", "epoch_reverse_reapply": "PASS"}
    finally:
        compose("exec", "-T", "db", "dropdb", "-U", role, database)
        print("Temporary verification database removed")
    result["temporary_database_removed"] = True
    (ROOT / "docs/evidence/sdd-t02-schema.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
