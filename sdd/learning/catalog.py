"""One lock order and revision boundary for supported catalogue writes."""
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass

from django.db import transaction
from django.dispatch import Signal

from .models import CatalogEpoch

catalog_committed = Signal()


@dataclass
class CatalogWrite:
    previous_revision: int

    def touch(self):
        # Coalesce writes in SQL, so arbitrary enclosing savepoint rollback also
        # rolls back the dirty marker and its on_commit callback automatically.
        updated = CatalogEpoch.objects.filter(pk=1, revision=self.previous_revision).update(
            revision=self.previous_revision + 1)
        if updated:
            previous, revision = self.previous_revision, self.previous_revision + 1
            transaction.on_commit(lambda: catalog_committed.send_robust(
                sender=CatalogEpoch, previous_revision=previous, revision=revision))


_active_write = ContextVar("catalog_write", default=None)


def active_write():
    return _active_write.get()


@contextmanager
def catalog_write():
    """Lock epoch before entities; SQL state and callbacks follow savepoint rollback."""
    existing = active_write()
    if existing is not None:
        with transaction.atomic():
            yield existing
        return

    with transaction.atomic():
        epoch = CatalogEpoch.objects.select_for_update().get(pk=1)
        state = CatalogWrite(epoch.revision)
        token = _active_write.set(state)
        try:
            yield state
        finally:
            _active_write.reset(token)
