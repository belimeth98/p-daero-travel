from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("trips", "0004_flightschedule")]
    operations = [migrations.AddField(
        model_name="itinerary", name="google_place_id",
        field=models.CharField(blank=True, max_length=255, null=True),
    )]
