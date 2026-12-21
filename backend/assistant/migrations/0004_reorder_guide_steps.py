from django.db import migrations


def swap_steps(apps, schema_editor):
    Guide = apps.get_model("assistant", "TripGuide")
    for guide in Guide.objects.using(schema_editor.connection.alias).all().iterator():
        # Style → places → appointments → review. Preserve every existing answer.
        if guide.purpose == "GENERATE":
            guide.step = {1: 2, 2: 1}.get(guide.step, guide.step)
            guide.skipped_steps = sorted({{1: 2, 2: 1}.get(step, step) for step in guide.skipped_steps})
        guide.revision += 1
        guide.save(using=schema_editor.connection.alias, update_fields=["step", "skipped_steps", "revision"])


class Migration(migrations.Migration):
    dependencies = [("assistant", "0003_trip_guide")]
    operations = [migrations.RunPython(swap_steps, swap_steps)]
