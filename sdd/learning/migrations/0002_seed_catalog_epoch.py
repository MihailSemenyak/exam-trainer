from django.db import migrations


def seed_epoch(apps, schema_editor):
    epoch = apps.get_model("learning", "CatalogEpoch")
    epoch.objects.using(schema_editor.connection.alias).get_or_create(pk=1, defaults={"revision": 0})


def remove_epoch(apps, schema_editor):
    apps.get_model("learning", "CatalogEpoch").objects.using(schema_editor.connection.alias).filter(pk=1).delete()


class Migration(migrations.Migration):
    dependencies = [("learning", "0001_initial")]
    operations = [migrations.RunPython(seed_epoch, remove_epoch)]
