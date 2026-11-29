"""通用接口契约；模块字段由领域服务持有，不再为每个模块复制一份模型类。"""
from __future__ import annotations

from typing import Any, Generic, TypeVar

from pydantic import BaseModel, Field

T = TypeVar("T")


class PageResult(BaseModel, Generic[T]):
    items: list[T]
    total: int
    page: int = 1
    size: int = 20


class ActionResult(BaseModel):
    ok: bool
    message: str
    entry: dict[str, Any] | None = None
    data: dict[str, Any] | None = None


class EntryPayload(BaseModel):
    values: dict[str, Any] = Field(default_factory=dict)
    remark: str | None = None


class ActionPayload(BaseModel):
    action: str
    remark: str | None = None


class BatchPayload(BaseModel):
    """成批交班：可勾催收单或直接指定还款期次，二者会合并去重。"""
    collection_ids: list[int] = Field(default_factory=list)
    repayment_ids: list[int] = Field(default_factory=list)
    handover_team: str | None = None
    handover_leader: str | None = None
    receiving_team: str | None = None
    receiving_clerk: str | None = None
    remark: str | None = None


class ClaimPayload(BaseModel):
    claimant: str
    verify_date: str | None = None
    verify_owner: str | None = None


class TransferPayload(BaseModel):
    from_claimant: str
    to_claimant: str


class ReturnPayload(BaseModel):
    operator: str = ""
    reason: str | None = None


class FollowupPayload(BaseModel):
    claimant: str = ""
    item_id: int | None = None
    repayment_id: int | None = None

