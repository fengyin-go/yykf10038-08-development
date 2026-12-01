"""跨模块业务联动 API 路由。

提供模块间数据流查询与聚合端点，暴露真实业务联动数据给前端。
前缀：/api/cross
"""
from __future__ import annotations

from fastapi import APIRouter, HTTPException

from app.schemas import ReviewLoadPayload
from app.services.cross_service import (
    camera_yielded_observations,
    cross_dashboard,
    disease_triggered_incidents,
    fire_prevention_routes,
    member_load_qualification,
    observation_driven_habitats,
    observation_linked_samples,
    report_cross_summary,
    review_member_load_limit,
    route_illegal_clues,
    route_observations,
    unit_handover,
)

router = APIRouter(prefix="/api/cross", tags=["跨模块联动"])


@router.get("/route/{route_id}/observations")
def get_route_observations(route_id: int) -> dict:
    """查询指定巡护路线上报的物种观测记录。"""
    records, message = route_observations(route_id)
    return {"ok": True, "message": message, "route_id": route_id, "observations": records}


@router.get("/route/{route_id}/illegal-clues")
def get_route_illegal_clues(route_id: int) -> dict:
    """查询指定巡护路线上报的违法线索。"""
    records, message = route_illegal_clues(route_id)
    return {"ok": True, "message": message, "route_id": route_id, "illegal_clues": records}


@router.get("/observation/{observation_id}/habitats")
def get_observation_habitats(observation_id: int) -> dict:
    """查询由物种观测驱动的栖息地评估。"""
    records, message = observation_driven_habitats(observation_id)
    return {
        "ok": True,
        "message": message,
        "observation_id": observation_id,
        "habitat_records": records,
    }


@router.get("/observation/{observation_id}/samples")
def get_observation_samples(observation_id: int) -> dict:
    """查询物种观测关联的样本采集记录。"""
    records, message = observation_linked_samples(observation_id)
    return {
        "ok": True,
        "message": message,
        "observation_id": observation_id,
        "samples": records,
    }


@router.get("/camera/{camera_id}/observations")
def get_camera_observations(camera_id: int) -> dict:
    """查询红外相机数据回收产生的物种观测记录。"""
    records, message = camera_yielded_observations(camera_id)
    return {
        "ok": True,
        "message": message,
        "camera_id": camera_id,
        "observations": records,
    }


@router.get("/fire-prevention/{fire_id}/route")
def get_fire_prevention_route(fire_id: int) -> dict:
    """查询防火监测记录关联的巡护路线。"""
    route, message = fire_prevention_routes(fire_id)
    if route is None:
        raise HTTPException(status_code=404, detail=message)
    return {"ok": True, "message": message, "fire_id": fire_id, "route": route}


@router.get("/disease/{disease_id}/incidents")
def get_disease_incidents(disease_id: int) -> dict:
    """查询疫病监测触发的突发事件。"""
    records, message = disease_triggered_incidents(disease_id)
    return {
        "ok": True,
        "message": message,
        "disease_id": disease_id,
        "incidents": records,
    }


@router.get("/report/{report_id}/summary")
def get_report_summary(report_id: int) -> dict:
    """获取年度报告跨模块汇总数据。"""
    summary, message = report_cross_summary(report_id)
    if not summary:
        raise HTTPException(status_code=404, detail=message)
    return {"ok": True, "message": message, "report_id": report_id, "summary": summary}


@router.get("/training/member/{member_id}/load-check")
def get_member_load_check(member_id: str) -> dict:
    """培训管理核对：队员本人负重资格、实际交付与复核后需收回的装备。"""
    result, message = member_load_qualification(member_id)
    if result is None:
        raise HTTPException(status_code=404, detail=message)
    return {"ok": True, "message": message, "member_id": member_id, "qualification": result}


@router.post("/training/{record_id}/review-load")
def post_review_load(record_id: int, payload: ReviewLoadPayload) -> dict:
    """培训班复核队员负重级别：生成接续考核记录，原记录保留原级别。"""
    entry, message = review_member_load_limit(
        record_id, payload.new_limit, payload.note or ""
    )
    if entry is None:
        raise HTTPException(status_code=400, detail=message)
    return {"ok": True, "message": message, "entry": entry}


@router.get("/equipment/unit/{unit_no}/handover")
def get_unit_handover(unit_no: str) -> dict:
    """接班人核查：凭库存编号查清实物交给了谁、哪份申请还要配货。"""
    result, message = unit_handover(unit_no)
    if result is None:
        raise HTTPException(status_code=404, detail=message)
    return {"ok": True, "message": message, "unit_no": unit_no, "handover": result}


@router.get("/dashboard")
def get_cross_dashboard() -> dict:
    """全局跨模块联动看板。"""
    dashboard = cross_dashboard()
    return {"ok": True, "dashboard": dashboard}