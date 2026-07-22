from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("backtest_shares", "0001_initial"),
    ]

    operations = [
        migrations.AlterField(
            model_name="backtestshare",
            name="strategy_type",
            field=models.CharField(
                choices=[
                    ("grid", "固定价格网格"),
                    ("daily_drop", "跌幅加仓"),
                    ("drawdown", "回撤档位买入"),
                    ("position_loss", "持仓亏损加仓"),
                ],
                db_index=True,
                max_length=32,
                verbose_name="策略类型",
            ),
        ),
    ]
