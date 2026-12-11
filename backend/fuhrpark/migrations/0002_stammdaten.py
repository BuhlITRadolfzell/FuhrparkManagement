from django.db import migrations


def laden(apps, schema_editor):
    from fuhrpark.stammdaten import laden as stammdaten_laden

    stammdaten_laden(
        apps.get_model("fuhrpark", "Defektgruppe"),
        apps.get_model("fuhrpark", "Defekt"),
        apps.get_model("fuhrpark", "Fuehrerscheinklasse"),
    )


class Migration(migrations.Migration):
    dependencies = [("fuhrpark", "0001_initial")]
    operations = [migrations.RunPython(laden, migrations.RunPython.noop)]
