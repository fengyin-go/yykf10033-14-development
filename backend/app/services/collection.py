"""催收单领域服务：通用字段/状态来自基类，交班相关字段在登记时补默认值。"""
from __future__ import annotations

from typing import Any

from app.services.base import BaseModuleService


class CollectionService(BaseModuleService):
    MODULE = "collection"
    ENTITY = "催收单"
    OPERATION_TERM = "审核催收"
    LIST_FIELDS = ["关联合同", "关联还款", "逾期金额", "逾期天数", "催收方式", "催收日期",
                   "催收结果", "催收人员", "承诺日期", "承诺内容", "待办状态", "备注说明"]
    REQUIRED_FIELDS = ["关联合同", "逾期金额", "逾期天数"]
    STATUS_ORDER = ["草稿", "待审核", "催收中", "已回收"]
    ACTION_RULES = {"审核催收": "催收中", "升级措施": "待审核", "确认回收": "已回收"}
    NEGATIVE_ACTIONS = []

    # 交班字段在手工登记时可能留空，统一落成空串，避免下游读出 "None"。
    HANDOVER_DEFAULTS = {
        "关联还款": "",
        "承诺日期": "",
        "承诺内容": "",
        "催收人员": "",
        "催收日期": "",
        "催收结果": "",
    }

    def create_entry(self, values: dict[str, Any]) -> tuple[dict[str, Any] | None, list[str]]:
        normalized = dict(values)
        for field, default in self.HANDOVER_DEFAULTS.items():
            if normalized.get(field) is None:
                normalized[field] = default
        normalized.setdefault("待办状态", "在催")
        if not normalized.get("待办状态"):
            normalized["待办状态"] = "在催"
        return super().create_entry(normalized)
