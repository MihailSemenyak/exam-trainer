"""Disposable DB/schema probe, isolated so DNS/connect delays can be bounded."""
import json
import os


def database_status():
    from django.db import DatabaseError, connection
    from django.db.migrations.executor import MigrationExecutor

    try:
        executor = MigrationExecutor(connection)
        pending = executor.migration_plan(executor.loader.graph.leaf_nodes())
    except DatabaseError:
        return "unavailable"
    return "migrations_pending" if pending else "ready"


if __name__ == "__main__":
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
    import django
    from django.db import connections

    django.setup()
    try:
        print(json.dumps({"status": database_status()}))
    finally:
        connections.close_all()
