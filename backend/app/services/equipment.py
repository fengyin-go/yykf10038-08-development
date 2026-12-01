"""装备管理领域服务：配备申请流转与审批配备负重核验。

审批配备规则：
- 仅已受理（待审批）的申请可审批；
- 必须核对领用人本人（按队员编号）当前有效培训考核的负重级别，
  单套重量不超过本人上限才签发负重准用回执，超出上限不能交付；
- 申请可填写「接续回执编号」办理改配：新申请审批通过后，
  原批准回执与原申请一并作废，原回执不能再次核销。
"""
from __future__ import annotations

from typing import Any

from app.services.base import BaseModuleService
from app.services.load_receipt import (
    find_receipt_by_no,
    issue_receipt,
    pending_receipt_for,
)
from app.services.training import TrainingService, normalize_weight, parse_weight
from app.store import store


class EquipmentService(BaseModuleService):
    MODULE = "equipment"
    ENTITY = "装备"
    OPERATION_TERM = "审批配备"
    LIST_FIELDS = ["装备名称", "库存编号", "领用人编号", "型号规格", "单套重量公斤", "配备人员", "接续回执编号", "领用日期", "装备状态", "备注说明"]
    REQUIRED_FIELDS = ["装备名称", "型号规格", "配备人员", "单套重量公斤", "库存编号", "领用人编号"]
    STATUS_ORDER = ["草稿", "待审批", "已批准待领", "已交付", "已作废", "已报废"]
    ACTION_RULES = {"受理申请": "待审批", "审批配备": "已批准待领", "维修送检": "草稿", "报废处理": "已报废"}
    NEGATIVE_ACTIONS = ["报废处理"]

    def run_action(self, entry_id: int, action: str) -> tuple[dict[str, Any] | None, str]:
        entry = store.find(self.MODULE, entry_id)
        if entry is None:
            return None, f"{self.ENTITY} {entry_id} 不存在或已归档"
        if action == "受理申请":
            return self._accept(entry)
        if action == "审批配备":
            return self._approve(entry)
        if action in ("维修送检", "报废处理"):
            return self._transition(entry, action)
        return None, f"动作「{action}」不属于{self.MODULE}可执行范围"

    def _accept(self, entry: dict[str, Any]) -> tuple[dict[str, Any] | None, str]:
        if entry.get("status") != "草稿":
            return None, f"仅草稿状态的申请可受理，当前状态：{entry.get('status')}"
        entry["status"] = "待审批"
        entry["pending"] = True
        entry["abnormal"] = False
        return entry, f"{self.ENTITY}已受理申请"

    def _transition(self, entry: dict[str, Any], action: str) -> tuple[dict[str, Any] | None, str]:
        if entry.get("status") in ("已作废", "已报废"):
            return None, f"{self.ENTITY}已{entry.get('status')}，不能再{action}"
        receipt = pending_receipt_for(int(entry.get("id", 0)))
        if receipt is not None:
            return None, f"存在待核销回执{receipt.get('回执编号')}，请先核销或作废回执"
        entry["status"] = self.ACTION_RULES[action]
        entry["pending"] = action != "报废处理"
        entry["abnormal"] = action in self.NEGATIVE_ACTIONS
        return entry, f"{self.ENTITY}已{action}"

    def _approve(self, entry: dict[str, Any]) -> tuple[dict[str, Any] | None, str]:
        if entry.get("status") != "待审批":
            return None, f"仅已受理（待审批）的申请可审批配备，当前状态：{entry.get('status')}"
        member_id = str(entry.get("领用人编号") or "").strip()
        if not member_id or member_id == "—":
            return None, "申请缺少领用人编号，无法核验本人考核"
        weight = parse_weight(entry.get("单套重量公斤"))
        if weight is None:
            return None, "申请缺少单套重量，无法核验负重等级"
        # 按领用人本人（队员编号）核验当前有效考核的负重级别
        assessment = TrainingService().valid_assessment(member_id)
        if assessment is None:
            return None, f"领用人{member_id}无有效培训考核，不能审批配备"
        limit = parse_weight(assessment.get("负重上限公斤"))
        if limit is None:
            return None, f"领用人{member_id}的有效考核缺少负重上限，不能审批配备"
        if weight > limit:
            return None, (
                f"单套重量{normalize_weight(weight)}公斤超过领用人{member_id}"
                f"考核上限{normalize_weight(limit)}公斤，不能交付"
            )
        # 改配接续：新申请审批通过后才作废原回执与原申请
        previous = None
        previous_no = str(entry.get("接续回执编号") or "").strip()
        if previous_no and previous_no != "—":
            previous = find_receipt_by_no(previous_no)
            if previous is None:
                return None, f"接续的原回执{previous_no}不存在"
            if previous.get("status") != "待核销":
                return None, f"原批准回执{previous_no}当前状态为{previous.get('status')}，不能接续"
            if str(previous.get("领用人编号") or "").strip() != member_id:
                return None, "接续改配须由原领用人本人发起，领用人编号不一致"
        entry["status"] = "已批准待领"
        entry["pending"] = True
        entry["abnormal"] = False
        receipt = issue_receipt(
            application=entry,
            assessment=assessment,
            limit=normalize_weight(limit),
            note=(
                f"按考核记录#{assessment.get('id')}的{normalize_weight(limit)}公斤上限核准"
                + (f"；接续原回执{previous_no}改配" if previous is not None else "")
            ),
        )
        if previous is not None:
            previous["status"] = "已作废"
            previous["pending"] = False
            previous["备注说明"] = (
                f"{previous.get('备注说明') or ''}｜已由{receipt['回执编号']}接续改配，原回执作废"
            ).strip("｜")
            previous_app = store.find(self.MODULE, int(previous.get("关联申请ID") or 0))
            if previous_app is not None and previous_app.get("status") == "已批准待领":
                previous_app["status"] = "已作废"
                previous_app["pending"] = False
                previous_app["装备状态"] = "已改配作废"
        return entry, (
            f"{self.ENTITY}已审批配备，生成负重准用回执{receipt['回执编号']}"
            f"（考核上限{normalize_weight(limit)}公斤）"
        )
