"""跨模块业务编排器：实现模块间真实数据流与业务联动。

数据流：
1. 巡护路线 → 物种观测/违法线索（路线代码关联上报）
2. 物种观测 → 栖息地评估（观测数据驱动评估决策）
3. 物种观测 → 样本采集（观测到异常后触发采样）
4. 红外相机 → 物种观测（相机影像被观测消费）
5. 防火监测 → 巡护路线（防火区域对应巡护路线）
6. 疫病监测 → 突发事件（疫病预警触发应急响应）
7. 年度报告 → 多模块汇总（报告汇总巡护/观测/疫病/事件/资金数据）
8. 培训管理 → 装备管理（负重考核级别决定装备准用与交付核销）
"""
from __future__ import annotations

from typing import Any

from app.services.training import TrainingService, parse_weight
from app.store import store


def route_observations(route_id: int) -> tuple[list[dict[str, Any]], str]:
    """查询指定巡护路线上报的物种观测记录。"""
    route = store.find("patrol_route", route_id)
    if route is None:
        return [], f"路线 {route_id} 不存在"
    records = store.cross_linked("patrol_route", route_id, "observation", "linked_route_id")
    return records, f"路线「{route.get('路线名称')}」关联 {len(records)} 条观测记录"


def route_illegal_clues(route_id: int) -> tuple[list[dict[str, Any]], str]:
    """查询指定巡护路线上报的违法线索。"""
    route = store.find("patrol_route", route_id)
    if route is None:
        return [], f"路线 {route_id} 不存在"
    records = store.cross_linked("patrol_route", route_id, "illegal_clue", "linked_route_id")
    return records, f"路线「{route.get('路线名称')}」关联 {len(records)} 条违法线索"


def observation_driven_habitats(observation_id: int) -> tuple[list[dict[str, Any]], str]:
    """查询由物种观测数据驱动的栖息地评估记录。"""
    obs = store.find("observation", observation_id)
    if obs is None:
        return [], f"观测记录 {observation_id} 不存在"
    records = store.cross_linked(
        "observation", observation_id, "habitat", "driven_by_observation_id"
    )
    return (
        records,
        f"观测「{obs.get('观测物种')}」（{obs.get('发现位置')}）驱动 {len(records)} 条栖息地评估",
    )


def observation_linked_samples(observation_id: int) -> tuple[list[dict[str, Any]], str]:
    """查询由物种观测关联的样本采集记录。"""
    obs = store.find("observation", observation_id)
    if obs is None:
        return [], f"观测记录 {observation_id} 不存在"
    records = store.cross_linked(
        "observation", observation_id, "sample", "linked_observation_id"
    )
    return (
        records,
        f"观测「{obs.get('观测物种')}」关联 {len(records)} 条样本采集",
    )


def camera_yielded_observations(camera_id: int) -> tuple[list[dict[str, Any]], str]:
    """查询红外相机数据回收后产生的物种观测记录。"""
    camera = store.find("camera_trap", camera_id)
    if camera is None:
        return [], f"红外相机 {camera_id} 不存在"
    records = store.cross_linked(
        "camera_trap", camera_id, "observation", "linked_camera_id"
    )
    # Also check camera-level link
    camera_records = store.cross_linked(
        "camera_trap", camera_id, "observation", "linked_camera_id"
    )
    # Also check if camera yielded observation (from seed data)
    yielded_id = camera.get("yielded_observation_id")
    obs_list: list[dict[str, Any]] = []
    if yielded_id:
        obs = store.find("observation", yielded_id)
        if obs:
            obs_list.append(obs)
    obs_list.extend(camera_records)
    camera_num = camera.get("相机编号", str(camera_id))
    return obs_list, f"红外相机「{camera_num}」产生 {len(obs_list)} 条观测记录"


def fire_prevention_routes(fire_id: int) -> tuple[dict[str, Any] | None, str]:
    """查询防火监测记录关联的巡护路线。"""
    fire_rec = store.find("fire_prevention", fire_id)
    if fire_rec is None:
        return None, f"防火监测记录 {fire_id} 不存在"
    linked_route_id = fire_rec.get("linked_route_id")
    if not linked_route_id:
        return None, f"防火监测记录 {fire_id} 未关联巡护路线"
    route = store.find("patrol_route", linked_route_id)
    if route is None:
        return None, f"关联路线 {linked_route_id} 已失效"
    return route, f"防火监测区域对应路线「{route.get('路线名称')}」"


def disease_triggered_incidents(disease_id: int) -> tuple[list[dict[str, Any]], str]:
    """查询疫病监测记录触发的突发事件。"""
    disease = store.find("disease", disease_id)
    if disease is None:
        return [], f"疫病监测记录 {disease_id} 不存在"
    records = store.cross_linked(
        "disease", disease_id, "incident", "linked_disease_id"
    )
    species = disease.get("监测物种", str(disease_id))
    return records, f"疫病监测「{species}」触发 {len(records)} 起突发事件"


def report_cross_summary(report_id: int) -> tuple[dict[str, Any], str]:
    """获取年度报告所需的跨模块汇总数据。

    汇总巡护路线、物种观测、疫病监测、突发事件、资金使用等模块的统计数据。
    """
    report = store.find("report", report_id)
    if report is None:
        return {}, f"报告 {report_id} 不存在"
    
    # 汇总关键模块数据
    route_rows = store.rows("patrol_route")
    obs_rows = store.rows("observation")
    disease_rows = store.rows("disease")
    incident_rows = store.rows("incident")
    funding_rows = store.rows("funding")
    
    summary = {
        "report": report,
        "modules_summary": {
            "patrol_route": {
                "total": len(route_rows),
                "enabled": sum(1 for r in route_rows if r.get("status") == "已启用"),
                "pending": sum(1 for r in route_rows if r.get("pending")),
            },
            "observation": {
                "total": len(obs_rows),
                "confirmed": sum(1 for r in obs_rows if r.get("status") == "已确认"),
                "pending": sum(1 for r in obs_rows if r.get("pending")),
                "species_list": sorted(set(
                    str(r.get("观测物种")) for r in obs_rows
                    if r.get("观测物种")
                )),
            },
            "disease": {
                "total": len(disease_rows),
                "reported": sum(1 for r in disease_rows if r.get("status") == "已上报"),
                "pending": sum(1 for r in disease_rows if r.get("pending")),
            },
            "incident": {
                "total": len(incident_rows),
                "active": sum(1 for r in incident_rows if r.get("status") == "处置中"),
                "resolved": sum(1 for r in incident_rows if r.get("status") == "已总结"),
            },
            "funding": {
                "total": len(funding_rows),
                "allocated": sum(
                    float(r.get("拨付金额", 0)) for r in funding_rows
                    if r.get("status") == "已拨付"
                ),
                "pending": sum(1 for r in funding_rows if r.get("pending")),
            },
        },
    }
    return summary, f"年度报告「{report.get('报告年份')}」跨模块汇总完成"


def review_member_load_limit(
    record_id: int, new_limit: Any, note: str = ""
) -> tuple[dict[str, Any] | None, str]:
    """培训班复核队员负重级别：生成接续考核记录，原记录保留原级别可查。"""
    return TrainingService().review_load_limit(record_id, new_limit, note)


def member_load_qualification(member_id: str) -> tuple[dict[str, Any] | None, str]:
    """培训管理核对：队员本人负重资格、实际交付结果与复核后需收回的装备。"""
    member_id = str(member_id or "").strip()
    training = TrainingService()
    history = training.assessment_history(member_id)
    if not history:
        return None, f"队员{member_id}没有任何培训考核记录"
    valid = training.valid_assessment(member_id)
    current_limit = parse_weight(valid.get("负重上限公斤")) if valid else None
    applications = [
        row for row in store.rows("equipment")
        if str(row.get("领用人编号") or "").strip() == member_id
    ]
    receipts = [
        row for row in store.rows("load_receipt")
        if str(row.get("领用人编号") or "").strip() == member_id
    ]
    delivered = [row for row in applications if row.get("status") == "已交付"]
    pending = [row for row in applications if row.get("status") == "已批准待领"]
    recall: list[dict[str, Any]] = []
    if current_limit is not None:
        for row in delivered:
            weight = parse_weight(row.get("单套重量公斤"))
            if weight is not None and weight > current_limit:
                recall.append(row)
    name = (valid or history[-1]).get("队员姓名") or member_id
    result = {
        "队员编号": member_id,
        "队员姓名": name,
        "当前负重上限公斤": current_limit,
        "当前有效考核": valid,
        "考核历史": history,
        "交付记录": delivered,
        "待交付申请": pending,
        "回执记录": receipts,
        "复核后需收回": recall,
    }
    return result, (
        f"队员{name}（{member_id}）：当前上限{current_limit}公斤，"
        f"已交付{len(delivered)}件，复核后需收回{len(recall)}件"
    )


def unit_handover(unit_no: str) -> tuple[dict[str, Any] | None, str]:
    """接班人核查：凭库存编号查清实物交给了谁、哪份申请还要配货。"""
    unit_no = str(unit_no or "").strip()
    applications = [
        row for row in store.rows("equipment")
        if str(row.get("库存编号") or "").strip() == unit_no
    ]
    if not applications:
        return None, f"库存单元{unit_no}没有任何领单"
    receipts = [
        row for row in store.rows("load_receipt")
        if str(row.get("库存编号") or "").strip() == unit_no
    ]
    delivered = next((row for row in applications if row.get("status") == "已交付"), None)
    waiting = [row for row in applications if row.get("status") == "已批准待领"]
    receiver = None
    if delivered is not None:
        receiver = {
            "领用人编号": delivered.get("领用人编号"),
            "配备人员": delivered.get("配备人员"),
            "领用日期": delivered.get("领用日期"),
        }
    result = {
        "库存编号": unit_no,
        "领单": applications,
        "回执": receipts,
        "实物交给了谁": receiver,
        "还要配货的申请": waiting,
    }
    if delivered is not None:
        message = (
            f"库存单元{unit_no}已交付{delivered.get('配备人员')}"
            f"（{delivered.get('领用人编号')}），另有{len(waiting)}份申请还要配货"
        )
    else:
        message = f"库存单元{unit_no}尚未交付，{len(waiting)}份申请等待配货"
    return result, message


def load_qualification_watch() -> list[dict[str, Any]]:
    """培训考核 → 装备配备 联动值守：逐队员汇总资格、交付与收回情况。"""
    training = TrainingService()
    member_ids = sorted({
        str(row.get("队员编号") or "").strip()
        for row in store.rows("training")
        if str(row.get("队员编号") or "").strip() not in ("", "—")
    })
    watch: list[dict[str, Any]] = []
    for member_id in member_ids:
        history = training.assessment_history(member_id)
        valid = training.valid_assessment(member_id)
        limit = parse_weight(valid.get("负重上限公斤")) if valid else None
        applications = [
            row for row in store.rows("equipment")
            if str(row.get("领用人编号") or "").strip() == member_id
        ]
        delivered = [row for row in applications if row.get("status") == "已交付"]
        recall = [
            row for row in delivered
            if limit is not None
            and (parse_weight(row.get("单套重量公斤")) or 0) > limit
        ]
        name = (valid or (history[-1] if history else {})).get("队员姓名") or member_id
        watch.append({
            "member_id": member_id,
            "member_name": name,
            "current_limit": limit,
            "delivered": len(delivered),
            "pending_delivery": sum(
                1 for row in applications if row.get("status") == "已批准待领"
            ),
            "recall_needed": len(recall),
        })
    return watch


def cross_dashboard() -> dict[str, Any]:
    """全局跨模块联动看板：展示各模块间的关联健康状况。

    包含：巡护路线覆盖的观测密度、观测驱动的评估比例、
    疫病触发事件率、相机数据产出率等关键联动指标。
    """
    obs_rows = store.rows("observation")
    route_rows = store.rows("patrol_route")
    habitat_rows = store.rows("habitat")
    sample_rows = store.rows("sample")
    disease_rows = store.rows("disease")
    incident_rows = store.rows("incident")
    camera_rows = store.rows("camera_trap")
    
    # 路线-观测联动密度
    route_obs_density: list[dict[str, Any]] = []
    for route in route_rows:
        linked_obs = store.cross_linked(
            "patrol_route", route.get("id"), "observation", "linked_route_id"
        )
        route_obs_density.append({
            "route_name": route.get("路线名称"),
            "route_status": route.get("status"),
            "linked_observations": len(linked_obs),
        })
    
    # 观测驱动的评估覆盖
    obs_driven_habitat = sum(
        1 for h in habitat_rows
        if h.get("driven_by_observation_id")
    )
    
    # 观测-样本关联率
    obs_with_samples = {
        obs.get("id"): store.cross_linked(
            "observation", obs.get("id"), "sample", "linked_observation_id"
        )
        for obs in obs_rows
    }
    obs_with_sample_count = sum(
        1 for v in obs_with_samples.values() if v
    )
    
    # 疫病触发事件率
    disease_incident_links: list[dict[str, Any]] = []
    for d in disease_rows:
        linked_incidents = store.cross_linked(
            "disease", d.get("id"), "incident", "linked_disease_id"
        )
        if linked_incidents:
            disease_incident_links.append({
                "disease_species": d.get("监测物种"),
                "disease_status": d.get("status"),
                "triggered_incidents": len(linked_incidents),
            })
    
    # 相机数据产出
    camera_yield: list[dict[str, Any]] = []
    for cam in camera_rows:
        yielded = cam.get("yielded_observation_id")
        camera_yield.append({
            "camera_code": cam.get("相机编号"),
            "camera_status": cam.get("status"),
            "has_yielded_observation": yielded is not None,
        })
    
    return {
        "route_obs_density": sorted(
            route_obs_density, key=lambda x: x["linked_observations"], reverse=True
        ),
        "habitat_coverage": {
            "total_habitat_records": len(habitat_rows),
            "observation_driven": obs_driven_habitat,
            "driven_ratio": f"{obs_driven_habitat}/{len(habitat_rows)}",
        },
        "observation_sample_linkage": {
            "total_observations": len(obs_rows),
            "observations_with_samples": obs_with_sample_count,
            "linkage_rate": f"{obs_with_sample_count}/{len(obs_rows)}",
        },
        "disease_incident_triggers": disease_incident_links,
        "camera_production": camera_yield,
        "load_qualification_watch": load_qualification_watch(),
        "cross_module_stats": {
            "total_cross_links": (
                sum(r["linked_observations"] for r in route_obs_density)
                + obs_driven_habitat
                + obs_with_sample_count
                + sum(d["triggered_incidents"] for d in disease_incident_links)
            ),
            "modules_with_cross_behavior": 8,
            "active_cross_flows": 8,
        },
    }