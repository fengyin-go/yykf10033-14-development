"""催收交班接口：成批下发接班簿、核认认领、交接、催办和夜班实收回写。

固定前缀 `/api/handover` 必须先于通用资源路由注册，否则会被 `/api/{module}` 抢先匹配。
"""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Query

from app.schemas import (
    ActionResult,
    BatchPayload,
    ClaimPayload,
    FollowupPayload,
    ReturnPayload,
    TransferPayload,
)
from app.services.handover import handover_service

router = APIRouter(prefix="/api/handover", tags=["催收交班"])


def _result(entry: dict[str, Any] | None, message: str, **extra: Any) -> ActionResult:
    return ActionResult(ok=entry is not None, message=message, entry=entry, **extra)


@router.get("/pool")
def collection_pool(contract: str = Query(default="")) -> dict[str, Any]:
    """催收簿勾选池：同合同各账期的欠款、结清状态和原催收归属。"""
    return handover_service.collection_pool(contract)


@router.get("/workbench")
def workbench() -> dict[str, Any]:
    """接班工作台：批次、已领期次、缺签事项和冲突记录。"""
    return handover_service.workbench()


@router.get("/batches")
def list_batches(contract: str = Query(default="")) -> dict[str, Any]:
    return handover_service.list_batches(contract)


@router.get("/batches/{batch_id}")
def batch_detail(batch_id: int) -> dict[str, Any]:
    detail = handover_service.batch_detail(batch_id)
    return detail or {"batch": None, "items": [], "message": f"交班簿 {batch_id} 不存在"}


@router.post("/batches", response_model=ActionResult)
def create_batch(payload: BatchPayload) -> ActionResult:
    values = payload.model_dump()
    entry, message, view = handover_service.create_batch(values)
    return _result(entry, message, data=view)


@router.post("/batches/{batch_id}/reopen", response_model=ActionResult)
def reopen_batch(batch_id: int) -> ActionResult:
    entry, message = handover_service.reopen_batch(batch_id)
    return _result(entry, message, data=handover_service.batch_detail(batch_id))


@router.post("/items/{item_id}/claim", response_model=ActionResult)
def claim_item(item_id: int, payload: ClaimPayload) -> ActionResult:
    entry, message = handover_service.claim(
        item_id,
        payload.claimant,
        verify_date=(payload.verify_date or "").strip(),
        verify_owner=(payload.verify_owner or "").strip(),
    )
    return _result(entry, message)


@router.post("/items/{item_id}/transfer", response_model=ActionResult)
def transfer_item(item_id: int, payload: TransferPayload) -> ActionResult:
    entry, message = handover_service.transfer(
        item_id, payload.from_claimant.strip(), payload.to_claimant)
    return _result(entry, message)


@router.post("/items/{item_id}/return", response_model=ActionResult)
def return_item(item_id: int, payload: ReturnPayload) -> ActionResult:
    entry, message = handover_service.return_item(
        item_id, payload.operator.strip(), (payload.reason or "").strip())
    return _result(entry, message)


@router.post("/batches/{batch_id}/hand-back", response_model=ActionResult)
def hand_back_out(batch_id: int) -> ActionResult:
    entry, message = handover_service.hand_back_out(batch_id)
    return _result(entry, message, data=handover_service.batch_detail(batch_id))


@router.post("/batches/{batch_id}/followup", response_model=ActionResult)
def submit_followup(batch_id: int, payload: FollowupPayload) -> ActionResult:
    entry, message = handover_service.submit_followup(
        batch_id,
        payload.claimant.strip(),
        item_id=payload.item_id,
        repayment_id=payload.repayment_id,
    )
    return _result(entry, message)


@router.post("/receipts/writeback", response_model=ActionResult)
def writeback_receipts() -> ActionResult:
    count, written = handover_service.writeback_receipts()
    return ActionResult(
        ok=True,
        message=f"夜班实收已回写{count}笔，催收待办同步撤下结清账期",
        entry={"written": written},
    )
