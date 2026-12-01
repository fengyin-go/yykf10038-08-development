"""负重准用回执领域服务：审批配备的准用凭证与现场交接核销。

规则要点：
- 回执只能由「审批配备」动作生成，不能手工登记；
- 核销交付前按领用人本人当前有效考核复核负重，复核后超限不能交付；
- 同一库存单元只允许一次有效交接，后到的核销申请保留待配货；
- 作废或被改配接续的回执不能再次核销。
"""
from __future__ import annotations

import re
from datetime import date
from typing import Any

from app.services.base import BaseModuleService
from app.services.training import TrainingService, normalize_weight, parse_weight
from app.store import store

RECEIPT_MODULE = "load_receipt"


def _as_int(value: Any) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return 0


def next_receipt_no() -> str:
    """生成回执编号：RCPT-<年份>-<四位序号>，序号在当年内递增。"""
    year = date.today().year
    seq = 0
    for row in store.rows(RECEIPT_MODULE):
        match = re.fullmatch(rf"RCPT-{year}-(\d+)", str(row.get("回执编号") or ""))
        if match:
            seq = max(seq, int(match.group(1)))
    return f"RCPT-{year}-{seq + 1:04d}"


def find_receipt_by_no(receipt_no: str) -> dict[str, Any] | None:
    for row in store.rows(RECEIPT_MODULE):
        if str(row.get("回执编号") or "") == receipt_no:
            return row
    return None


def pending_receipt_for(application_id: int) -> dict[str, Any] | None:
    """申请当前待核销的回执（一份申请同一时刻至多一张有效回执）。"""
    for row in store.rows(RECEIPT_MODULE):
        if _as_int(row.get("关联申请ID")) == application_id and row.get("status") == "待核销":
            return row
    return None


def issue_receipt(
    *,
    application: dict[str, Any],
    assessment: dict[str, Any],
    limit: float | int,
    note: str = "",
) -> dict[str, Any]:
    """审批配备通过后签发负重准用回执，快照审批时使用的负重级别。"""
    rows = store.rows(RECEIPT_MODULE)
    receipt: dict[str, Any] = {
        "id": max((int(row.get("id", 0)) for row in rows), default=0) + 1,
        "回执编号": next_receipt_no(),
        "库存编号": application.get("库存编号"),
        "领用人编号": application.get("领用人编号"),
        "领用人姓名": assessment.get("队员姓名") or application.get("配备人员"),
        "装备名称": application.get("装备名称"),
        "单套重量公斤": application.get("单套重量公斤"),
        "审批时负重上限公斤": limit,
        "核定结果": "准用",
        "核销日期": "—",
        "关联申请ID": application.get("id"),
        "关联考核ID": assessment.get("id"),
        "status": "待核销",
        "pending": True,
        "abnormal": False,
        "备注说明": note or "审批配备自动生成",
    }
    rows.append(receipt)
    return receipt


class LoadReceiptService(BaseModuleService):
    MODULE = RECEIPT_MODULE
    ENTITY = "回执"
    OPERATION_TERM = "核销交付"
    LIST_FIELDS = ["回执编号", "库存编号", "领用人编号", "领用人姓名", "装备名称", "单套重量公斤", "审批时负重上限公斤", "核定结果", "核销日期", "关联申请ID", "关联考核ID", "备注说明"]
    REQUIRED_FIELDS: list[str] = []
    STATUS_ORDER = ["待核销", "已核销", "已作废"]
    ACTION_RULES = {"核销交付": "已核销", "作废回执": "已作废"}
    NEGATIVE_ACTIONS = ["作废回执"]

    def create_entry(self, values: dict[str, Any]) -> tuple[dict[str, Any] | None, list[str]]:
        # 回执是审批配备的凭证，只能由审批动作签发
        return None, ["回执由审批配备自动生成，不能手工登记"]

    def run_action(self, entry_id: int, action: str) -> tuple[dict[str, Any] | None, str]:
        receipt = store.find(self.MODULE, entry_id)
        if receipt is None:
            return None, f"{self.ENTITY} {entry_id} 不存在或已归档"
        if action == "核销交付":
            return self._write_off(receipt)
        if action == "作废回执":
            return self._void(receipt)
        return None, f"动作「{action}」不属于{self.MODULE}可执行范围"

    def _void(self, receipt: dict[str, Any]) -> tuple[dict[str, Any] | None, str]:
        if receipt.get("status") != "待核销":
            return None, f"回执{receipt.get('回执编号')}当前状态为{receipt.get('status')}，不能作废"
        receipt["status"] = "已作废"
        receipt["pending"] = False
        receipt["abnormal"] = True
        application = store.find("equipment", _as_int(receipt.get("关联申请ID")))
        if application is not None and application.get("status") == "已批准待领":
            application["status"] = "已作废"
            application["pending"] = False
            application["装备状态"] = "申请作废"
        return receipt, f"回执{receipt.get('回执编号')}已作废，不能再次核销"

    def _write_off(self, receipt: dict[str, Any]) -> tuple[dict[str, Any] | None, str]:
        if receipt.get("status") != "待核销":
            return None, f"回执{receipt.get('回执编号')}当前状态为{receipt.get('status')}，不能再次核销"
        application = store.find("equipment", _as_int(receipt.get("关联申请ID")))
        if application is None:
            return None, "回执关联的配备申请不存在"
        if application.get("status") == "已交付":
            return None, "该申请已完成交付，不能重复交接"
        if application.get("status") != "已批准待领":
            return None, f"关联申请当前状态为{application.get('status')}，不能交付"
        # 同一库存单元只能有一次有效交接
        unit_no = str(receipt.get("库存编号") or "").strip()
        for row in store.rows("equipment"):
            if (
                int(row.get("id", 0)) != int(application.get("id", 0))
                and str(row.get("库存编号") or "").strip() == unit_no
                and row.get("status") == "已交付"
            ):
                return None, (
                    f"库存单元{unit_no}已交付{row.get('配备人员')}（{row.get('领用人编号')}），"
                    "同一装备只能有一次有效交接"
                )
        # 交付时按领用人本人当前有效考核复核负重，复核后超限不能交付
        member_id = str(receipt.get("领用人编号") or "").strip()
        assessment = TrainingService().valid_assessment(member_id)
        if assessment is None:
            return None, f"领用人{member_id}无有效培训考核，不能交付"
        limit = parse_weight(assessment.get("负重上限公斤"))
        weight = parse_weight(receipt.get("单套重量公斤"))
        if limit is None or weight is None:
            return None, "负重数据缺失，不能交付"
        if weight > limit:
            return None, (
                f"复核后考核上限{normalize_weight(limit)}公斤，"
                f"单套{normalize_weight(weight)}公斤超限，不能交付，请办理改配轻装"
            )
        today = date.today().isoformat()
        receipt["status"] = "已核销"
        receipt["pending"] = False
        receipt["核销日期"] = today
        application["status"] = "已交付"
        application["pending"] = False
        application["领用日期"] = today
        application["装备状态"] = "已交付"
        return receipt, (
            f"回执核销完成，装备已交付{receipt.get('领用人姓名')}（{member_id}）"
        )
