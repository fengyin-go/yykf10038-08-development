"""培训管理领域服务：个人负重考核、复核与有效资格判定。

通用查询/登记骨架由基类复用；负重相关领域规则：
- 队员以「队员编号」为本人身份，同名队员各自独立核验；
- 有效考核 = 该队员最新一条「已通过」且带负重上限的个人考核；
- 复核 = 生成一条接续的已通过记录，原记录保留原级别，供原审批回执追溯。
"""
from __future__ import annotations

import re
from datetime import date
from typing import Any

from app.services.base import BaseModuleService
from app.store import store


def parse_weight(value: Any) -> float | None:
    """从「18」「18公斤」「18.5」等写法里解析公斤数，解析不了返回 None。"""
    match = re.search(r"\d+(?:\.\d+)?", str(value or ""))
    return float(match.group()) if match else None


def normalize_weight(value: Any) -> float | int | None:
    """把重量规整成 int/float，便于回执与考核记录直接比较、展示。"""
    parsed = parse_weight(value)
    if parsed is None:
        return None
    return int(parsed) if float(parsed).is_integer() else parsed


class TrainingService(BaseModuleService):
    MODULE = "training"
    ENTITY = "培训记录"
    OPERATION_TERM = "确认考核"
    LIST_FIELDS = ["培训主题", "队员编号", "队员姓名", "负重上限公斤", "培训对象", "培训日期", "培训内容", "考核结果", "讲师姓名", "培训状态", "备注说明"]
    REQUIRED_FIELDS = ["培训主题", "培训对象", "培训日期"]
    STATUS_ORDER = ["草稿", "待考核", "已通过", "需重修", "已完成"]
    ACTION_RULES = {"确认考核": "已通过", "安排重修": "草稿", "关闭记录": "已完成"}
    NEGATIVE_ACTIONS = []

    def valid_assessment(self, member_id: str) -> dict[str, Any] | None:
        """队员本人当前有效的负重考核：最新一条「已通过」的个人负重考核记录。"""
        member_id = str(member_id or "").strip()
        if not member_id or member_id == "—":
            return None
        candidates = [
            row for row in store.rows(self.MODULE)
            if str(row.get("队员编号") or "").strip() == member_id
            and row.get("status") == "已通过"
            and parse_weight(row.get("负重上限公斤")) is not None
        ]
        if not candidates:
            return None
        return max(candidates, key=lambda row: int(row.get("id", 0)))

    def assessment_history(self, member_id: str) -> list[dict[str, Any]]:
        """队员本人全部考核/复核记录，按登记顺序返回。"""
        member_id = str(member_id or "").strip()
        return [
            row for row in store.rows(self.MODULE)
            if str(row.get("队员编号") or "").strip() == member_id
        ]

    def review_load_limit(
        self, record_id: int, new_limit: Any, note: str = ""
    ) -> tuple[dict[str, Any] | None, str]:
        """负重复核：以原记录为基础生成接续的已通过记录，原记录保留原级别可查。"""
        record = store.find(self.MODULE, record_id)
        if record is None:
            return None, f"{self.ENTITY} {record_id} 不存在或已归档"
        member_id = str(record.get("队员编号") or "").strip()
        if not member_id or member_id == "—":
            return None, "该记录不是个人负重考核，不能复核负重级别"
        limit = normalize_weight(new_limit)
        if limit is None:
            return None, "复核后的负重上限必须是数值（公斤）"
        rows = store.rows(self.MODULE)
        entry: dict[str, Any] = {"id": max((int(row.get("id", 0)) for row in rows), default=0) + 1}
        entry.update({field: record.get(field) for field in self.LIST_FIELDS})
        entry["培训主题"] = "负重等级复核"
        entry["培训日期"] = date.today().isoformat()
        entry["负重上限公斤"] = limit
        entry["考核结果"] = f"复核合格：负重上限{limit}公斤"
        entry["培训状态"] = "已完成"
        entry["备注说明"] = (
            f"复核自记录#{record_id}：{record.get('负重上限公斤')}→{limit}公斤。{note}"
        ).strip()
        entry["status"] = "已通过"
        entry["pending"] = False
        entry["abnormal"] = False
        rows.append(entry)
        # 原记录不改动级别，只标注被替代，原审批使用的级别仍可查
        old_note = str(record.get("备注说明") or "")
        mark = f"已被记录#{entry['id']}复核替代"
        if mark not in old_note:
            record["备注说明"] = f"{old_note}｜{mark}".strip("｜")
        return entry, f"记录#{record_id}复核完成，{member_id}负重上限调整为{limit}公斤"

    def list_entries(self, **kwargs: Any) -> tuple[list[dict[str, Any]], int]:
        """列表附加「负重资格」标注：当前有效 / 已被复核替代 / 未生效。"""
        items, total = super().list_entries(**kwargs)
        annotated = []
        for row in items:
            annotated.append({**row, "负重资格": self._qualification_tag(row)})
        return annotated, total

    def _qualification_tag(self, row: dict[str, Any]) -> str:
        member_id = str(row.get("队员编号") or "").strip()
        if not member_id or member_id == "—":
            return "—"
        if row.get("status") != "已通过":
            return "未生效"
        valid = self.valid_assessment(member_id)
        if valid is not None and int(valid.get("id", 0)) == int(row.get("id", 0)):
            return "当前有效"
        return "已被复核替代"
