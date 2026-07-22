from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("backtest_shares", "0002_alter_backtestshare_strategy_type"),
    ]

    operations = [
        migrations.AlterField(
            model_name="backtestshare",
            name="schema_version",
            field=models.PositiveSmallIntegerField(default=2, verbose_name="快照协议版本"),
        ),
    ]
