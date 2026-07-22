"""跨 SQLite 与 MySQL 的数据库批量写入工具。"""

from __future__ import annotations

from collections import OrderedDict
from collections.abc import Mapping, Sequence

from django.db import connection
from django.utils import timezone


def bulk_upsert(model, objects, *, unique_fields, update_fields, batch_size=None):
    """执行批量 upsert。

    MySQL 的 `ON DUPLICATE KEY UPDATE` 由主键/唯一索引自行触发，因此不能向
    Django 传入 `unique_fields`；SQLite/PostgreSQL 本地测试则需要显式传入。
    """
    conflict_kwargs = {}
    if connection.vendor != "mysql":
        conflict_kwargs["unique_fields"] = unique_fields
    return model.objects.bulk_create(
        objects,
        update_conflicts=True,
        update_fields=update_fields,
        batch_size=batch_size,
        **conflict_kwargs,
    )


def iter_batches(items: Sequence, batch_size: int):
    """按固定大小切分列表，避免同步命令一次性持有过多行锁。"""
    size = max(1, int(batch_size or 1))
    for index in range(0, len(items), size):
        yield items[index : index + size]


def bulk_upsert_by_id(model, defaults_by_id: Mapping[int, Mapping], *, batch_size: int | None = None) -> int:
    """按主键批量 upsert 字典数据，并显式维护 auto_now 字段。

    `update_or_create()` 会为每条记录执行 select + insert/update；同步落库量大时
    会放大数据库往返和索引维护成本。这里改为按字段集合分组后批量写入，同时
    只更新每条记录实际提供的字段，避免把缺失字段覆盖成模型默认值。
    """
    if not defaults_by_id:
        return 0

    pk_name = model._meta.pk.name
    now = timezone.now()
    auto_now_fields = [
        field.name
        for field in model._meta.concrete_fields
        if getattr(field, "auto_now", False) and field.name != pk_name
    ]
    groups: OrderedDict[tuple[str, ...], list] = OrderedDict()
    for object_id, defaults in defaults_by_id.items():
        values = dict(defaults)
        for field_name in auto_now_fields:
            values.setdefault(field_name, now)
        update_fields = tuple(sorted(name for name in values if name != pk_name))
        if not update_fields:
            continue
        groups.setdefault(update_fields, []).append(model(**{pk_name: object_id, **values}))

    written = 0
    for update_fields, objects in groups.items():
        bulk_upsert(
            model,
            objects,
            unique_fields=[pk_name],
            update_fields=list(update_fields),
            batch_size=batch_size,
        )
        written += len(objects)
    return written
