"""运输改派筛选与改派闭环接口。

- GET  /api/transport-reassign/filter                 按车次分组的剩余路段改派筛选
- GET  /api/transport_record/reassign-filter           运输记录模块下的同能力别名
- GET  /api/transport-reassign/routes[...]             凭选择路线回查到达时段与藏品
- POST /api/transport-reassign/cases/{id}/<动作>       改派状态流转
- POST /api/transport-reassign/cases/{id}/actions       中文动作名统一分派（兼容通用动作契约）
- GET/POST /api/exhibit-plan/{id}/entry-schedule...  展览筹划单件进场时间
"""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Body, Query
from pydantic import BaseModel, ConfigDict, Field

from app.services.transport_reassign import REASSIGN_ACTION_ALIASES, reassign_service

router = APIRouter(tags=["运输改派筛选"])


class ReassignActionBody(BaseModel):
    model_config = ConfigDict(extra="allow")

    action: str
    payload: dict[str, Any] = Field(default_factory=dict)


def _merged_payload(body: ReassignActionBody) -> dict[str, Any]:
    data = body.model_dump()
    payload = dict(data.get("payload") or {})
    for key, value in data.items():
        if key in {"action", "payload"}:
            continue
        payload.setdefault(key, value)
    return payload


def _ok(result: dict[str, Any]) -> dict[str, Any]:
    """统一成功回执信封：与既有 ActionResult 的 {ok, message} 契约一致。"""
    return {"ok": True, **result}


# ─────────────────────────── 改派筛选（优化现有筛选） ───────────────────────────


@router.get("/api/transport-reassign/filter")
@router.get("/api/transport_reassign/filter")
@router.get("/api/transport-reassign")
def reassign_filter(
    trip_no: str | None = Query(default=None, description="车次号，如 CC-20260916-01"),
    artifact: str | None = Query(default=None, description="藏品编号或名称"),
    keyword: str | None = Query(default=None),
    need_reschedule: str | None = Query(default=None, description="仅看需要另约到展时间的结果"),
    affected_only: bool = Query(default=False, description="仅看受改道影响的展品"),
) -> dict[str, Any]:
    return reassign_service.filter_results(
        trip_no=trip_no,
        artifact=artifact,
        keyword=keyword,
        need_reschedule=need_reschedule,
        affected_only=affected_only,
    )


# 运输记录模块路径别名：注册在通用 /api/{module}/{entry_id} 动态路由之前（main.py 先包含本路由）。
@router.get("/api/transport_record/reassign-filter")
@router.get("/api/transport-record/reassign-filter")
@router.get("/api/transport_record/filter/reassign")
def transport_record_reassign_filter(
    trip_no: str | None = Query(default=None),
    artifact: str | None = Query(default=None),
    keyword: str | None = Query(default=None),
    need_reschedule: str | None = Query(default=None),
    affected_only: bool = Query(default=False),
) -> dict[str, Any]:
    return reassign_service.filter_results(
        trip_no=trip_no,
        artifact=artifact,
        keyword=keyword,
        need_reschedule=need_reschedule,
        affected_only=affected_only,
    )


# ─────────────────────────── 路线到达时段回查 ───────────────────────────


@router.get("/api/transport-reassign/routes")
def list_routes() -> dict[str, Any]:
    return reassign_service.list_routes()


@router.get("/api/transport-reassign/routes/{route_id}/arrival-slots")
def route_arrival_slots(route_id: str) -> dict[str, Any]:
    return reassign_service.route_arrival(route_id)


# ─────────────────────────── 案件读取与溯源 ───────────────────────────


@router.get("/api/transport-reassign/cases")
def list_cases() -> dict[str, Any]:
    cases = reassign_service.list_cases()
    return {"ok": True, "total": len(cases), "items": cases}


@router.get("/api/transport-reassign/cases/{case_id}")
def get_case(case_id: int) -> dict[str, Any]:
    return {"ok": True, "item": reassign_service.require_case(case_id)}


@router.get("/api/transport-reassign/cases/{case_id}/trace")
def case_trace(case_id: int, artifact_id: str | None = Query(default=None)) -> dict[str, Any]:
    return reassign_service.trace(case_id, artifact_id)


@router.get("/api/transport-reassign/cases/{case_id}/receipts")
def case_receipts(case_id: int) -> dict[str, Any]:
    return reassign_service.get_receipts(case_id)


# ─────────────────────────── 改派流程动作 ───────────────────────────


@router.post("/api/transport-reassign/cases/{case_id}/actions")
def case_action(case_id: int, body: ReassignActionBody) -> dict[str, Any]:
    payload = _merged_payload(body)
    action = body.action.strip()
    method_name = REASSIGN_ACTION_ALIASES.get(action)
    if method_name is None:
        return {"ok": False, "message": f"动作「{action}」不属于运输改派可执行范围"}
    # 业务规则错误（领取冲突、中断、回执缺失等）由全局异常处理器返回
    # {ok:false, message, conflict/interrupted...} 的 200 业务回执。
    result = getattr(reassign_service, method_name)(case_id, payload)
    return {"ok": True, "message": result.get("message", "操作完成"), **result}


@router.post("/api/transport-reassign/cases/{case_id}/issue-new-appointment")
def issue_new_appointment(case_id: int, body: dict[str, Any] = Body(default_factory=dict)) -> dict[str, Any]:
    return _ok(reassign_service.issue_new_appointment(case_id, body))


@router.post("/api/transport-reassign/cases/{case_id}/backfill-receipt")
def backfill_receipt(case_id: int, body: dict[str, Any] = Body(default_factory=dict)) -> dict[str, Any]:
    return _ok(reassign_service.backfill_receipt(case_id, body))


@router.post("/api/transport-reassign/cases/{case_id}/warehouse-confirm")
def warehouse_confirm(case_id: int, body: dict[str, Any] = Body(default_factory=dict)) -> dict[str, Any]:
    return _ok(reassign_service.warehouse_confirm(case_id, body))


@router.post("/api/transport-reassign/cases/{case_id}/retry-dispatch")
def retry_dispatch(case_id: int, body: dict[str, Any] = Body(default_factory=dict)) -> dict[str, Any]:
    return _ok(reassign_service.retry_dispatch(case_id, body))


@router.post("/api/transport-reassign/cases/{case_id}/claim")
def claim_order(case_id: int, body: dict[str, Any] = Body(default_factory=dict)) -> dict[str, Any]:
    return _ok(reassign_service.claim(case_id, body))


@router.post("/api/transport-reassign/cases/{case_id}/adjust-entry-time")
def adjust_entry_time(case_id: int, body: dict[str, Any] = Body(default_factory=dict)) -> dict[str, Any]:
    return _ok(reassign_service.adjust_entry_time(case_id, body))


# ─────────────────────────── 展览筹划：单件进场时间 ───────────────────────────


@router.get("/api/exhibit-plan/{plan_id}/entry-schedule")
def exhibit_entry_schedule(plan_id: int) -> dict[str, Any]:
    return reassign_service.exhibit_entry_schedule(plan_id)


@router.post("/api/exhibit-plan/{plan_id}/adjust-item-entry")
def exhibit_adjust_item_entry(plan_id: int, body: dict[str, Any] = Body(default_factory=dict)) -> dict[str, Any]:
    # 展览筹划入口默认作用于本案例的改派案件（RA-20260916-001 / id=1）。
    case_id = int(body.pop("case_id", 1) or 1)
    body.setdefault("actor", "高教授")
    body.setdefault("reason", "展览筹划用改派筛选结果调整单件进场时间")
    return _ok(reassign_service.adjust_entry_time(case_id, body))
