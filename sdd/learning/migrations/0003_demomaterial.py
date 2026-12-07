from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    dependencies = [("learning", "0002_seed_catalog_epoch")]
    operations = [migrations.CreateModel(
        name="DemoMaterial",
        fields=[
            ("key", models.CharField(max_length=80, primary_key=True, serialize=False)),
            ("question", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, to="learning.learningquestion")),
            ("subject", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, to="learning.subject")),
            ("topic", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, to="learning.topic")),
        ],
        options={"constraints": [models.CheckConstraint(condition=(
            models.Q(subject__isnull=True, topic__isnull=True) |
            models.Q(subject__isnull=True, question__isnull=True) |
            models.Q(topic__isnull=True, question__isnull=True)), name="demo_reference_at_most_one")]},
    )]
