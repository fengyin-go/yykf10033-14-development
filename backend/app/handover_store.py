"""催收交班数据仓库：交班批次、分派明细与班次实收池。

与业务模块表分开存放，避免通用资源接口把它们当成可随手增删的模块数据；
交班簿一旦提交就只做追加（重开时复用首批确认结果），不覆盖历史。
"""
from __future__ import annotations

from typing import Any

from app.seed import HANDOVER_SEED


class HandoverStore:
    def __init__(self) -> None:
        self.reset()

    def reset(self) -> None:
        self.batches: list[dict[str, Any]] = [
            dict(row) for row in HANDOVER_SEED.get("batches", [])
        ]
        self.items: list[dict[str, Any]] = [
            dict(row) for row in HANDOVER_SEED.get("items", [])
        ]
        self.receipts: list[dict[str, Any]] = [
            dict(row) for row in HANDOVER_SEED.get("receipts", [])
        ]

    def next_id(self, table: list[dict[str, Any]]) -> int:
        return max((int(row.get("id", 0)) for row in table), default=0) + 1


handover_store = HandoverStore()
