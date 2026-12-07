import uuid
from unittest.mock import patch

from django.core.cache import cache
from django.db import connection, transaction
from django.test import TransactionTestCase, override_settings
from django.test.utils import CaptureQueriesContext
from redis.exceptions import ConnectionError

from .catalog_cache import cache_key, read_catalog
from .models import CatalogEpoch
from .services import save_subject


class CacheTests(TransactionTestCase):
    def setUp(self):
        CatalogEpoch.objects.get_or_create(pk=1)
        self.settings_override = override_settings(CATALOG_CACHE_NAMESPACE="test-" + uuid.uuid4().hex)
        self.settings_override.enable()
        self.addCleanup(self.settings_override.disable)
        self.keys = []
        self.addCleanup(lambda: cache.delete_many(self.keys))

    def key(self):
        key = cache_key(CatalogEpoch.objects.get().revision)
        self.keys.append(key)
        return key

    def test_real_valkey_cold_warm_and_ttl(self):
        save_subject(title="Кеш")
        key = self.key()
        with CaptureQueriesContext(connection) as cold:
            self.assertEqual(read_catalog()[0]["title"], "Кеш")
        with CaptureQueriesContext(connection) as warm:
            self.assertEqual(read_catalog()[0]["title"], "Кеш")
        self.assertEqual((len(cold), len(warm)), (3, 1))
        self.assertIn("learning_catalogepoch", warm[0]["sql"])
        backend = cache._cache
        client = backend.get_client(key)
        self.assertGreater(client.ttl(cache.make_key(key)), 0)
        self.assertLessEqual(client.ttl(cache.make_key(key)), 60)

    def test_commit_and_rollback_visibility(self):
        subject = save_subject(title="До")
        old = self.key()
        read_catalog()
        try:
            with transaction.atomic():
                save_subject(pk=subject.pk, title="Откат")
                raise RuntimeError("rollback")
        except RuntimeError:
            pass
        self.assertIsNotNone(cache.get(old))
        self.assertEqual(read_catalog()[0]["title"], "До")
        save_subject(pk=subject.pk, title="После")
        self.assertIsNone(cache.get(old))
        self.key()
        self.assertEqual(read_catalog()[0]["title"], "После")

    def test_expected_read_write_delete_failures_fall_back(self):
        subject = save_subject(title="До")
        self.key()
        with patch("learning.catalog_cache.cache.get", side_effect=ConnectionError("probe")), patch(
                "learning.catalog_cache.cache.set", side_effect=ConnectionError("probe")):
            self.assertEqual(read_catalog()[0]["title"], "До")
        with patch("learning.catalog_cache.cache.delete", side_effect=ConnectionError("probe")):
            save_subject(pk=subject.pk, title="После")
        self.key()
        self.assertEqual(read_catalog()[0]["title"], "После")
