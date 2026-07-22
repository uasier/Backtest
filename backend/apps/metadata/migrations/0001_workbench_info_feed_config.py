import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):
    initial = True

    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="WorkbenchInfoFeedConfig",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("singleton_key", models.CharField(default="default", max_length=32, unique=True, verbose_name="单例键")),
                ("enabled", models.BooleanField(default=False, verbose_name="是否启用")),
                ("title", models.CharField(blank=True, default="项目增量信息填写", max_length=120, verbose_name="标题")),
                ("content", models.TextField(blank=True, default="", verbose_name="内容")),
                ("action_text", models.CharField(blank=True, default="立即填写", max_length=40, verbose_name="按钮文案")),
                ("action_url", models.URLField(blank=True, default="", max_length=1024, verbose_name="跳转链接")),
                ("start_at", models.DateTimeField(blank=True, null=True, verbose_name="开始时间")),
                ("end_at", models.DateTimeField(blank=True, null=True, verbose_name="结束时间")),
                ("tone", models.CharField(choices=[("info", "信息"), ("warning", "提醒"), ("success", "完成")], default="info", max_length=16, verbose_name="视觉类型")),
                ("created_at", models.DateTimeField(auto_now_add=True, verbose_name="创建时间")),
                ("updated_at", models.DateTimeField(auto_now=True, verbose_name="更新时间")),
                ("updated_by", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="updated_workbench_info_feed_configs", to=settings.AUTH_USER_MODEL, verbose_name="更新人")),
            ],
            options={
                "verbose_name": "工作台信息流配置",
                "verbose_name_plural": "工作台信息流配置",
                "db_table": "workbench_info_feed_configs",
            },
        ),
    ]
