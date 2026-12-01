"""负重准用回执业务测试：审批核验、同名身份、改配接续、唯一交接、复核收回。

注意：本文件共享内存仓库，测试按定义顺序执行。
前面的用例只读或只动自建数据；种子回执 RCPT-2026-0002 的改配消耗
集中放在最后的 TestCounterScenario 场景里。
"""
from __future__ import annotations

from fastapi.testclient import TestClient


def _create_equipment(client: TestClient, **overrides) -> dict:
    values = {
        "装备名称": "测试巡护包",
        "库存编号": "UNIT-TEST-01",
        "领用人编号": "MBR-031",
        "型号规格": "测试型",
        "单套重量公斤": 12,
        "配备人员": "巡护员李建军",
        "接续回执编号": "—",
        "领用日期": "—",
        "装备状态": "新申请",
        "备注说明": "",
    }
    values.update(overrides)
    resp = client.post("/api/equipment", json={"values": values})
    assert resp.status_code == 200
    body = resp.json()
    assert body["ok"], body["message"]
    return body["entry"]


def _action(client: TestClient, module: str, entry_id: int, action: str) -> dict:
    resp = client.post(f"/api/{module}/{entry_id}/actions", json={"action": action})
    assert resp.status_code == 200
    return resp.json()


def _approve(client: TestClient, entry_id: int) -> dict:
    accepted = _action(client, "equipment", entry_id, "受理申请")
    assert accepted["ok"], accepted["message"]
    return _action(client, "equipment", entry_id, "审批配备")


def _receipts_for_unit(client: TestClient, unit_no: str) -> list[dict]:
    resp = client.get("/api/load_receipt", params={"库存编号": unit_no})
    assert resp.status_code == 200
    return resp.json()["items"]


class TestApprovalLoadCheck:
    """审批配备必须核对领用人本人有效考核的负重级别。"""

    def test_approve_without_valid_assessment_rejected(self, client: TestClient):
        entry = _create_equipment(client, 库存编号="UNIT-NOQ-01", 领用人编号="MBR-999")
        result = _approve(client, entry["id"])
        assert result["ok"] is False
        assert "无有效培训考核" in result["message"]

    def test_approve_over_limit_rejected(self, client: TestClient):
        # MBR-018 复核后上限 12 公斤，13 公斤超限
        entry = _create_equipment(
            client, 库存编号="UNIT-OVER-01", 领用人编号="MBR-018", 单套重量公斤=13
        )
        result = _approve(client, entry["id"])
        assert result["ok"] is False
        assert "超过" in result["message"]
        assert "不能交付" in result["message"]

    def test_approve_within_limit_issues_receipt(self, client: TestClient):
        entry = _create_equipment(
            client, 库存编号="UNIT-OK-01", 领用人编号="MBR-031", 单套重量公斤=15
        )
        result = _approve(client, entry["id"])
        assert result["ok"] is True
        assert result["entry"]["status"] == "已批准待领"
        assert "负重准用回执" in result["message"]
        receipts = _receipts_for_unit(client, "UNIT-OK-01")
        assert len(receipts) == 1
        receipt = receipts[0]
        assert receipt["status"] == "待核销"
        assert receipt["核定结果"] == "准用"
        assert float(receipt["审批时负重上限公斤"]) == 15
        assert receipt["领用人编号"] == "MBR-031"
        assert receipt["领用人姓名"] == "李建军"

    def test_same_name_members_checked_by_identity(self, client: TestClient):
        # 两名同名「李建军」：MBR-018 上限 12、MBR-031 上限 15，
        # 同一套 13 公斤装备只准 MBR-031，资格按本人编号分别核验
        heavy = _create_equipment(
            client, 库存编号="UNIT-SAME-01", 领用人编号="MBR-018", 单套重量公斤=13
        )
        assert _approve(client, heavy["id"])["ok"] is False
        allowed = _create_equipment(
            client, 库存编号="UNIT-SAME-02", 领用人编号="MBR-031", 单套重量公斤=13
        )
        assert _approve(client, allowed["id"])["ok"] is True

    def test_approve_requires_accepted_application(self, client: TestClient):
        entry = _create_equipment(client, 库存编号="UNIT-DRAFT-01")
        skipped = _action(client, "equipment", entry["id"], "审批配备")
        assert skipped["ok"] is False
        assert "待审批" in skipped["message"]


class TestReviewLoadLimit:
    """培训复核修改级别后，原审批使用的级别仍可查。"""

    def _register_assessment(self, client: TestClient, member_id: str, limit: int) -> int:
        resp = client.post("/api/training", json={"values": {
            "培训主题": "负重等级考核",
            "队员编号": member_id,
            "队员姓名": "测试队员",
            "负重上限公斤": limit,
            "培训对象": f"测试队员（{member_id}）",
            "培训日期": "2026-11-01",
            "培训内容": "负重考核",
            "考核结果": "待考核",
            "讲师姓名": "教官组",
            "培训状态": "培训中",
            "备注说明": "",
        }})
        entry = resp.json()["entry"]
        assert _action(client, "training", entry["id"], "确认考核")["ok"]
        return entry["id"]

    def test_review_creates_superseding_record(self, client: TestClient):
        record_id = self._register_assessment(client, "MBR-777", 20)
        resp = client.post(
            f"/api/cross/training/{record_id}/review-load",
            json={"new_limit": 9, "note": "冬训复核"},
        )
        assert resp.status_code == 200
        body = resp.json()
        assert body["ok"] is True
        new_record = body["entry"]
        assert new_record["status"] == "已通过"
        assert float(new_record["负重上限公斤"]) == 9
        # 原记录保留原级别，复核前审批使用的级别仍可查
        original = client.get(f"/api/training/{record_id}").json()
        assert float(original["负重上限公斤"]) == 20
        assert "复核替代" in original["备注说明"]
        # 资格核对以复核后的新上限为准
        check = client.get("/api/cross/training/member/MBR-777/load-check").json()
        assert check["qualification"]["当前负重上限公斤"] == 9
        assert len(check["qualification"]["考核历史"]) == 2

    def test_review_rejects_non_personal_record(self, client: TestClient):
        resp = client.post("/api/cross/training/1/review-load", json={"new_limit": 10})
        assert resp.status_code == 400

    def test_original_approval_level_kept_on_receipt(self, client: TestClient):
        # 种子回执 RCPT-2026-0002：审批时上限 18 公斤，复核到 12 公斤后快照不变
        receipt = client.get("/api/load_receipt/2").json()
        assert float(receipt["审批时负重上限公斤"]) == 18
        assert receipt["关联考核ID"] == 4


class TestDeliveryWriteOff:
    """核销交付：按当前有效考核复核负重，同一装备只有一次有效交接。"""

    def test_stale_receipt_over_limit_cannot_deliver(self, client: TestClient):
        # 18 公斤巡护包已获批未交付，复核后上限 12 公斤，原回执不能直接核销
        receipt = client.get("/api/load_receipt/2").json()
        assert receipt["status"] == "待核销"
        result = _action(client, "load_receipt", 2, "核销交付")
        assert result["ok"] is False
        assert "超限" in result["message"]
        assert client.get("/api/load_receipt/2").json()["status"] == "待核销"

    def test_write_off_delivers_once(self, client: TestClient):
        entry = _create_equipment(
            client, 库存编号="UNIT-DLV-01", 领用人编号="MBR-031", 单套重量公斤=12
        )
        assert _approve(client, entry["id"])["ok"] is True
        receipt = _receipts_for_unit(client, "UNIT-DLV-01")[0]
        first = _action(client, "load_receipt", receipt["id"], "核销交付")
        assert first["ok"] is True
        assert first["entry"]["status"] == "已核销"
        delivered = client.get(f"/api/equipment/{entry['id']}").json()
        assert delivered["status"] == "已交付"
        assert delivered["领用日期"] != "—"
        # 同一回执不能再次核销
        second = _action(client, "load_receipt", receipt["id"], "核销交付")
        assert second["ok"] is False
        assert "不能再次核销" in second["message"]

    def test_same_unit_allows_single_handover(self, client: TestClient):
        # 同一库存单元两张领单同时核销：先成交一次，另一份保留待配货
        first_app = _create_equipment(
            client, 库存编号="UNIT-RACE-01", 领用人编号="MBR-031", 单套重量公斤=12
        )
        second_app = _create_equipment(
            client, 库存编号="UNIT-RACE-01", 领用人编号="MBR-018", 单套重量公斤=12
        )
        assert _approve(client, first_app["id"])["ok"] is True
        assert _approve(client, second_app["id"])["ok"] is True
        receipts = _receipts_for_unit(client, "UNIT-RACE-01")
        assert len(receipts) == 2
        by_app = {row["关联申请ID"]: row for row in receipts}
        winner = _action(client, "load_receipt", by_app[first_app["id"]]["id"], "核销交付")
        assert winner["ok"] is True
        loser = _action(client, "load_receipt", by_app[second_app["id"]]["id"], "核销交付")
        assert loser["ok"] is False
        assert "只能有一次有效交接" in loser["message"]
        # 未成交申请保持已批准待领（还要配货），回执保持待核销
        loser_app = client.get(f"/api/equipment/{second_app['id']}").json()
        assert loser_app["status"] == "已批准待领"
        assert client.get(f"/api/load_receipt/{by_app[second_app['id']]['id']}").json()["status"] == "待核销"
        # 接班人凭库存编号查清实物去向与待配货申请
        handover = client.get("/api/cross/equipment/unit/UNIT-RACE-01/handover").json()["handover"]
        assert handover["实物交给了谁"]["领用人编号"] == "MBR-031"
        assert [row["id"] for row in handover["还要配货的申请"]] == [second_app["id"]]

    def test_voided_receipt_cannot_write_off(self, client: TestClient):
        entry = _create_equipment(
            client, 库存编号="UNIT-VOID-01", 领用人编号="MBR-031", 单套重量公斤=10
        )
        assert _approve(client, entry["id"])["ok"] is True
        receipt = _receipts_for_unit(client, "UNIT-VOID-01")[0]
        assert _action(client, "load_receipt", receipt["id"], "作废回执")["ok"] is True
        result = _action(client, "load_receipt", receipt["id"], "核销交付")
        assert result["ok"] is False
        assert "不能再次核销" in result["message"]
        assert client.get(f"/api/equipment/{entry['id']}").json()["status"] == "已作废"

    def test_receipt_cannot_be_created_manually(self, client: TestClient):
        resp = client.post("/api/load_receipt", json={"values": {"回执编号": "RCPT-2026-9999"}})
        assert resp.json()["ok"] is False


class TestReallocationRules:
    """改配接续：必须原领用人本人、原回执须真实且待核销。"""

    def test_reallocation_requires_same_member(self, client: TestClient):
        # MBR-031 不能冒用 MBR-018 的原回执接续改配
        entry = _create_equipment(
            client,
            库存编号="UNIT-HIJACK-01",
            领用人编号="MBR-031",
            单套重量公斤=12,
            接续回执编号="RCPT-2026-0002",
        )
        result = _approve(client, entry["id"])
        assert result["ok"] is False
        assert "本人" in result["message"]

    def test_continuing_missing_receipt_rejected(self, client: TestClient):
        entry = _create_equipment(
            client,
            库存编号="UNIT-NOPREV-01",
            领用人编号="MBR-031",
            单套重量公斤=10,
            接续回执编号="RCPT-2026-9999",
        )
        result = _approve(client, entry["id"])
        assert result["ok"] is False
        assert "不存在" in result["message"]


class TestCounterScenario:
    """柜台现场：18公斤巡护包复核超限，改配申请与早班领取同时核销。"""

    def test_full_counter_flow(self, client: TestClient):
        # 前置：两份同名队员资格互不串扰；复核后需收回的装备已列出
        check_18 = client.get("/api/cross/training/member/MBR-018/load-check").json()
        assert check_18["qualification"]["当前负重上限公斤"] == 12
        assert any(
            row["装备名称"] == "背负式通讯中继"
            for row in check_18["qualification"]["复核后需收回"]
        )
        check_31 = client.get("/api/cross/training/member/MBR-031/load-check").json()
        assert check_31["qualification"]["当前负重上限公斤"] == 15

        # 1) 原队改配申请：接续原审批回执 RCPT-2026-0002 改领 12 公斤轻装
        realloc = _create_equipment(
            client,
            装备名称="轻装巡护包",
            型号规格="12公斤轻装",
            库存编号="UNIT-PACK-12-01",
            领用人编号="MBR-018",
            单套重量公斤=12,
            接续回执编号="RCPT-2026-0002",
        )
        approved = _approve(client, realloc["id"])
        assert approved["ok"] is True
        # 换成轻装后原批准回执作废、原 18 公斤申请作废，不能再核销
        assert client.get("/api/load_receipt/2").json()["status"] == "已作废"
        assert client.get("/api/equipment/5").json()["status"] == "已作废"
        stale = _action(client, "load_receipt", 2, "核销交付")
        assert stale["ok"] is False
        assert "不能再次核销" in stale["message"]

        # 2) 较早出发队的轻装领取（种子领单 id=6，MBR-031 本人合格考核）
        early = _action(client, "equipment", 6, "审批配备")
        assert early["ok"] is True

        # 3) 同一套 12 公斤轻装两张核销申请同时提交：只能有一次有效交接
        receipts = _receipts_for_unit(client, "UNIT-PACK-12-01")
        assert len(receipts) == 2
        by_app = {row["关联申请ID"]: row for row in receipts}
        first = _action(client, "load_receipt", by_app[realloc["id"]]["id"], "核销交付")
        assert first["ok"] is True
        second = _action(client, "load_receipt", by_app[6]["id"], "核销交付")
        assert second["ok"] is False
        assert "只能有一次有效交接" in second["message"]

        # 4) 接班人凭原领单查清：实物交给了谁、哪份申请还要配货
        handover = client.get("/api/cross/equipment/unit/UNIT-PACK-12-01/handover").json()["handover"]
        assert handover["实物交给了谁"]["领用人编号"] == "MBR-018"
        assert [row["id"] for row in handover["还要配货的申请"]] == [6]
        # 另一队申请仍可续办
        assert client.get("/api/equipment/6").json()["status"] == "已批准待领"
        assert client.get(f"/api/load_receipt/{by_app[6]['id']}").json()["status"] == "待核销"

        # 5) 培训考核列表：两份资格按本人身份分列，实际交付不串同名人
        list_18 = client.get("/api/training", params={"队员编号": "MBR-018"}).json()["items"]
        assert {float(row["负重上限公斤"]) for row in list_18} == {18.0, 12.0}
        tags_18 = {row["负重上限公斤"]: row["负重资格"] for row in list_18}
        assert tags_18[18] == "已被复核替代"
        assert tags_18[12] == "当前有效"
        list_31 = client.get("/api/training", params={"队员编号": "MBR-031"}).json()["items"]
        assert len(list_31) == 1
        assert float(list_31[0]["负重上限公斤"]) == 15
        assert list_31[0]["负重资格"] == "当前有效"
        final_18 = client.get("/api/cross/training/member/MBR-018/load-check").json()["qualification"]
        assert any(row["库存编号"] == "UNIT-PACK-12-01" for row in final_18["交付记录"])
        final_31 = client.get("/api/cross/training/member/MBR-031/load-check").json()["qualification"]
        assert all(row["库存编号"] != "UNIT-PACK-12-01" for row in final_31["交付记录"])
        assert any(row["id"] == 6 for row in final_31["待交付申请"])

        # 6) 已作废的原回执不能再被接续
        late = _create_equipment(
            client,
            库存编号="UNIT-LATE-01",
            领用人编号="MBR-018",
            单套重量公斤=12,
            接续回执编号="RCPT-2026-0002",
        )
        result = _approve(client, late["id"])
        assert result["ok"] is False
        assert "不能接续" in result["message"]
