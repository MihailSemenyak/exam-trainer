"""Bounded shared cache. PostgreSQL revision is the consistency boundary."""
import logging
import pickle

from django.conf import settings
from django.core.cache import cache
from django.dispatch import receiver
from redis.exceptions import RedisError

from .catalog import catalog_committed
from .models import CatalogEpoch

logger = logging.getLogger(__name__)
CACHE_ERRORS = (RedisError, OSError, pickle.UnpicklingError, EOFError)


def cache_key(revision):
    return f"catalog:v1:{settings.CATALOG_CACHE_NAMESPACE}:r{revision}"


def read_catalog():
    from .selectors import database_snapshot
    if not settings.CATALOG_CACHE_ENABLED:
        return database_snapshot()
    revision = CatalogEpoch.objects.values_list("revision", flat=True).get(pk=1)
    key = cache_key(revision)
    try:
        result = cache.get(key)
        if isinstance(result, list):
            return result
    except CACHE_ERRORS:
        logger.warning("Catalogue cache read unavailable")
    result = database_snapshot()
    try:
        cache.set(key, result, timeout=60)
    except CACHE_ERRORS:
        logger.warning("Catalogue cache write unavailable")
    return result


@receiver(catalog_committed, dispatch_uid="learning.invalidate_catalog")
def invalidate_catalog(sender, previous_revision, **kwargs):
    if not settings.CATALOG_CACHE_ENABLED:
        return
    try:
        cache.delete(cache_key(previous_revision))
    except CACHE_ERRORS:
        logger.warning("Catalogue cache invalidation unavailable")
