"""跨模块 API 路由集成测试。"""
from __future__ import annotations

from fastapi.testclient import TestClient


class TestCrossDashboardAPI:
    def test_get_dashboard_ok(self, client: TestClient):
        resp = client.get("/api/cross/dashboard")
        assert resp.status_code == 200
        body = resp.json()
        assert body["ok"] is True
        assert "dashboard" in body
        assert body["dashboard"]["cross_module_stats"]["active_cross_flows"] == 8

    def test_dashboard_returns_valid_structure(self, client: TestClient):
        resp = client.get("/api/cross/dashboard")
        body = resp.json()
        dash = body["dashboard"]
        assert isinstance(dash["route_obs_density"], list)
        assert isinstance(dash["habitat_coverage"], dict)
        assert isinstance(dash["disease_incident_triggers"], list)
        assert isinstance(dash["camera_production"], list)


class TestRouteObservationsAPI:
    def test_get_route_1_observations(self, client: TestClient):
        resp = client.get("/api/cross/route/1/observations")
        assert resp.status_code == 200
        body = resp.json()
        assert body["ok"] is True
        assert len(body["observations"]) >= 1

    def test_get_route_2_observations(self, client: TestClient):
        resp = client.get("/api/cross/route/2/observations")
        assert resp.status_code == 200
        body = resp.json()
        assert len(body["observations"]) >= 1


class TestRouteIllegalCluesAPI:
    def test_get_route_2_clues(self, client: TestClient):
        resp = client.get("/api/cross/route/2/illegal-clues")
        assert resp.status_code == 200
        body = resp.json()
        assert body["ok"] is True
        clues = body["illegal_clues"]
        assert any(c["线索编号"] == "ILLE-2026-001" for c in clues)

    def test_empty_route_clues(self, client: TestClient):
        resp = client.get("/api/cross/route/999/illegal-clues")
        assert resp.status_code == 200
        body = resp.json()
        assert body["illegal_clues"] == []


class TestObservationHabitatsAPI:
    def test_get_observation_1_habitats(self, client: TestClient):
        resp = client.get("/api/cross/observation/1/habitats")
        assert resp.status_code == 200
        body = resp.json()
        assert body["ok"] is True
        assert len(body["habitat_records"]) >= 1


class TestObservationSamplesAPI:
    def test_get_observation_1_samples(self, client: TestClient):
        resp = client.get("/api/cross/observation/1/samples")
        assert resp.status_code == 200
        body = resp.json()
        assert body["ok"] is True
        assert len(body["samples"]) >= 1
        assert body["samples"][0]["样本编号"] == "SAMP-2026-001"


class TestCameraObservationsAPI:
    def test_get_camera_4_observations(self, client: TestClient):
        resp = client.get("/api/cross/camera/4/observations")
        assert resp.status_code == 200
        body = resp.json()
        assert body["ok"] is True
        assert len(body["observations"]) >= 1


class TestFirePreventionRouteAPI:
    def test_get_fire_1_route(self, client: TestClient):
        resp = client.get("/api/cross/fire-prevention/1/route")
        assert resp.status_code == 200
        body = resp.json()
        assert body["ok"] is True
        assert "云顶山" in str(body["route"].get("路线名称", ""))

    def test_nonexistent_fire_route(self, client: TestClient):
        resp = client.get("/api/cross/fire-prevention/999/route")
        assert resp.status_code == 404


class TestDiseaseIncidentsAPI:
    def test_get_disease_2_incidents(self, client: TestClient):
        resp = client.get("/api/cross/disease/2/incidents")
        assert resp.status_code == 200
        body = resp.json()
        assert body["ok"] is True
        assert len(body["incidents"]) == 1
        assert body["incidents"][0]["事件类型"] == "野生动物疫病预警"


class TestReportSummaryAPI:
    def test_get_report_1_summary(self, client: TestClient):
        resp = client.get("/api/cross/report/1/summary")
        assert resp.status_code == 200
        body = resp.json()
        assert body["ok"] is True
        assert "modules_summary" in body["summary"]

    def test_report_summary_has_species_list(self, client: TestClient):
        resp = client.get("/api/cross/report/1/summary")
        body = resp.json()
        species = body["summary"]["modules_summary"]["observation"]["species_list"]
        assert "川金丝猴" in species
        assert "黑颈鹤" in species


class TestHealthAndOverview:
    def test_health(self, client: TestClient):
        resp = client.get("/api/health")
        assert resp.status_code == 200
        body = resp.json()
        assert body["ok"] is True
        assert body["modules"] == 21

    def test_overview(self, client: TestClient):
        resp = client.get("/api/overview")
        assert resp.status_code == 200
        body = resp.json()
        assert len(body["cards"]) == 4
        assert len(body["modules"]) == 21