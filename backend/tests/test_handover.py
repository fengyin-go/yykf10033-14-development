"""催收批量交班领域测试。

覆盖：成批下发、结清期次不派发、核认交办日期与归属、双人认领/交接冲突、
承诺保留、重开去重、跨班组未交出拒绝催办、夜班实收回写与待办撤下。
直接调用服务层，配合重新加载的种子数据，测试快速可重复。
"""
from __future__ import annotations

import importlib
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import seed as seed_mod
from app import store as store_mod
from app.services import handover as handover_mod
from app.services.handover import HandoverService


def _fresh() -> HandoverService:
    importlib.reload(seed_mod)
    importlib.reload(store_mod)
    # 服务模块持有 handover_store 实例，重置同一实例才能让改动对服务可见。
    handover_mod.handover_store.reset()
    return HandoverService()


def _hs():
    return handover_mod.handover_store


def _run_tests() -> dict:
    results = {"pass": 0, "fail": 0, "errors": []}

    def check(condition: bool, message: str) -> None:
        if condition:
            results["pass"] += 1
        else:
            results["fail"] += 1
            results["errors"].append(message)
            print(f"  FAIL: {message}")

    # ---------- 勾选池：结清一期不可派发 ----------
    print("\n=== 勾选池：同合同三期，190 元已结清 ===")
    service = _fresh()
    pool = service.collection_pool("CONT-0009")
    check(pool["contract"] == "CONT-0009", f"默认合同应取 CONT-0009（got {pool['contract']}）")
    check(len(pool["items"]) == 3, f"应列出三期（got {len(pool['items'])}）")
    check(pool["派发条数"] == 2, f"可派发应为 2 期（got {pool['派发条数']}）")
    third = next(item for item in pool["items"] if item["期次"] == "第3期")
    check(third["结清"] is True and third["可派发"] is False, "第3期应标记已结清且不可派发")
    first = next(item for item in pool["items"] if item["期次"] == "第1期")
    second = next(item for item in pool["items"] if item["期次"] == "第2期")
    check(first["应催余额"] == 320.0, f"第1期应催余额应为320（got {first['应催余额']}）")
    check(second["应催余额"] == 510.0, f"第2期应催余额应为510（got {second['应催余额']}）")
    check(second["承诺日期"] == "2026-12-02", f"第2期承诺日期应为周三（got {second['承诺日期']}）")

    # ---------- 成批交班：三期一起勾，结清一期被剔除 ----------
    print("\n=== 成批交班：从催收簿勾入 320/510/190 ===")
    service = _fresh()
    batch, message, view = service.create_batch({"collection_ids": [7, 8, 9]})
    check(batch is not None, f"应生成接班簿（msg={message}）")
    check(len(view["items"]) == 2, f"接班簿应只有2期有效欠款（got {len(view['items'])}）")
    check(len(view["skipped"]) == 1 and view["skipped"][0]["还款ID"] == 11,
          "已结清的190元应被跳过")
    check(all(item["欠款金额"] in (320.0, 510.0) for item in view["items"]),
          "保留的应催余额应为320与510")
    check(len(view["首次分派"]) == 2, "首次分派应为2条")
    check(view["首次分派"][0]["承诺内容"], "首次分派应带原承诺")
    check(batch["关联合同"] == "CONT-0009", "接班簿应绑定同一合同")

    # ---------- 跨合同拒绝成批 ----------
    cross, cross_msg, _ = service.create_batch({"repayment_ids": [9, 3]})
    check(cross is None and "同一合同" in cross_msg, f"跨合同应拒绝（msg={cross_msg}）")

    # ---------- 核认交办日期与归属 ----------
    print("\n=== 核认：日期/归属错配要拦下 ===")
    bad_date, date_msg = service.claim(1, "接班员甲", "2026-11-27", "夜班甲")
    check(bad_date is None and "交办日期" in date_msg, f"交办日期不符应拒绝（msg={date_msg}）")
    bad_owner, owner_msg = service.claim(1, "接班员甲", "2026-11-28", "夜班乙")
    check(bad_owner is None and "原办理人" in owner_msg, f"归属不符应拒绝（msg={owner_msg}）")
    ok_item, ok_msg = service.claim(1, "接班员甲", "2026-11-28", "夜班甲")
    check(ok_item is not None, f"日期归属一致应认领成功（msg={ok_msg}）")
    check(ok_item["当前办理人"] == "接班员甲", "第1期当前办理人应为接班员甲")
    check(ok_item["归属核验"] == "已核实", "认领后归属应已核实")
    check(ok_item["承诺日期"] == "2026-11-30", "认领不得丢失原承诺日期")
    check(ok_item["承诺履历"], "认领不得丢失承诺履历")

    # ---------- 甲乙各自认领，互不串期 ----------
    print("\n=== 甲乙认领与交接冲突 ===")
    second_batch, second_msg, second_view = service.batch_detail(batch["id"]), "", None
    second_item = next(item for item in second_batch["items"] if item["期次"] == "第2期")
    claimed, claim_msg = service.claim(second_item["id"], "接班员乙", "2026-11-28", "夜班乙")
    check(claimed is not None and claimed["当前办理人"] == "接班员乙",
          f"第2期应由接班员乙认领（msg={claim_msg}）")
    conflict, conflict_msg = service.claim(second_item["id"], "接班员甲", "2026-11-28", "夜班乙")
    check(conflict is None and "认领冲突" in conflict_msg,
          f"同一笔不能有第二个当前办理人（msg={conflict_msg}）")
    bad_transfer, bad_transfer_msg = service.transfer(1, "接班员乙", "接班员甲")
    check(bad_transfer is None and "交接冲突" in bad_transfer_msg,
          f"交出人不符应拒绝交接（msg={bad_transfer_msg}）")
    moved, moved_msg = service.transfer(1, "接班员甲", "接班员丙")
    check(moved is not None and moved["当前办理人"] == "接班员丙",
          f"交接后办理人应变更（msg={moved_msg}）")
    check(moved["承诺日期"] == "2026-11-30" and moved["交接履历"],
          "交接后原承诺与履历仍保留")

    # ---------- 跨批次重复认领 ----------
    print("\n=== 跨批次：同一账期只能有一位办理人 ===")
    hs = _hs()
    hs.batches.append({"id": 90, "批次号": "T-90", "关联合同": "CONT-0009",
                       "交班班组": "夜班", "接班班组": "白班",
                       "首次分派": [], "冲突记录": [], "重开次数": 0})
    hs.items.append({"id": 900, "批次ID": 90, "还款ID": 10, "期次": "第2期",
                     "账期": "2026-11-15", "欠款金额": 510.0, "交办日期": "2026-11-28",
                     "原办理人": "夜班乙", "承诺日期": "", "承诺内容": "", "状态": "待认领",
                     "当前办理人": "", "交出状态": "已交出", "归属核验": "未核实",
                     "催办状态": "未提交"})
    dup, dup_msg = service.claim(900, "接班员丁", "2026-11-28", "夜班乙")
    check(dup is None and "认领冲突" in dup_msg,
          f"其他批次已认领的账期应拒绝（msg={dup_msg}）")

    # ---------- 跨班组未交出：拒绝认领与催办 ----------
    print("\n=== 跨班组未交出的一期 ===")
    service.claim(2, "接班员乙", "2026-11-28", "夜班乙")
    hs.items[0]["交出状态"] = "未交出"
    held_claim, held_claim_msg = service.claim(1, "接班员丙", "2026-11-28", "夜班甲")
    check(held_claim is None and "未交出" in held_claim_msg,
          f"未交出的账期不得认领（msg={held_claim_msg}）")
    held, held_msg = service.submit_followup(batch["id"], "接班员丙", item_id=1)
    check(held is None and "未交出" in held_msg,
          f"跨班组未交出应拒绝催办（msg={held_msg}）")
    hs.items[0]["交出状态"] = "已交出"

    # ---------- 提交催办 ----------
    print("\n=== 提交催办 ===")
    not_owner, not_owner_msg = service.submit_followup(batch["id"], "接班员甲", item_id=2)
    check(not_owner is None and "无权" in not_owner_msg,
          f"非当前办理人不得提交催办（msg={not_owner_msg}）")
    submitted, submitted_msg = service.submit_followup(batch["id"], "接班员丙", item_id=1)
    check(submitted is not None, f"认领人应能提交催办（msg={submitted_msg}）")
    check(submitted["催办状态"] == "已提交" and submitted["状态"] == "已办结",
          "提交催办后明细应为已办结")
    repeat, repeat_msg = service.submit_followup(batch["id"], "接班员丙", item_id=1)
    check(repeat is None and "重复" in repeat_msg,
          f"同一期不得重复生成催办待办（msg={repeat_msg}）")
    todos = store_mod.store.rows("collection")
    todo = next((row for row in todos if row.get("关联还款") == "9"), None)
    check(todo is not None, "应交出可续办的催收待办")
    check(todo is not None and todo["逾期金额"] == 320.0, "催办待答应保留320欠款")

    # ---------- 退回交班组：跨班组未交出 ----------
    print("\n=== 退回与补交 ===")
    returned, returned_msg = service.return_item(2, "接班员乙", "该期原属班组未交班")
    check(returned is not None and returned["交出状态"] == "未交出",
          f"退回后应交出状态应为未交出（msg={returned_msg}）")
    check(returned["当前办理人"] == "" and returned["承诺日期"] == "2026-12-02",
          "退回后应卸下办理人，但保留原承诺")
    held_after, held_after_msg = service.claim(2, "接班员乙", "2026-11-28", "夜班乙")
    check(held_after is None and "未交出" in held_after_msg,
          f"退回后不得再认领（msg={held_after_msg}）")
    blocked_follow, blocked_follow_msg = service.submit_followup(
        batch["id"], "接班员乙", item_id=2)
    check(blocked_follow is None and "未交出" in blocked_follow_msg,
          f"退回后应拒绝提交催办（msg={blocked_follow_msg}）")
    missing = service.batch_detail(batch["id"])["缺签事项"]
    check(any(row["明细ID"] == 2 and "未交出" in row["缺签原因"] for row in missing),
          "缺签事项应列出未交出的一期")
    _, hand_back_msg = service.hand_back_out(batch["id"])
    re_item = service._item(2)
    check(re_item["交出状态"] == "已交出" and re_item["状态"] == "待认领",
          f"补交后应回到待认领（msg={hand_back_msg}）")
    reclaimed, reclaimed_msg = service.claim(2, "接班员乙", "2026-11-28", "夜班乙")
    check(reclaimed is not None, f"补交后应可重新认领（msg={reclaimed_msg}）")

    # ---------- 重开原交班簿：去重 ----------
    print("\n=== 重开交班簿：重复提交只带回首次结果 ===")
    again, again_msg, again_view = service.create_batch({"collection_ids": [7, 8, 9]})
    check(again is not None and again_view["reopened"] is True,
          f"重复提交应重开原簿（msg={again_msg}）")
    check(len(again_view["items"]) == 2, "重开不应新增明细")
    check(len(again_view["首次分派"]) == 2, "重开应带回首次确认的分派单")
    check(all("缺签原因" in row for row in again_view["缺签事项"]), "重开应带回缺签事项")
    check(len(_hs().batches) == 2, "重复提交不应新建批次")
    reopened, reopen_msg = service.reopen_batch(batch["id"])
    check(reopened is not None and "首次确认" in reopen_msg, f"重开动作应回执（msg={reopen_msg}）")

    # ---------- 夜班实收回写 ----------
    print("\n=== 夜班实收回写，结清待办撤下 ===")
    service = _fresh()
    count, written = service.writeback_receipts()
    check(count == 1 and written[0]["实收金额"] == 190.0, "应回写1笔190元实收")
    repayment = store_mod.store.find("repayment", 11)
    check(repayment["status"] == "已结清", "回写后还款记录应确认结清")
    check(repayment["实还金额"] == 190.0, "实还金额应为190")
    collection = store_mod.store.find("collection", 9)
    check(collection["status"] == "已回收" and collection["待办状态"] == "已撤下",
          "催收待办应同步撤下")
    second_count, _ = service.writeback_receipts()
    check(second_count == 0, "同一夜班实收不得重复回写")

    # ---------- 结清期次不得再派发/催办 ----------
    print("\n=== 结清账期封口 ===")
    service = _fresh()
    service.writeback_receipts()
    _, closed_msg, closed_view = service.create_batch({"collection_ids": [7, 8, 9]})
    check(len(closed_view["items"]) == 2, "结清后仍只派发两期")
    blocked, blocked_msg = service.submit_followup(
        closed_view["items"][0]["批次ID"], "接班员甲", repayment_id=11)
    check(blocked is None and "结清" in blocked_msg,
          f"结清账期应拒绝提交催办（msg={blocked_msg}）")

    # ---------- 汇总 ----------
    print(f"\n{'=' * 50}")
    print(f"催收交班测试结果: {results['pass']} 通过, {results['fail']} 失败")
    return results


if __name__ == "__main__":
    outcome = _run_tests()
    if outcome["fail"]:
        sys.exit(1)
    print("所有催收交班测试通过！")
