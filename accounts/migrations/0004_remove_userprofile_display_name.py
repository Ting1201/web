from django.db import migrations


class Migration(migrations.Migration):

    dependencies = [
        ("accounts", "0003_alter_userprofile_phone"),
    ]

    operations = [
        migrations.RemoveField(
            model_name="userprofile",
            name="display_name",
        ),
    ]
