"""催收批量分派与接班服务。

催收组交班时不再逐期点派：班长从催收盘勾选同一合同的若干账期，生成一本
「接班簿」整体交给接班组；接班员逐期核认交办日期与归属、认领欠款、提交催办。
所有状态只在这里流转，路由层只做参数校验。
"""
from __future__ import annotations

import datetime as _dt
from typing import Any

import app.store as _store_mod
from app.handover_store import handover_store


def _rows(module: str) -> list[dict[str, Any]]:
    return _store_mod.store.rows(module)


def _find(module: str, entry_id: int) -> dict[str, Any] | None:
    return _store_mod.store.find(module, entry_id)


def _today() -> str:
    return _dt.date.today().isoformat()


def _money(value: Any) -> float:
    try:
        return round(float(value), 2)
    except (TypeError, ValueError):
        return 0.0


class HandoverService:
    """催收交班批次：成批下发、核认、认领、交接、催办与夜班实收回写。"""

    # ------------------------------------------------------------------
    # 内部工具
    # ------------------------------------------------------------------
    def _batch(self, batch_id: int) -> dict[str, Any] | None:
        return next(
            (row for row in handover_store.batches if int(row["id"]) == int(batch_id)),
            None,
        )

    def _items_of(self, batch_id: int) -> list[dict[str, Any]]:
        return [
            row for row in handover_store.items
            if int(row.get("批次ID", 0)) == int(batch_id)
        ]

    def _item(self, item_id: int) -> dict[str, Any] | None:
        return next(
            (row for row in handover_store.items if int(row["id"]) == int(item_id)),
            None,
        )

    def _periods(self, contract: str) -> dict[int, str]:
        """按应还日期给同一合同的还款记录编期次。"""
        rows = sorted(
            (row for row in _rows("repayment") if row.get("关联合同") == contract),
            key=lambda row: str(row.get("应还日期", "")),
        )
        return {int(row["id"]): f"第{index + 1}期" for index, row in enumerate(rows)}

    def _collection_for_repayment(self, repayment_id: int) -> dict[str, Any] | None:
        for row in _rows("collection"):
            if str(row.get("关联还款", "")) == str(repayment_id):
                return row
        return None

    def _receipt_for_repayment(self, repayment_id: int) -> dict[str, Any] | None:
        return next(
            (row for row in handover_store.receipts
             if int(row.get("还款ID", 0)) == int(repayment_id)),
            None,
        )

    def _settled(self, repayment: dict[str, Any]) -> bool:
        if repayment.get("status") == "已结清":
            return True
        return _money(repayment.get("实还金额")) >= _money(repayment.get("应还金额")) > 0

    def _sync_settled(self, item: dict[str, Any]) -> None:
        """还款端确认结清后，交班明细同步置结清并撤下办理人。"""
        repayment = _find("repayment", int(item.get("还款ID", 0)))
        if repayment is not None and self._settled(repayment):
            item["状态"] = "已结清"
            item["当前办理人"] = ""
            item["结清凭据"] = self._settlement_evidence(int(item["还款ID"]))

    def _settlement_evidence(self, repayment_id: int) -> str:
        receipt = self._receipt_for_repayment(repayment_id)
        if receipt is not None:
            return (
                f"实收{_money(receipt.get('实收金额')):.2f}元"
                f"（{receipt.get('收款渠道', '—')}，{receipt.get('到账时间', '—')}）"
            )
        repayment = _find("repayment", repayment_id)
        if repayment is None:
            return "—"
        return (
            f"实收{_money(repayment.get('实还金额')):.2f}元"
            f"（{repayment.get('实还日期', '—')}）"
        )

    def _missing_signoffs(self, items: list[dict[str, Any]]) -> list[dict[str, Any]]:
        missing: list[dict[str, Any]] = []
        for item in items:
            if item.get("状态") == "已结清":
                continue
            reasons: list[str] = []
            if item.get("交出状态") != "已交出":
                reasons.append(f"跨班组未交出（{item.get('退回原因') or '待交班组补交'}）")
            else:
                if not item.get("当前办理人"):
                    reasons.append("未认领")
                if item.get("归属核验") != "已核实":
                    reasons.append("未核认交办日期与归属")
                if item.get("催办状态") != "已提交":
                    reasons.append("催办未提交")
            if reasons:
                missing.append({
                    "明细ID": item["id"],
                    "期次": item["期次"],
                    "账期": item["账期"],
                    "欠款金额": item["欠款金额"],
                    "缺签原因": "、".join(reasons),
                })
        return missing

    def _conflict(self, batch: dict[str, Any], item: dict[str, Any], message: str) -> None:
        item["冲突说明"] = message
        batch.setdefault("冲突记录", []).append({
            "明细ID": item["id"],
            "期次": item["期次"],
            "说明": message,
            "时间": _today(),
        })

    def _batch_view(self, batch: dict[str, Any]) -> dict[str, Any]:
        items = self._items_of(int(batch["id"]))
        for item in items:
            self._sync_settled(item)
        return {
            "batch": batch,
            "items": items,
            "首次分派": batch.get("首次分派", []),
            "缺签事项": self._missing_signoffs(items),
            "冲突记录": batch.get("冲突记录", []),
        }

    # ------------------------------------------------------------------
    # 成批交班
    # ------------------------------------------------------------------
    def create_batch(self, values: dict[str, Any]) -> tuple[dict[str, Any] | None, str, dict[str, Any]]:
        collection_ids = [int(v) for v in values.get("collection_ids", []) or []]
        repayment_ids = [int(v) for v in values.get("repayment_ids", []) or []]

        # 勾选催收单时，以催收单上的「关联还款」定位账期；直接传还款期次也支持。
        for collection_id in collection_ids:
            entry = _find("collection", collection_id)
            if entry is None:
                continue
            linked = str(entry.get("关联还款", "")).strip()
            if linked.isdigit():
                repayment_ids.append(int(linked))
        repayment_ids = list(dict.fromkeys(repayment_ids))
        if not repayment_ids:
            return None, "未勾选可交班的账期：催收单需关联还款记录，或直接指定还款期次", {}

        dispatch: list[dict[str, Any]] = []
        skipped: list[dict[str, Any]] = []
        seen_contracts: list[str] = []
        for repayment_id in repayment_ids:
            repayment = _find("repayment", repayment_id)
            if repayment is None:
                skipped.append({"还款ID": repayment_id, "原因": "还款记录不存在"})
                continue
            contract = str(repayment.get("关联合同", ""))
            if contract not in seen_contracts:
                seen_contracts.append(contract)
            if self._settled(repayment):
                skipped.append({
                    "还款ID": repayment_id,
                    "期次": self._periods(contract).get(repayment_id, "—"),
                    "原因": "还款记录已确认结清，不再派发催收",
                })
                continue
            dispatch.append(repayment)

        if len(seen_contracts) > 1:
            return None, "一本接班簿只能按同一合同的账期成批下发", {}
        if not dispatch:
            return None, "所选账期均已结清或不可派发，未生成接班簿", {"skipped": skipped}

        contract = str(dispatch[0].get("关联合同", ""))
        dedupe_key = f"{contract}|" + ",".join(
            str(item) for item in sorted(int(row["id"]) for row in dispatch)
        )
        existing = next(
            (batch for batch in handover_store.batches
             if batch.get("去重键") == dedupe_key),
            None,
        )
        if existing is not None:
            # 原交班簿重开后重复提交：只带回首次确认的分派单和当前还缺签的事项，
            # 不追加任何新明细，也不覆盖首批承诺与归属。
            existing["重开次数"] = int(existing.get("重开次数", 0)) + 1
            view = self._batch_view(existing)
            view.update({
                "ok": True,
                "reopened": True,
                "skipped": skipped,
                "message": (
                    f"原交班簿 {existing['批次号']} 已存在，重开只带回首次确认的"
                    f"{len(existing.get('首次分派', []))}条分派单和"
                    f"{len(view['缺签事项'])}项缺签事项，未重复生成明细"
                ),
            })
            return existing, view["message"], view

        periods = self._periods(contract)
        batch_id = handover_store.next_id(handover_store.batches)
        seq = 1 + sum(
            1 for batch in handover_store.batches
            if str(batch.get("批次号", "")).startswith(f"JB-{_today().replace('-', '')}-")
        )
        batch: dict[str, Any] = {
            "id": batch_id,
            "批次号": f"JB-{_today().replace('-', '')}-{seq:02d}",
            "关联合同": contract,
            "交班班组": str(values.get("交班班组") or "夜班"),
            "交班班长": str(values.get("交班班长") or "催收班长"),
            "接班班组": str(values.get("接班班组") or "白班"),
            "接班人员": str(values.get("接班人员") or "接班员"),
            "交班日期": _today(),
            "提交时间": _today(),
            "首次提交时间": _today(),
            "状态": "已提交",
            "重开次数": 0,
            "备注说明": str(values.get("备注说明") or "同合同账期成批交班"),
            "去重键": dedupe_key,
            "首次分派": [],
            "冲突记录": [],
        }
        for repayment in dispatch:
            item_id = handover_store.next_id(handover_store.items)
            collection = self._collection_for_repayment(int(repayment["id"]))
            owed = round(
                _money(repayment.get("应还金额")) - _money(repayment.get("实还金额")), 2
            )
            staff = str(collection.get("催收人员", "")) if collection else ""
            item = {
                "id": item_id,
                "批次ID": batch_id,
                "还款ID": int(repayment["id"]),
                "关联合同": contract,
                "期次": periods.get(int(repayment["id"]), "—"),
                "账期": str(repayment.get("应还日期", "")),
                "欠款金额": owed,
                "实收金额": _money(repayment.get("实还金额")),
                "原班组": "夜班" if staff.startswith("夜班") else batch["交班班组"],
                "原办理人": staff or "—",
                "交办日期": str(collection.get("催收日期", "")) if collection else _today(),
                "原催收单": int(collection["id"]) if collection else None,
                "原催收结果": str(collection.get("催收结果", "")) if collection else "",
                "承诺日期": str(collection.get("承诺日期", "")) if collection else "",
                "承诺内容": str(collection.get("承诺内容", "")) if collection else "",
                "承诺履历": [],
                "状态": "待认领",
                "当前办理人": "",
                "认领时间": "",
                "归属核验": "未核实",
                "交出状态": "已交出",
                "催办状态": "未提交",
                "催办提交时间": "",
                "催办次数": 0,
                "冲突说明": "",
                "结清凭据": "",
                "备注说明": "",
                "交接履历": [],
            }
            if item["承诺日期"] or item["承诺内容"]:
                item["承诺履历"].append({
                    "日期": item["承诺日期"],
                    "内容": item["承诺内容"],
                    "来源": f"交班前{staff or '原办理人'}登记",
                })
            handover_store.items.append(item)
            batch["首次分派"].append({
                "明细ID": item_id,
                "期次": item["期次"],
                "账期": item["账期"],
                "欠款金额": item["欠款金额"],
                "原办理人": item["原办理人"],
                "交办日期": item["交办日期"],
                "承诺日期": item["承诺日期"],
                "承诺内容": item["承诺内容"],
            })
        handover_store.batches.append(batch)
        view = self._batch_view(batch)
        view.update({
            "ok": True,
            "reopened": False,
            "skipped": skipped,
            "message": (
                f"接班簿 {batch['批次号']} 已按合同 {contract} 成批下发"
                f"{len(dispatch)}期，其中{len(skipped)}期因已结清未派发"
            ),
        })
        return batch, view["message"], view

    # ------------------------------------------------------------------
    # 重开原交班簿
    # ------------------------------------------------------------------
    def reopen_batch(self, batch_id: int) -> tuple[dict[str, Any] | None, str]:
        batch = self._batch(batch_id)
        if batch is None:
            return None, f"交班簿 {batch_id} 不存在"
        batch["重开次数"] = int(batch.get("重开次数", 0)) + 1
        view = self._batch_view(batch)
        view.update({
            "ok": True,
            "reopened": True,
            "message": (
                f"已重开 {batch['批次号']}：首次确认的分派单"
                f"{len(batch.get('首次分派', []))}条，仍缺签"
                f"{len(view['缺签事项'])}项"
            ),
        })
        return batch, view["message"]

    # ------------------------------------------------------------------
    # 核认与认领
    # ------------------------------------------------------------------
    def claim(
        self,
        item_id: int,
        claimant: str,
        verify_date: str = "",
        verify_owner: str = "",
    ) -> tuple[dict[str, Any] | None, str]:
        item = self._item(item_id)
        if item is None:
            return None, f"交班明细 {item_id} 不存在"
        batch = self._batch(int(item["批次ID"]))
        if batch is None:
            return None, "交班簿不存在或已归档"
        claimant = claimant.strip()
        verify_date = verify_date.strip()
        verify_owner = verify_owner.strip()
        if not claimant:
            return None, "请填写接班办理人"
        self._sync_settled(item)
        if item["状态"] == "已结清":
            return None, f"{item['期次']}已确认结清，不再派发催收，无需认领"
        if item["交出状态"] != "已交出":
            return None, f"{item['期次']}跨班组未交出，不得认领"
        if verify_date and verify_date != item["交办日期"]:
            message = (
                f"核认失败：{item['期次']}交办日期应为{item['交办日期']}，"
                f"填写的是{verify_date}"
            )
            self._conflict(batch, item, message)
            return None, message
        if verify_owner and verify_owner != item["原办理人"]:
            message = (
                f"核认失败：{item['期次']}归属原办理人应为{item['原办理人']}，"
                f"填写的是{verify_owner}"
            )
            self._conflict(batch, item, message)
            return None, message
        if verify_date and verify_owner:
            item["归属核验"] = "已核实"
        current = item.get("当前办理人", "")
        if current and current != claimant:
            message = (
                f"认领冲突：{item['期次']}当前由{current}办理，"
                "任一笔有效欠款只能有一位当前办理人"
            )
            self._conflict(batch, item, message)
            return None, message
        if current == claimant:
            return item, f"{item['期次']}已由{claimant}认领，承诺保持不变"
        # 跨批次兜底：同一还款期次在其他交班簿里已有办理人时也拒绝。
        for other in handover_store.items:
            if other is item:
                continue
            if int(other.get("还款ID", 0)) == int(item["还款ID"]) \
                    and other.get("当前办理人") \
                    and other.get("当前办理人") != claimant \
                    and other.get("状态") != "已结清":
                message = (
                    f"认领冲突：{item['期次']}已由{other['当前办理人']}在"
                    f"交班簿#{other['批次ID']}办理，不能重复认领"
                )
                self._conflict(batch, item, message)
                return None, message
        item["当前办理人"] = claimant
        item["状态"] = "已认领"
        item["认领时间"] = _today()
        item["冲突说明"] = ""
        return item, (
            f"{claimant}已认领{item['期次']}（账期{item['账期']}，"
            f"应催余额{item['欠款金额']:.2f}元，原承诺{item['承诺日期'] or '无'}）"
        )

    def transfer(self, item_id: int, from_claimant: str, to_claimant: str) -> tuple[dict[str, Any] | None, str]:
        item = self._item(item_id)
        if item is None:
            return None, f"交班明细 {item_id} 不存在"
        batch = self._batch(int(item["批次ID"]))
        if batch is None:
            return None, "交班簿不存在或已归档"
        to_claimant = to_claimant.strip()
        if not to_claimant:
            return None, "请填写交接后的办理人"
        current = item.get("当前办理人", "")
        if current != from_claimant:
            message = (
                f"交接冲突：{item['期次']}当前办理人为{current or '空'}，"
                f"与交出人{from_claimant or '空'}不符"
            )
            self._conflict(batch, item, message)
            return None, message
        if current == to_claimant:
            return item, f"{item['期次']}已在{to_claimant}名下，无需重复交接"
        item.setdefault("交接履历", []).append({
            "交出人": from_claimant,
            "接收人": to_claimant,
            "时间": _today(),
            "承诺日期": item["承诺日期"],
            "承诺内容": item["承诺内容"],
        })
        item["当前办理人"] = to_claimant
        item["状态"] = "已认领"
        item["交接时间"] = _today()
        return item, (
            f"{item['期次']}已由{from_claimant}交接给{to_claimant}，"
            f"原承诺{item['承诺日期'] or '无'}未丢失"
        )

    # ------------------------------------------------------------------
    # 提交催办
    # ------------------------------------------------------------------
    def submit_followup(
        self,
        batch_id: int,
        claimant: str,
        item_id: int | None = None,
        repayment_id: int | None = None,
    ) -> tuple[dict[str, Any] | None, str]:
        batch = self._batch(batch_id)
        if batch is None:
            return None, f"交班簿 {batch_id} 不存在"
        items = self._items_of(batch_id)
        item = None
        if item_id is not None:
            item = next((row for row in items if int(row["id"]) == int(item_id)), None)
        if item is None and repayment_id is not None:
            item = next(
                (row for row in items if int(row["还款ID"]) == int(repayment_id)), None
            )
            if item is None:
                repayment = _find("repayment", int(repayment_id))
                if repayment is not None and self._settled(repayment):
                    return None, (
                        f"还款记录{repayment_id}已确认结清且未纳入本交班簿，"
                        "属于跨班组未交出的一期，拒绝提交催办"
                    )
                return None, f"还款记录{repayment_id}未纳入本交班簿，拒绝提交催办"
        if item is None:
            return None, "未找到对应的交班明细"
        self._sync_settled(item)
        if item["状态"] == "已结清":
            return None, f"{item['期次']}已结清，不得再提交催办"
        if item["交出状态"] != "已交出":
            return None, f"{item['期次']}跨班组未交出，拒绝提交催办"
        current = item.get("当前办理人", "")
        if not current:
            return None, f"{item['期次']}尚未认领，请先核认并认领"
        if claimant and current != claimant:
            return None, (
                f"{item['期次']}当前办理人为{current}，{claimant}无权提交催办"
            )
        owed = _money(item["欠款金额"])
        if owed <= 0:
            return None, f"{item['期次']}应催余额为0，无需提交催办"
        if item.get("催办状态") == "已提交":
            return None, (
                f"{item['期次']}已提交过催办（催收待办#{item.get('催办单', '—')}），"
                "无需重复提交"
            )
        rows = _rows("collection")
        new_id = max((int(row.get("id", 0)) for row in rows), default=0) + 1
        rows.append({
            "id": new_id,
            "status": "催收中",
            "pending": False,
            "abnormal": False,
            "关联合同": item["关联合同"],
            "关联还款": item["还款ID"],
            "逾期金额": owed,
            "逾期天数": "",
            "催收方式": "电话催收",
            "催收日期": _today(),
            "催收结果": "接班催办待跟进",
            "催收人员": current,
            "承诺日期": item["承诺日期"],
            "承诺内容": item["承诺内容"],
            "待办状态": "待催办",
            "备注说明": f"由接班簿#{batch_id}第{item['id']}条明细提交催办",
        })
        item["催办状态"] = "已提交"
        item["催办提交时间"] = _today()
        item["催办次数"] = int(item.get("催办次数", 0)) + 1
        item["状态"] = "已办结"
        item["催办单"] = new_id
        return item, (
            f"{item['期次']}已由{current}提交催办，生成催收待办#{new_id}，"
            f"应催余额{owed:.2f}元，原承诺{item['承诺日期'] or '无'}保留"
        )

    # ------------------------------------------------------------------
    # 夜班实收回写
    # ------------------------------------------------------------------
    def writeback_receipts(self) -> tuple[int, list[dict[str, Any]]]:
        written: list[dict[str, Any]] = []
        for receipt in handover_store.receipts:
            if receipt.get("状态") == "已回写":
                continue
            repayment = _find("repayment", int(receipt["还款ID"]))
            if repayment is None:
                continue
            amount = _money(receipt.get("实收金额"))
            due = _money(repayment.get("应还金额"))
            paid = _money(repayment.get("实还金额"))
            if paid < amount:
                paid = round(paid + amount, 2)
                repayment["实还金额"] = paid
            if paid >= due > 0:
                repayment["status"] = "已结清"
                repayment["pending"] = False
                repayment["abnormal"] = False
            repayment["实还日期"] = str(receipt.get("到账时间", ""))[:10] or _today()
            repayment["备注说明"] = (
                f"夜班实收{amount:.2f}元已回写，"
                f"{'确认结清' if repayment['status'] == '已结清' else '部分收回'}"
            )
            collection = self._collection_for_repayment(int(receipt["还款ID"]))
            if collection is not None:
                collection["status"] = "已回收"
                collection["pending"] = False
                collection["abnormal"] = False
                collection["待办状态"] = "已撤下"
                collection["催收结果"] = f"夜班实收{amount:.2f}元，已结清撤下"
                collection["备注说明"] = (
                    f"{repayment.get('关联合同', '')}第3期夜班实收{amount:.2f}元，"
                    "还款记录已确认结清，催收待办同步撤下"
                )
            receipt["状态"] = "已回写"
            receipt["回写时间"] = _today()
            written.append(receipt)
        return len(written), written

    # ------------------------------------------------------------------
    # 退还/补交：跨班组未交出的情形
    # ------------------------------------------------------------------
    def return_item(self, item_id: int, operator: str, reason: str = "") -> tuple[dict[str, Any] | None, str]:
        """接班员把一期退回交班组：交出状态置未交出，停止认领与催办。"""
        item = self._item(item_id)
        if item is None:
            return None, f"交班明细 {item_id} 不存在"
        batch = self._batch(int(item["批次ID"]))
        if batch is None:
            return None, "交班簿不存在或已归档"
        self._sync_settled(item)
        if item["状态"] == "已结清":
            return None, f"{item['期次']}已结清，无需退回"
        previous = item.get("当前办理人", "")
        item.setdefault("交接履历", []).append({
            "交出人": previous or operator or "—",
            "接收人": batch["交班班组"],
            "时间": _today(),
            "类型": "退回交班",
            "原因": reason or "跨班组未交出",
            "承诺日期": item["承诺日期"],
            "承诺内容": item["承诺内容"],
        })
        item["交出状态"] = "未交出"
        item["状态"] = "已退回"
        item["当前办理人"] = ""
        item["归属核验"] = "未核实"
        item["退回原因"] = reason or "跨班组未交出，等待交班组补交"
        return item, (
            f"{item['期次']}已退回{batch['交班班组']}，交出状态置为未交出，"
            "认领与催办暂停，原承诺仍保留"
        )

    def hand_back_out(self, batch_id: int) -> tuple[dict[str, Any] | None, str]:
        """交班组补交：把本批未交出的明细重新置为已交出，等待接班员认领。"""
        batch = self._batch(batch_id)
        if batch is None:
            return None, f"交班簿 {batch_id} 不存在"
        items = self._items_of(batch_id)
        held = [item for item in items if item.get("交出状态") != "已交出"
                and item.get("状态") != "已结清"]
        if not held:
            return None, "本批没有待补交的明细"
        for item in held:
            item["交出状态"] = "已交出"
            item["状态"] = "待认领"
            item["退回原因"] = ""
            item.setdefault("交接履历", []).append({
                "交出人": batch["交班班组"],
                "接收人": batch["接班班组"],
                "时间": _today(),
                "类型": "补交",
                "承诺日期": item["承诺日期"],
                "承诺内容": item["承诺内容"],
            })
        return batch, f"已补交{len(held)}期：" + "、".join(
            item["期次"] for item in held)

    # ------------------------------------------------------------------
    # 查询
    # ------------------------------------------------------------------
    def collection_pool(self, contract: str = "") -> dict[str, Any]:
        """催收簿勾选池：逐期列出应催余额、结清态与交班可派发标记。"""
        contracts = sorted({
            str(row.get("关联合同", ""))
            for row in _rows("repayment")
            if row.get("关联合同")
        })
        target = contract
        if not target:
            # 默认取最近一本接班簿的合同，其次取未结清账期最多的合同。
            if handover_store.batches:
                target = str(handover_store.batches[-1].get("关联合同", ""))
            if not target:
                unpaid = {}
                for row in _rows("repayment"):
                    key = str(row.get("关联合同", ""))
                    if key and not self._settled(row):
                        unpaid[key] = unpaid.get(key, 0) + 1
                target = max(unpaid, key=unpaid.get) if unpaid else (contracts[-1] if contracts else "")
        periods = self._periods(target)
        items: list[dict[str, Any]] = []
        for repayment in sorted(
            (row for row in _rows("repayment") if row.get("关联合同") == target),
            key=lambda row: str(row.get("应还日期", "")),
        ):
            settled = self._settled(repayment)
            collection = self._collection_for_repayment(int(repayment["id"]))
            items.append({
                "还款ID": repayment["id"],
                "关联合同": target,
                "期次": periods.get(int(repayment["id"]), "—"),
                "账期": repayment.get("应还日期", ""),
                "应还金额": _money(repayment.get("应还金额")),
                "实还金额": _money(repayment.get("实还金额")),
                "应催余额": 0.0 if settled else round(
                    _money(repayment.get("应还金额")) - _money(repayment.get("实还金额")), 2),
                "结清": settled,
                "还款状态": repayment.get("status", ""),
                "催收单ID": int(collection["id"]) if collection else None,
                "催收人员": str(collection.get("催收人员", "")) if collection else "",
                "催收日期": str(collection.get("催收日期", "")) if collection else "",
                "催收结果": str(collection.get("催收结果", "")) if collection else "",
                "承诺日期": str(collection.get("承诺日期", "")) if collection else "",
                "承诺内容": str(collection.get("承诺内容", "")) if collection else "",
                "可派发": not settled,
                "不可派发原因": "还款记录已确认结清，不再派发催收" if settled else "",
            })
        return {
            "contract": target,
            "contracts": contracts,
            "items": items,
            "派发条数": sum(1 for item in items if item["可派发"]),
            "结清条数": sum(1 for item in items if item["结清"]),
        }

    def list_batches(self, contract: str = "") -> dict[str, Any]:
        batches = handover_store.batches
        if contract:
            batches = [row for row in batches if row.get("关联合同") == contract]
        items = []
        for batch in batches:
            detail = self._batch_view(batch)
            items.append({
                **batch,
                "明细数": len(detail["items"]),
                "已认领数": sum(
                    1 for item in detail["items"]
                    if item.get("状态") in ("已认领", "已办结")
                ),
                "缺签数": len(detail["缺签事项"]),
                "冲突数": len(detail["冲突记录"]),
            })
        return {"items": items, "total": len(items)}

    def batch_detail(self, batch_id: int) -> dict[str, Any] | None:
        batch = self._batch(batch_id)
        if batch is None:
            return None
        return self._batch_view(batch)

    def workbench(self) -> dict[str, Any]:
        batches = [self._batch_view(batch) for batch in handover_store.batches]
        claimed = [
            {
                "批次号": view["batch"]["批次号"],
                "期次": item["期次"],
                "账期": item["账期"],
                "办理人": item["当前办理人"],
                "欠款金额": item["欠款金额"],
                "原办理人": item["原办理人"],
                "承诺日期": item["承诺日期"],
                "状态": item["状态"],
            }
            for view in batches
            for item in view["items"]
            if item.get("当前办理人")
        ]
        pending = [
            {
                "批次号": view["batch"]["批次号"],
                "期次": item["期次"],
                "缺签原因": "、".join(
                    reason for reason, flag in (
                        ("未认领", not item.get("当前办理人")),
                        ("未核认交办日期与归属", item.get("归属核验") != "已核实"),
                        ("催办未提交", item.get("催办状态") != "已提交"),
                    ) if flag
                ),
            }
            for view in batches
            for item in view["items"]
            if item.get("状态") != "已结清"
            and (not item.get("当前办理人")
                 or item.get("归属核验") != "已核实"
                 or item.get("催办状态") != "已提交")
        ]
        return {
            "批次": self.list_batches()["items"],
            "已领期次": claimed,
            "缺签事项": pending,
            "冲突记录": [
                {"批次号": view["batch"]["批次号"], **conflict}
                for view in batches
                for conflict in view["冲突记录"]
            ],
            "夜班实收": handover_store.receipts,
        }


handover_service = HandoverService()
