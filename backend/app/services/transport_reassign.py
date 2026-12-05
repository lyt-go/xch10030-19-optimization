"""运输改派领域服务：同车次改线后的「按剩余路段筛选」与改派闭环。

核心业务不变量：
1. 已经签收结束的路段（closed / 已签收）只进 ``closed_segments``，绝不进
   ``remaining_segments`` / 待改派路段；
2. 同一车次的两件展品分组核对一次：受影响的青铜鼎走改派闭环，同车未到达的
   甲骨文残片只作为继续待办，不被卷入改派；
3. 改派案件中的展品在任何阶段都必须有后续去处（有效路线 / 订单 / 实际到展预约）；
4. 旧站迟到回执可补录、可核对；库房确认实际签收与接续责任后，真正收下文物的
   旧站才能凭签收续派；
5. 领取采用订单级 CAS + 全案件文物级占用检查，两辆车不能领取同一件文物；
6. 新路线预约发出即中断司机端旧单领取；之后补录回执、库房确认、重试续派；
7. 展览筹划依据筛选结果按「选择的路线 + 到达时段」调整单件进场时间，
   原邀约 / 当前请求 / 实际到展预约三层来源可查。
"""
from __future__ import annotations

from datetime import datetime
from typing import Any

from app.store import store

MODULE = "transport_reassign"
AFFECTED_ARTIFACT_ID = "ARTI-0001"
SIBLING_ARTIFACT_ID = "ARTI-0006"
HALL_STATION_ID = "HALL-A"

ARTIFACT_FALLBACK_NAMES = {
    "ARTI-0001": "青铜鼎",
    "ARTI-0006": "甲骨文残片",
}

# 通用动作入口接受的中文动作别名（运输记录页动作按钮 / 改派动作接口共用）。
REASSIGN_ACTION_ALIASES: dict[str, str] = {
    "发出新路线预约": "issue_new_appointment",
    "发布新路线预约": "issue_new_appointment",
    "新路线预约": "issue_new_appointment",
    "补录旧站回执": "backfill_receipt",
    "补录签收回执": "backfill_receipt",
    "补录回执": "backfill_receipt",
    "回执补录": "backfill_receipt",
    "库房确认": "warehouse_confirm",
    "库房确认签收": "warehouse_confirm",
    "库房确认实际签收": "warehouse_confirm",
    "库房确认签收与接续责任": "warehouse_confirm",
    "重试续派": "retry_dispatch",
    "重新续派": "retry_dispatch",
    "续派重试": "retry_dispatch",
    "重试": "retry_dispatch",
    "司机领单": "claim",
    "司机领取": "claim",
    "领取订单": "claim",
    "领单": "claim",
    "领取": "claim",
    "调整单件进场时间": "adjust_entry_time",
    "调整单件进场": "adjust_entry_time",
    "调整进场时间": "adjust_entry_time",
    "单件进场调整": "adjust_entry_time",
    "调整展位进场时间": "adjust_entry_time",
}

# 英文动作名 / 端点方法名同样可用于统一动作分派。
REASSIGN_ACTION_ALIASES.update({
    "issue_new_appointment": "issue_new_appointment",
    "issue-new-appointment": "issue_new_appointment",
    "backfill_receipt": "backfill_receipt",
    "backfill-receipt": "backfill_receipt",
    "warehouse_confirm": "warehouse_confirm",
    "warehouse-confirm": "warehouse_confirm",
    "retry_dispatch": "retry_dispatch",
    "retry-dispatch": "retry_dispatch",
    "claim": "claim",
    "driver_claim": "claim",
    "adjust_entry_time": "adjust_entry_time",
    "adjust-entry-time": "adjust_entry_time",
})


class CaseNotFound(LookupError):
    """改派案件不存在（路由层映射为 404）。"""


class ReassignRuleError(ValueError):
    """业务规则不满足（路由层返回 ok=False 的 200 业务回执）。"""

    def __init__(self, message: str, **extra: Any):
        super().__init__(message)
        self.message = message
        self.extra = extra


def now_str() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M")


class TransportReassignService:
    # ────────────────────────────── 读取 ──────────────────────────────

    def list_cases(self) -> list[dict[str, Any]]:
        return list(store.rows(MODULE))

    def get_case(self, case_id: int) -> dict[str, Any] | None:
        return store.find(MODULE, case_id)

    def require_case(self, case_id: int) -> dict[str, Any]:
        case = self.get_case(case_id)
        if case is None:
            raise CaseNotFound(f"改派案件 {case_id} 不存在或已归档")
        return case

    def artifact_name_map(self) -> dict[str, str]:
        names = dict(ARTIFACT_FALLBACK_NAMES)
        for row in store.rows("artifact_register"):
            code = str(row.get("藏品编号") or "")
            name = str(row.get("藏品名称") or "")
            if code and name:
                names[code] = name
        return names

    @staticmethod
    def _station(case: dict[str, Any], station_id: str | None) -> dict[str, Any] | None:
        if not station_id:
            return None
        return next((s for s in case.get("stations", []) if s.get("id") == station_id), None)

    @staticmethod
    def _route(case: dict[str, Any], route_id: str | None) -> dict[str, Any] | None:
        if not route_id:
            return None
        return next((r for r in case.get("routes", []) if r.get("id") == route_id), None)

    @staticmethod
    def _segment(case: dict[str, Any], segment_id: str | None) -> dict[str, Any] | None:
        if not segment_id:
            return None
        return next((s for s in case.get("segments", []) if s.get("id") == segment_id), None)

    @staticmethod
    def _order_by_id(case: dict[str, Any], order_id: str | None) -> dict[str, Any] | None:
        """订单以 case['orders'] 列表为唯一权威来源，避免嵌套副本与列表脱节。"""
        if not order_id:
            return None
        return next((o for o in case.get("orders", []) if o.get("id") == order_id), None)

    @staticmethod
    def _is_closed(segment: dict[str, Any]) -> bool:
        if segment.get("closed") is True:
            return True
        return str(segment.get("status", "")) in {"已签收", "已到达", "已结束", "已验收", "已完成"}

    def _event(self, case: dict[str, Any], actor: str, action: str, detail: str) -> None:
        case.setdefault("events", []).append(
            {"at": now_str(), "actor": actor or "系统", "action": action, "detail": detail}
        )

    # ─────────────────────────── 筛选投影 ───────────────────────────

    def _station_brief(self, case: dict[str, Any], station_id: str | None) -> dict[str, Any]:
        station = self._station(case, station_id) if station_id else None
        return {"station_id": station_id, "station_name": station.get("name") if station else station_id}

    def _segment_brief(self, case: dict[str, Any], seg: dict[str, Any]) -> dict[str, Any]:
        return {
            "segment_id": seg.get("id"),
            "seq": seg.get("seq"),
            "name": seg.get("name"),
            "artifact_id": seg.get("artifact_id"),
            "trip_no": seg.get("trip_no"),
            "from_station": self._station_brief(case, seg.get("from_station_id")),
            "to_station": self._station_brief(case, seg.get("to_station_id")),
            "mode": seg.get("mode"),
            "planned_depart": seg.get("planned_depart"),
            "planned_arrive": seg.get("planned_arrive"),
            "status": seg.get("status"),
            "closed": self._is_closed(seg),
            "signed_at": seg.get("signed_at"),
            "signer": seg.get("signer"),
            "receipt_id": seg.get("receipt_id"),
            "receipt_recorded": bool(seg.get("receipt_recorded")),
            "affected_by_route_change": bool(seg.get("affected_by_route_change")),
            "hall_slot_id": seg.get("hall_slot_id"),
            "route_id": seg.get("route_id"),
            "note": seg.get("note"),
        }

    def _slot_brief(self, case: dict[str, Any], slot: dict[str, Any]) -> dict[str, Any]:
        """路线到达时段 + 对应藏品，并合并站点配送能力占用状态。"""
        capacity = None
        # 优先按时段 id 直接匹配站点配送槽；路线时段 id 与站点槽 id 不同名时，
        # 经该时段对应分段的 hall_slot_id 回查站点配送能力。
        candidate_slot_ids = {slot.get("slot_id")}
        seg = self._segment(case, slot.get("segment_id")) if slot.get("segment_id") else None
        if seg and seg.get("hall_slot_id"):
            candidate_slot_ids.add(seg.get("hall_slot_id"))
        for station in case.get("stations", []):
            for hall_slot in station.get("hall_slots", []):
                if hall_slot.get("slot_id") in candidate_slot_ids:
                    capacity = {
                        "station_id": station.get("id"),
                        "station_name": station.get("name"),
                        "capacity_total": int(station.get("hall_delivery_capacity", 0) or 0),
                        "slot_id": hall_slot.get("slot_id"),
                        "used": bool(hall_slot.get("used")),
                        "reserved_by": hall_slot.get("reserved_by"),
                        "slot_window": hall_slot.get("window"),
                    }
        names = self.artifact_name_map()
        artifact_ids = list(slot.get("artifact_ids", []) or [])
        return {
            "slot_id": slot.get("slot_id"),
            "segment_id": slot.get("segment_id"),
            "arrive_at": slot.get("arrive_at"),
            "window": slot.get("window"),
            "entry_window": slot.get("entry_window"),
            "station_id": slot.get("station_id", HALL_STATION_ID),
            "artifact_ids": artifact_ids,
            "artifact_names": [names.get(aid, aid) for aid in artifact_ids],
            "capacity": capacity,
        }

    def _route_brief(self, case: dict[str, Any], route: dict[str, Any]) -> dict[str, Any]:
        seg_ids = list(route.get("segment_ids", []))
        closed_ids: list[str] = []
        remaining_ids: list[str] = []
        for sid in seg_ids:
            seg = self._segment(case, sid)
            if seg is None:
                continue
            (closed_ids if self._is_closed(seg) else remaining_ids).append(sid)
        return {
            "route_id": route.get("id"),
            "route_name": route.get("name"),
            "kind": route.get("kind"),
            "artifact_id": route.get("artifact_id"),
            "selectable": bool(route.get("selectable", True)),
            "segment_ids": seg_ids,
            "closed_segment_ids": closed_ids,
            "remaining_segment_ids": remaining_ids,
            "arrival_slots": [self._slot_brief(case, s) for s in route.get("arrival_slots", [])],
        }

    def _reschedule_resolved(self, case: dict[str, Any], aid: str) -> bool:
        actual_id = case.get("actual_appointment_id")
        if not actual_id:
            return False
        actual = next((a for a in case.get("appointments", []) if a.get("id") == actual_id), None)
        return bool(actual and actual.get("artifact_id") == aid)

    def _artifact_view(self, case: dict[str, Any], aid: str, names: dict[str, str]) -> dict[str, Any]:
        segments = sorted(
            (s for s in case.get("segments", []) if s.get("artifact_id") == aid),
            key=lambda s: (int(s.get("seq", 0) or 0), str(s.get("id", ""))),
        )
        closed_segments = [self._segment_brief(case, s) for s in segments if self._is_closed(s)]
        open_segments = [s for s in segments if not self._is_closed(s)]

        change = case.get("route_change", {}) or {}
        affected_ids = set(change.get("affected_segment_ids", []) or [])
        affected_open = [
            s for s in open_segments
            if s.get("id") in affected_ids or s.get("affected_by_route_change")
        ]
        affected = aid in (change.get("affected_artifact_ids", []) or [])

        effective = self._route(case, case.get("effective_route_id"))
        if effective is None or effective.get("artifact_id") != aid:
            effective = next(
                (r for r in case.get("routes", []) if r.get("artifact_id") == aid and r.get("kind") == "original"),
                None,
            )
        eff_segments = [self._segment(case, sid) for sid in (effective.get("segment_ids", []) if effective else [])]
        remaining_segments = [
            self._segment_brief(case, s)
            for s in eff_segments
            if s is not None and not self._is_closed(s)
        ]

        route_options = [
            self._route_brief(case, r)
            for r in case.get("routes", [])
            if r.get("artifact_id") == aid and r.get("selectable", True)
        ]

        receipt = next((r for r in case.get("receipts", []) if r.get("artifact_id") == aid), None)
        custody_station_id = (receipt or {}).get("station_id") or (
            closed_segments[-1]["to_station"]["station_id"] if closed_segments else None
        )
        custody_station = self._station(case, custody_station_id) if custody_station_id else None
        current_custody = {
            "station_id": custody_station_id,
            "station_name": custody_station.get("name") if custody_station else custody_station_id,
            "station_kind": custody_station.get("kind") if custody_station else None,
            "physically_received": bool((receipt or {}).get("custody_confirmed_physically") or closed_segments),
            "receipt_no": (receipt or {}).get("receipt_no"),
            "actual_signed_at": (receipt or {}).get("actual_signed_at") or (closed_segments[-1].get("signed_at") if closed_segments else None),
            "signer": (receipt or {}).get("signer") or (closed_segments[-1].get("signer") if closed_segments else None),
            "receipt_recorded": bool((receipt or {}).get("recorded")),
            "warehouse_verified": bool((receipt or {}).get("warehouse_verified")),
            "receipt_verifiable": bool(
                (receipt or {}).get("receipt_no") and (receipt or {}).get("actual_signed_at")
            ),
        }

        orders = [o for o in case.get("orders", []) if o.get("artifact_id") == aid]
        active_order = self._order_by_id(case, case.get("continuation_order_id"))
        if active_order is None:
            active_order = orders[-1] if orders else None
        pickup = None
        if active_order:
            claim = active_order.get("claim")
            pickup = {
                "order_id": active_order.get("id"),
                "order_status": active_order.get("status"),
                "pickup_interrupted": bool(active_order.get("pickup_interrupted")),
                "claim_version": int(active_order.get("claim_version", 0) or 0),
                "claimed": bool(claim),
                "claim": claim,
            }

        appointments = [
            {
                "appointment_id": a.get("id"),
                "kind": a.get("kind"),
                "title": a.get("title"),
                "source_type": a.get("source_type"),
                "source_ref": a.get("source_ref"),
                "issued_by": a.get("issued_by"),
                "issued_at": a.get("issued_at"),
                "window": a.get("window"),
                "entry_window": a.get("entry_window"),
                "status": a.get("status"),
                "route_id": a.get("route_id"),
                "interrupted": bool(a.get("interrupted")),
            }
            for a in case.get("appointments", [])
            if a.get("artifact_id") == aid or aid in (a.get("artifact_ids", []) or [])
        ]

        resolved = self._reschedule_resolved(case, aid)
        need_reschedule = bool(affected and affected_open and not resolved)
        adjustments = [
            adj for adj in case.get("entry_adjustments", []) if adj.get("artifact_id") == aid
        ]

        return {
            "artifact_id": aid,
            "artifact_name": names.get(aid, aid),
            "affected_by_route_change": affected,
            "case_id": case.get("id"),
            "case_no": case.get("case_no"),
            "case_status": case.get("status"),
            "trip_no": case.get("trip_no"),
            "closed_segments": closed_segments,
            "closed_segment_count": len(closed_segments),
            "remaining_segments": remaining_segments,
            "remaining_segment_count": len(remaining_segments),
            "affected_pending_segment_ids": [s.get("id") for s in affected_open],
            "all_pending_segment_ids": [s.get("id") for s in open_segments],
            "effective_route_id": effective.get("id") if effective else None,
            "route_options": route_options,
            "current_custody": current_custody,
            "appointments": appointments,
            "pickup": pickup,
            "need_separate_arrival_appointment": need_reschedule,
            "reschedule_state": "已另约到展" if resolved else ("待另约到展时间" if need_reschedule else "无需另约"),
            "reschedule_reason": (
                "临时改道改变剩余路段与到展时段，原下一程/进场预约时段失效，需按所选路线另约到展与单件进场时间"
                if need_reschedule
                else ("已生成实际到展预约，可继续调整单件进场时间" if resolved else "改道未影响本件运输分段，按原计划继续待办")
            ),
            "continues_todo": bool(not affected and open_segments),
            "todo_reason": "同车未到达展品，临时改道不影响其运输分段，继续按原计划待办" if (not affected and open_segments) else None,
            "entry_adjustments": adjustments,
            "entry_time_adjusted": bool(adjustments),
            "destination_ready": self._destination_ready(case, aid),
        }

    @staticmethod
    def _destination_ready(case: dict[str, Any], aid: str) -> bool:
        """已办改派的展品必须有后续去处：有效可选路线 + 订单/预约至少其一。"""
        has_route = any(r.get("artifact_id") == aid for r in case.get("routes", []))
        has_order = any(o.get("artifact_id") == aid for o in case.get("orders", []))
        has_appt = any(
            a.get("artifact_id") == aid or aid in (a.get("artifact_ids", []) or [])
            for a in case.get("appointments", [])
        )
        return has_route and (has_order or has_appt)

    def filter_results(
        self,
        *,
        trip_no: str | None = None,
        artifact: str | None = None,
        keyword: str | None = None,
        need_reschedule: str | bool | None = None,
        affected_only: bool = False,
    ) -> dict[str, Any]:
        """优化后的改派筛选：按车次分组，一次核对同车全部展品的剩余路段。"""
        names = self.artifact_name_map()
        want_reschedule: bool | None = None
        if need_reschedule is not None and str(need_reschedule).strip() != "":
            want_reschedule = str(need_reschedule).strip().lower() in {"1", "true", "yes", "是", "需要"}

        groups: list[dict[str, Any]] = []
        flat_items: list[dict[str, Any]] = []
        closed_total = 0
        need_count = 0
        todo_count = 0
        candidate_count = 0
        orphan_count = 0

        for case in self.list_cases():
            if trip_no and str(trip_no).casefold() not in str(case.get("trip_no", "")).casefold():
                continue
            haystack = " ".join(str(case.get(k, "")) for k in ("case_no", "title", "trip_no", "status"))
            haystack += " " + " ".join(
                f"{s.get('artifact_id','')} {s.get('name','')}" for s in case.get("segments", [])
            )
            if keyword and keyword.casefold() not in haystack.casefold():
                continue

            aid_order: list[str] = []
            for seg in case.get("segments", []):
                aid = seg.get("artifact_id")
                if aid and aid not in aid_order:
                    aid_order.append(aid)
            for appt in case.get("appointments", []):
                for aid in appt.get("artifact_ids", []) or []:
                    if aid not in aid_order:
                        aid_order.append(aid)
                if appt.get("artifact_id") and appt["artifact_id"] not in aid_order:
                    aid_order.append(appt["artifact_id"])

            items = [self._artifact_view(case, aid, names) for aid in aid_order]
            if artifact:
                token = artifact.strip().casefold()
                items = [
                    it for it in items
                    if token in str(it["artifact_id"]).casefold()
                    or token in str(it["artifact_name"]).casefold()
                ]
            if affected_only:
                items = [it for it in items if it["affected_by_route_change"]]
            if want_reschedule is True:
                items = [it for it in items if it["need_separate_arrival_appointment"]]
            elif want_reschedule is False:
                items = [it for it in items if not it["need_separate_arrival_appointment"]]
            if not items:
                continue

            for it in items:
                closed_total += it["closed_segment_count"]
                if it["need_separate_arrival_appointment"]:
                    need_count += 1
                if it["continues_todo"]:
                    todo_count += 1
                if it["affected_by_route_change"] and it["case_id"]:
                    candidate_count += 1
                if not it["destination_ready"]:
                    orphan_count += 1
                flat_items.append(it)

            vehicle = case.get("vehicle", {}) or {}
            groups.append({
                "trip_no": case.get("trip_no"),
                "case_id": case.get("id"),
                "case_no": case.get("case_no"),
                "case_status": case.get("status"),
                "group_key": f"trip:{case.get('trip_no')}",
                "verification_hint": "同一车次只核对一次：已签收路段自动归档，仅展开剩余路段",
                "vehicle": vehicle,
                "exhibition": case.get("exhibition", {}),
                "route_change": case.get("route_change", {}),
                "stations": [
                    {
                        "station_id": s.get("id"), "station_name": s.get("name"),
                        "kind": s.get("kind"), "compliant": s.get("compliant"),
                        "hall_delivery_capacity": s.get("hall_delivery_capacity"),
                        "hall_slots": s.get("hall_slots", []),
                    }
                    for s in case.get("stations", [])
                ],
                "items": items,
            })

        summary = {
            "trip_group_count": len(groups),
            "case_count": len({g["case_id"] for g in groups}),
            "reassign_candidate_count": candidate_count,
            "need_reschedule_count": need_count,
            "continued_todo_count": todo_count,
            "closed_segment_count": closed_total,
            "orphan_artifact_count": orphan_count,
        }
        return {
            "ok": True,
            "generated_at": now_str(),
            "filter": {
                "trip_no": trip_no, "artifact": artifact, "keyword": keyword,
                "need_reschedule": want_reschedule, "affected_only": affected_only,
            },
            "summary": summary,
            "groups": groups,
            "results": flat_items,
        }

    # ─────────────────────── 路线回查（展位调整用） ───────────────────────

    def list_routes(self) -> dict[str, Any]:
        routes: list[dict[str, Any]] = []
        for case in self.list_cases():
            for route in case.get("routes", []):
                brief = self._route_brief(case, route)
                routes.append({
                    "case_id": case.get("id"), "case_no": case.get("case_no"),
                    "trip_no": case.get("trip_no"), **brief,
                })
        return {"ok": True, "generated_at": now_str(), "routes": routes, "total": len(routes)}

    def route_arrival(self, route_id: str) -> dict[str, Any]:
        for case in self.list_cases():
            route = self._route(case, route_id)
            if route is not None:
                return {
                    "ok": True,
                    "generated_at": now_str(),
                    "case_id": case.get("id"),
                    "case_no": case.get("case_no"),
                    "trip_no": case.get("trip_no"),
                    "exhibition": case.get("exhibition", {}),
                    "route": self._route_brief(case, route),
                    "lookup_note": "凭所选路线回查当时到达时段及对应藏品；调整展位进场时间以该时段为准",
                }
        raise CaseNotFound(f"路线 {route_id} 不存在")

    # ─────────────────────────── 溯源查询 ───────────────────────────

    def trace(self, case_id: int, artifact_id: str | None = None) -> dict[str, Any]:
        case = self.require_case(case_id)
        aid = artifact_id or AFFECTED_ARTIFACT_ID
        appts = case.get("appointments", [])

        def appt_brief(a: dict[str, Any]) -> dict[str, Any]:
            return {
                "id": a.get("id"),
                "appointment_id": a.get("id"),
                "kind": a.get("kind"), "title": a.get("title"),
                "source_type": a.get("source_type"), "source_ref": a.get("source_ref"),
                "issued_by": a.get("issued_by"), "issued_at": a.get("issued_at"),
                "artifact_id": a.get("artifact_id"), "artifact_ids": a.get("artifact_ids"),
                "hall": a.get("hall"), "booth": a.get("booth"),
                "window": a.get("window"), "entry_window": a.get("entry_window"),
                "arrive_at": a.get("arrive_at"), "route_id": a.get("route_id"),
                "order_id": a.get("order_id"), "status": a.get("status"),
                "interrupted": bool(a.get("interrupted")),
            }

        invitation = [appt_brief(a) for a in appts if a.get("kind") == "original_invitation"]
        actual = [
            appt_brief(a) for a in appts
            if a.get("kind") == "actual_arrival"
            and (not aid or a.get("artifact_id") == aid)
        ]
        curator_sent = [
            appt_brief(a) for a in appts
            if a.get("kind") in {"next_leg", "booth_entry"}
        ]
        source_chain = [appt_brief(a) for a in appts]
        receipts = [
            {
                "receipt_id": r.get("id"), "receipt_no": r.get("receipt_no"),
                "artifact_id": r.get("artifact_id"), "station_id": r.get("station_id"),
                "actual_signed_at": r.get("actual_signed_at"), "signer": r.get("signer"),
                "recorded": r.get("recorded"), "backfilled_at": r.get("backfilled_at"),
                "backfill_actor": r.get("backfill_actor"),
                "warehouse_verified": r.get("warehouse_verified"),
                "warehouse_confirmed_at": r.get("warehouse_confirmed_at"),
                "warehouse_confirmer": r.get("warehouse_confirmer"),
                "continuation_responsibility": r.get("continuation_responsibility"),
                "evidence": r.get("evidence"),
            }
            for r in case.get("receipts", [])
        ]
        claims = []
        for order in case.get("orders", []):
            if order.get("claim"):
                claims.append({"order_id": order.get("id"), "artifact_id": order.get("artifact_id"),
                               "claim": order.get("claim"), "status": order.get("status")})

        return {
            "ok": True,
            "case_id": case.get("id"),
            "case_no": case.get("case_no"),
            "artifact_id": aid,
            "curator": case.get("exhibition", {}).get("curator"),
            "layers": {
                "original_invitation": invitation,
                "curator_issued_appointments": curator_sent,
                "current_request": {
                    "request_no": case.get("case_no"),
                    "request_type": "temporary_route_change_reassign",
                    "status": case.get("status"),
                    "title": case.get("title"),
                    "route_change": case.get("route_change"),
                    "timeline": case.get("events", []),
                },
                "actual_arrival_appointment": actual,
            },
            "original_invitation": invitation,
            "current_request": {
                "request_no": case.get("case_no"),
                "status": case.get("status"),
                "route_change": case.get("route_change"),
                "timeline": case.get("events", []),
            },
            "actual_arrival_appointment": actual,
            "appointment_source_chain": source_chain,
            "receipts": receipts,
            "claims": claims,
            "integrity": {
                "orphan_artifacts": [
                    a for a in [AFFECTED_ARTIFACT_ID, SIBLING_ARTIFACT_ID]
                    if not self._destination_ready(case, a)
                ],
                "destination_ready": all(
                    self._destination_ready(case, a) for a in [AFFECTED_ARTIFACT_ID, SIBLING_ARTIFACT_ID]
                ),
            },
        }

    def get_receipts(self, case_id: int) -> dict[str, Any]:
        case = self.require_case(case_id)
        return {"ok": True, "case_no": case.get("case_no"), "receipts": case.get("receipts", [])}

    # ─────────────────────────── 状态流转动作 ───────────────────────────

    def issue_new_appointment(self, case_id: int, body: dict[str, Any] | None = None) -> dict[str, Any]:
        body = body or {}
        route_id = body.get("route_id") or "R-REROUTE-NEW"
        actor = str(body.get("actor") or body.get("issued_by") or "高教授")
        note = str(body.get("note") or "")
        with store.edit(MODULE):
            case = store.find(MODULE, case_id)
            if case is None:
                raise CaseNotFound(f"改派案件 {case_id} 不存在或已归档")
            route = self._route(case, str(route_id))
            if route is None:
                raise ReassignRuleError(f"路线 {route_id} 不存在，无法发出新路线预约")
            aid = route.get("artifact_id") or AFFECTED_ARTIFACT_ID
            if aid != AFFECTED_ARTIFACT_ID:
                raise ReassignRuleError("临时改道只影响青铜鼎（ARTI-0001）的下一程分段，不能为其他展品发改派新路线")
            if any(o.get("claim") for o in case.get("orders", [])):
                claimed = next(o for o in case["orders"] if o.get("claim"))
                raise ReassignRuleError(
                    f"订单 {claimed.get('id')} 已被车辆 {claimed['claim'].get('vehicle_plate')} 领取，"
                    "不能在领单后改发新路线；请先按领取冲突流程处理",
                    conflict=True, existing_claim=claimed.get("claim"), order_id=claimed.get("id"),
                )

            existing_id = case.get("new_route_appointment_id")
            existing = next((a for a in case.get("appointments", []) if a.get("id") == existing_id), None)
            if existing is not None and existing.get("route_id") == route["id"]:
                self._interrupt_pending_pickups(case)
                case["updated_at"] = now_str()
                return {
                    "message": f"新路线预约 {existing['id']} 已发出，司机端旧单领取处于中断状态（重复请求已幂等处理）",
                    "appointment": existing, "idempotent": True, "case": case,
                }

            slot = route.get("arrival_slots", [None])[0] if route.get("arrival_slots") else None
            idx = len([a for a in case.get("appointments", []) if a.get("kind") == "new_route"]) + 1
            first_seg = self._segment(case, route["segment_ids"][0]) if route.get("segment_ids") else None
            appt = {
                "id": f"AP-NEW-{case['id']:03d}-{idx}",
                "kind": "new_route",
                "title": f"青铜鼎新路线预约（{route.get('name')}）",
                "source_type": "reassign_request",
                "source_ref": case.get("case_no"),
                "request_no": case.get("case_no"),
                "route_change_notice": (case.get("route_change") or {}).get("notice_no"),
                "issued_by": actor,
                "issued_at": now_str(),
                "artifact_id": aid,
                "route_id": route["id"],
                "segment_ids": list(route.get("segment_ids", [])),
                "from_station_id": first_seg.get("from_station_id") if first_seg else None,
                "to_station_id": HALL_STATION_ID,
                "window": slot.get("window") if slot else None,
                "entry_window": slot.get("entry_window") if slot else None,
                "arrive_at": slot.get("arrive_at") if slot else None,
                "slot_id": slot.get("slot_id") if slot else None,
                "source_appointment_id": "AP-NEXT-OLD-01",
                "status": "已发出·司机端领取已中断",
                "interrupted": True,
            }
            case.setdefault("appointments", []).append(appt)
            case["new_route_appointment_id"] = appt["id"]
            case["effective_route_id"] = route["id"]
            self._interrupt_pending_pickups(case)
            case["status"] = "新路线已发·领取中断"
            self._event(
                case, actor, "发出新路线预约",
                f"{appt['id']}：{route.get('name')}；到达时段 {slot.get('arrive_at') if slot else '—'}，"
                f"进场时段 {slot.get('entry_window') if slot else '—'}；已中断司机端旧单领取。{note}".strip(),
            )
            case["updated_at"] = now_str()
            return {
                "message": f"新路线预约已发出（{appt['id']}），司机端旧单领取已中断，请补录旧站回执后重试续派",
                "appointment": appt, "case": case,
            }

    def _interrupt_pending_pickups(self, case: dict[str, Any]) -> None:
        """新路线预约发出后，关闭尚未领取的旧路线订单领取通道。"""
        for order in case.get("orders", []):
            if order.get("artifact_id") != AFFECTED_ARTIFACT_ID:
                continue
            if order.get("claim"):
                continue
            if order.get("route_id") != case.get("effective_route_id") or order.get("id") == "DO-OLD-NEXT-01":
                order["pickup_interrupted"] = True
                order["status"] = "领取已中断"
        for appt in case.get("appointments", []):
            if appt.get("id") == "AP-NEXT-OLD-01":
                appt["interrupted"] = True
                appt["status"] = "已中断（新路线预约已发出）"

    def backfill_receipt(self, case_id: int, body: dict[str, Any] | None = None) -> dict[str, Any]:
        body = body or {}
        actor = str(body.get("actor") or body.get("operator") or "旧中继站 吴建国")
        with store.edit(MODULE):
            case = store.find(MODULE, case_id)
            if case is None:
                raise CaseNotFound(f"改派案件 {case_id} 不存在或已归档")
            receipts = case.get("receipts", [])
            rc = next((r for r in receipts if r.get("artifact_id") == AFFECTED_ARTIFACT_ID and not r.get("recorded")), None)
            if rc is None:
                rc = next((r for r in receipts if r.get("artifact_id") == AFFECTED_ARTIFACT_ID), None)
                if rc is None:
                    raise ReassignRuleError("案件中没有青铜鼎的旧站签收回执可补录")
                return {
                    "message": f"旧站回执 {rc.get('receipt_no')} 已补录且可核对（重复补录已幂等返回）",
                    "receipt": rc, "idempotent": True, "case": case,
                }
            if body.get("receipt_no"):
                rc["receipt_no"] = str(body["receipt_no"])
            if body.get("actual_signed_at") or body.get("signed_at"):
                rc["actual_signed_at"] = str(body.get("actual_signed_at") or body.get("signed_at"))
            if body.get("signer"):
                rc["signer"] = str(body["signer"])
            if body.get("evidence"):
                rc["evidence"] = str(body["evidence"])
            rc["recorded"] = True
            rc["backfilled_at"] = now_str()
            rc["backfill_actor"] = actor
            seg = self._segment(case, rc.get("segment_id"))
            if seg is not None:
                seg["receipt_recorded"] = True
            case["status"] = "回执已补录·待库房确认"
            self._event(
                case, actor, "补录旧站迟到回执",
                f"补录 {rc.get('station_id')} 对青铜鼎的签收单 {rc.get('receipt_no')}："
                f"实际签收 {rc.get('actual_signed_at')}，签收人 {rc.get('signer')}，凭证可核对",
            )
            case["updated_at"] = now_str()
            return {
                "message": f"旧站迟到回执 {rc.get('receipt_no')} 已补录并可核对，等待库房确认实际签收与接续责任",
                "receipt": rc, "case": case,
            }

    def warehouse_confirm(self, case_id: int, body: dict[str, Any] | None = None) -> dict[str, Any]:
        body = body or {}
        actor = str(body.get("actor") or body.get("confirmer") or "库房保管员 孙德海")
        with store.edit(MODULE):
            case = store.find(MODULE, case_id)
            if case is None:
                raise CaseNotFound(f"改派案件 {case_id} 不存在或已归档")
            rc = next((r for r in case.get("receipts", []) if r.get("artifact_id") == AFFECTED_ARTIFACT_ID), None)
            if rc is None:
                raise ReassignRuleError("没有青铜鼎的签收回执可供库房核对")
            if not rc.get("recorded"):
                raise ReassignRuleError(
                    f"旧站回执 {rc.get('receipt_no')} 尚未补录，库房无法核对实际签收；请先补录回执"
                )
            if rc.get("warehouse_verified"):
                return {
                    "message": "库房已确认过该实际签收与接续责任（重复确认已幂等返回）",
                    "receipt": rc, "continuation_responsibility": rc.get("continuation_responsibility"),
                    "idempotent": True, "case": case,
                }
            station = self._station(case, rc.get("station_id"))
            confirmed_at = now_str()
            rc["warehouse_verified"] = True
            rc["warehouse_confirmed_at"] = confirmed_at
            rc["warehouse_confirmer"] = actor
            rc["continuation_responsibility"] = {
                "station_id": rc.get("station_id"),
                "station_name": station.get("name") if station else rc.get("station_id"),
                "responsible": True,
                "basis": f"实际签收单 {rc.get('receipt_no')}（{rc.get('actual_signed_at')} 由 {rc.get('signer')} 签收）",
                "responsibility": "由实际收下青铜鼎的旧中继站承担下一程接续运输责任，凭签收办理续派",
                "confirmed_by": actor,
                "confirmed_at": confirmed_at,
            }
            case["status"] = "库房已确认签收与接续责任"
            self._event(
                case, actor, "库房确认实际签收和接续责任",
                f"库房核对回执 {rc.get('receipt_no')} 与交接凭证属实，确认 "
                f"{rc['continuation_responsibility']['station_name']} 承担青铜鼎接续责任",
            )
            case["updated_at"] = confirmed_at
            return {
                "message": "库房已确认旧站实际签收及接续责任，可凭签收重试续派",
                "receipt": rc,
                "continuation_responsibility": rc["continuation_responsibility"],
                "case": case,
            }

    def retry_dispatch(self, case_id: int, body: dict[str, Any] | None = None) -> dict[str, Any]:
        body = body or {}
        actor = str(body.get("actor") or body.get("operator") or "调度员 宋涛")
        with store.edit(MODULE):
            case = store.find(MODULE, case_id)
            if case is None:
                raise CaseNotFound(f"改派案件 {case_id} 不存在或已归档")
            rc = next((r for r in case.get("receipts", []) if r.get("artifact_id") == AFFECTED_ARTIFACT_ID), None)
            if rc is None or not rc.get("recorded"):
                raise ReassignRuleError("旧站签收回执尚未补录核对，不能重试续派；请先补录旧站回执")

            existing_order = self._order_by_id(case, case.get("continuation_order_id"))
            if existing_order is not None:
                actual = next(
                    (a for a in case.get("appointments", []) if a.get("id") == case.get("actual_appointment_id")),
                    None,
                )
                return {
                    "message": f"续派订单 {existing_order.get('id')} 已存在，青铜鼎已有后续去处（重试幂等返回）",
                    "order": existing_order, "actual_appointment": actual, "idempotent": True, "case": case,
                }

            new_appt = next(
                (a for a in case.get("appointments", []) if a.get("id") == case.get("new_route_appointment_id")),
                None,
            )
            route_id = (
                body.get("route_id")
                or (new_appt.get("route_id") if new_appt else None)
                or case.get("effective_route_id")
                or "R-CONTINUE-OLD"
            )
            route = self._route(case, str(route_id))
            if route is None:
                raise ReassignRuleError(f"续派路线 {route_id} 不存在")
            open_seg_ids = [
                sid for sid in route.get("segment_ids", [])
                if (seg := self._segment(case, sid)) is not None and not self._is_closed(seg)
            ]
            if not open_seg_ids:
                raise ReassignRuleError("所选路线的路段均已签收结束，没有可续派的剩余路段")

            # 末段（离展厅配送）所占用的站点配送能力
            hall_seg = None
            for sid in reversed(route.get("segment_ids", [])):
                seg = self._segment(case, sid)
                if seg is not None and seg.get("hall_slot_id"):
                    hall_seg = seg
                    break
            cap_station = self._station(case, hall_seg.get("from_station_id")) if hall_seg else None
            slot = None
            if cap_station and hall_seg:
                slot = next(
                    (s for s in cap_station.get("hall_slots", []) if s.get("slot_id") == hall_seg.get("hall_slot_id")),
                    None,
                )
            if slot and slot.get("used"):
                raise ReassignRuleError(
                    f"配送能力冲突：{cap_station.get('name')} 离展厅的配送时段 {slot.get('window')} "
                    f"已被订单 {slot.get('reserved_by')} 占用，不能重复派车",
                    conflict=True,
                )

            idx = len([o for o in case.get("orders", []) if str(o.get("id", "")).startswith("DO-CONT")]) + 1
            order_id = f"DO-CONT-{case['id']:03d}-{idx}"
            actual_id = f"AP-ACTUAL-{case['id']:03d}-{idx}"
            if slot:
                slot["used"] = True
                slot["reserved_by"] = order_id

            route_slot = route.get("arrival_slots", [None])[0] if route.get("arrival_slots") else None
            adj = case.get("entry_adjustments", [])[-1] if case.get("entry_adjustments") else None
            entry_window = (
                (adj.get("new_entry_window") if adj and adj.get("new_entry_window") else None)
                or (route_slot.get("entry_window") if route_slot else None)
            )
            arrive_at = (
                (adj.get("new_arrival_time") if adj and adj.get("new_arrival_time") else None)
                or (route_slot.get("arrive_at") if route_slot else None)
            )
            delivery_window = (
                (adj.get("new_delivery_window") if adj and adj.get("new_delivery_window") else None)
                or (slot.get("window") if slot else (route_slot.get("window") if route_slot else None))
            )
            first_seg = self._segment(case, open_seg_ids[0])

            actual_appt = {
                "id": actual_id,
                "kind": "actual_arrival",
                "title": f"青铜鼎实际到展预约（续派订单 {order_id}）",
                "source_type": "retry_dispatch",
                "source_refs": [
                    case.get("case_no"), rc.get("receipt_no"),
                    case.get("new_route_appointment_id") or "AP-NEXT-OLD-01",
                    "INV-20260910-A103",
                ],
                "issued_by": actor,
                "created_at": now_str(),
                "artifact_id": AFFECTED_ARTIFACT_ID,
                "route_id": route["id"],
                "order_id": order_id,
                "segment_ids": open_seg_ids,
                "origin_station_id": first_seg.get("from_station_id") if first_seg else None,
                "destination_station_id": HALL_STATION_ID,
                "capacity_station_id": cap_station.get("id") if cap_station else None,
                "hall_slot_id": slot.get("slot_id") if slot else None,
                "window": delivery_window,
                "arrive_at": arrive_at,
                "entry_window": entry_window,
                "adjustment_id": adj.get("id") if adj else None,
                "status": "已生成·待司机领取",
            }
            order = {
                "id": order_id,
                "kind": "continuation",
                "title": f"青铜鼎续派运输订单（{route.get('name')}）",
                "artifact_id": AFFECTED_ARTIFACT_ID,
                "route_id": route["id"],
                "segment_ids": open_seg_ids,
                "origin_station_id": first_seg.get("from_station_id") if first_seg else None,
                "destination_station_id": HALL_STATION_ID,
                "capacity_station_id": cap_station.get("id") if cap_station else None,
                "hall_slot_id": slot.get("slot_id") if slot else None,
                "appointment_id": actual_id,
                "receipt_id": rc.get("id"),
                "receipt_no": rc.get("receipt_no"),
                "responsibility_station_id": (
                    (rc.get("continuation_responsibility") or {}).get("station_id") or rc.get("station_id")
                ),
                "status": "待领取",
                "pickup_interrupted": False,
                "claim_version": 0,
                "claim": None,
                "created_at": now_str(),
                "created_by": actor,
            }
            case.setdefault("orders", []).append(order)
            case.setdefault("appointments", []).append(actual_appt)
            case["continuation_order_id"] = order_id
            case["actual_appointment_id"] = actual_id
            case["status"] = (
                "续派已生成·待司机领取" if rc.get("warehouse_verified")
                else "续派已生成·待库房确认接续责任"
            )
            self._event(
                case, actor, "重试续派成功",
                f"凭已补录回执 {rc.get('receipt_no')} 生成续派订单 {order_id}（{route.get('name')}），"
                f"剩余路段 {len(open_seg_ids)} 段；实际到展预约 {actual_id}：到展 {arrive_at}、进场 {entry_window}；"
                f"配送能力 {slot.get('slot_id') if slot else '无'} 已锁定，展品后续去处完整",
            )
            case["updated_at"] = now_str()
            return {
                "message": f"续派重试成功：青铜鼎已有后续去处（订单 {order_id}、实际到展预约 {actual_id}）",
                "order": order, "actual_appointment": actual_appt, "receipt": rc, "case": case,
            }

    def claim(self, case_id: int, body: dict[str, Any] | None = None) -> dict[str, Any]:
        body = body or {}
        driver_name = str(body.get("driver_name") or body.get("driver") or "待登记司机")
        vehicle_plate = str(body.get("vehicle_plate") or body.get("plate") or "待登记车牌")
        driver_phone = str(body.get("driver_phone") or "")
        target_order_id = body.get("order_id")
        expected_version = body.get("claim_version")
        claim_token = body.get("claim_token")

        with store.edit(MODULE):
            case = store.find(MODULE, case_id)
            if case is None:
                raise CaseNotFound(f"改派案件 {case_id} 不存在或已归档")

            if target_order_id:
                order = self._order_by_id(case, str(target_order_id))
                if order is None:
                    raise ReassignRuleError(f"运输订单 {target_order_id} 不存在")
            else:
                # 默认领取重试续派生成的权威订单；尚未续派时回到旧下一程订单。
                order = self._order_by_id(case, case.get("continuation_order_id"))
                if order is None:
                    order = self._order_by_id(case, "DO-OLD-NEXT-01")
            if order is None:
                raise ReassignRuleError("当前没有可领取的运输订单；请先补录回执并重试续派")

            aid = order.get("artifact_id")
            if order.get("pickup_interrupted") or order.get("status") == "领取已中断":
                raise ReassignRuleError(
                    f"领取中断：新路线预约已发出，订单 {order.get('id')} 的司机端领取通道已关闭，"
                    "请领取重试续派后生成的新订单",
                    interrupted=True, order_id=order.get("id"),
                )
            if expected_version is not None and str(expected_version).strip() != "":
                try:
                    expected_v = int(expected_version)
                except (TypeError, ValueError):
                    expected_v = None
                if expected_v is not None and expected_v != int(order.get("claim_version", 0) or 0):
                    raise ReassignRuleError(
                        f"领取冲突：订单 {order.get('id')} 版本已变化（期望 v{expected_v}，"
                        f"当前 v{order.get('claim_version', 0)}），请刷新领取信息后重试",
                        conflict=True, order_id=order.get("id"),
                    )
            if claim_token and order.get("claim_token") and claim_token != order.get("claim_token"):
                raise ReassignRuleError("领取令牌不匹配，可能已被其他车辆领取", conflict=True,
                                        order_id=order.get("id"))

            if order.get("claim"):
                existing = order["claim"]
                raise ReassignRuleError(
                    f"领取冲突：{aid}（{self.artifact_name_map().get(aid, aid)}）已由车辆 "
                    f"{existing.get('vehicle_plate')}（司机 {existing.get('driver_name')}）于 "
                    f"{existing.get('claimed_at')} 领取；两辆车不能分别领取同一件文物",
                    conflict=True, existing_claim=existing, order_id=order.get("id"),
                )

            # 文物级跨订单/跨案件占用检查（同一 sqlite 写事务 + BEGIN IMMEDIATE 串行化）
            for other_case in self.list_cases():
                for other in other_case.get("orders", []):
                    claim = other.get("claim")
                    if other.get("artifact_id") == aid and claim and other.get("id") != order.get("id"):
                        raise ReassignRuleError(
                            f"领取冲突：{aid} 已在订单 {other.get('id')} 被车辆 {claim.get('vehicle_plate')} "
                            f"（司机 {claim.get('driver_name')}）领取，不能让两辆车分别领取同一件文物",
                            conflict=True, existing_claim=claim, order_id=other.get("id"),
                        )

            claimed_at = now_str()
            token = f"CLM-{case['id']:03d}-{order.get('id')}-{int(datetime.now().timestamp()) % 100000}"
            claim = {
                "claim_id": f"CLM-{case['id']:03d}-{len(case.get('events', [])) + 1}",
                "order_id": order.get("id"),
                "artifact_id": aid,
                "driver_name": driver_name,
                "vehicle_plate": vehicle_plate,
                "driver_phone": driver_phone,
                "claimed_at": claimed_at,
                "claim_token": token,
                "source": "driver_app",
            }
            order["claim"] = claim
            order["claim_token"] = token
            order["claim_version"] = int(order.get("claim_version", 0) or 0) + 1
            order["status"] = "已领取·待发运"
            if case.get("continuation_order_id") == order.get("id"):
                case["status"] = "司机已领单·待发运"
            self._event(
                case, driver_name, "司机领取订单",
                f"车辆 {vehicle_plate}（司机 {driver_name}）成功领取订单 {order.get('id')}，"
                f"文物 {aid} 领取锁定（令牌 {token}），其他车辆不可再领",
            )
            case["updated_at"] = claimed_at
            return {
                "message": f"领取成功：{driver_name}（{vehicle_plate}）已领取 {aid} 的订单 {order.get('id')}，"
                           "该文物领取权已锁定",
                "claim": claim, "order": order, "case": case,
            }

    def adjust_entry_time(self, case_id: int, body: dict[str, Any] | None = None) -> dict[str, Any]:
        body = body or {}
        aid = str(body.get("artifact_id") or AFFECTED_ARTIFACT_ID)
        actor = str(body.get("actor") or body.get("operator") or "高教授")
        reason = str(body.get("reason") or "展览筹划依据改派筛选结果调整单件进场时间")
        schedule: dict[str, Any] | None = None
        with store.edit(MODULE):
            case = store.find(MODULE, case_id)
            if case is None:
                raise CaseNotFound(f"改派案件 {case_id} 不存在或已归档")

            route = None
            slot = None
            route_id = body.get("route_id")
            slot_id = body.get("slot_id")
            if route_id:
                route = self._route(case, str(route_id))
                if route is None:
                    raise ReassignRuleError(f"所选路线 {route_id} 不存在，无法回查到达时段")
                if route.get("artifact_id") and route["artifact_id"] != aid:
                    raise ReassignRuleError(
                        f"路线 {route_id} 对应的藏品是 {route.get('artifact_id')}，与调整对象 {aid} 不一致"
                    )
            if slot_id:
                for candidate_route in ([route] if route else case.get("routes", [])):
                    if not candidate_route:
                        continue
                    found = next((s for s in candidate_route.get("arrival_slots", []) if s.get("slot_id") == str(slot_id)), None)
                    if found:
                        slot = found
                        route = route or candidate_route
                        break
                if slot is None:
                    raise ReassignRuleError(f"到达时段 {slot_id} 不存在，无法凭路线回查")
                if aid not in (slot.get("artifact_ids") or []):
                    raise ReassignRuleError(
                        f"时段 {slot_id} 对应藏品为 {slot.get('artifact_ids')}，不含 {aid}，不能据此调整"
                    )
            elif route and route.get("arrival_slots"):
                slot = route["arrival_slots"][0]

            booth_appt = next(
                (a for a in case.get("appointments", []) if a.get("kind") == "booth_entry" and a.get("artifact_id") == aid),
                None,
            )
            actual = next(
                (a for a in case.get("appointments", []) if a.get("id") == case.get("actual_appointment_id")),
                None,
            )
            old_entry_window = (booth_appt or {}).get("window") or (actual or {}).get("entry_window")
            new_entry_window = str(body.get("entry_window") or (slot or {}).get("entry_window") or "")
            new_arrival = str(body.get("arrival_time") or body.get("arrive_at") or (slot or {}).get("arrive_at") or "")
            new_delivery_window = str(body.get("window") or (slot or {}).get("window") or "")
            if not new_entry_window and not new_arrival:
                raise ReassignRuleError("请提供新的单件进场时段（entry_window）或选择可回查的路线到达时段")

            adj_id = f"ADJ-{case['id']:03d}-{len(case.get('entry_adjustments', [])) + 1}"
            adj = {
                "id": adj_id,
                "artifact_id": aid,
                "artifact_name": self.artifact_name_map().get(aid, aid),
                "route_id": route.get("id") if route else None,
                "route_name": route.get("name") if route else None,
                "slot_id": slot.get("slot_id") if slot else None,
                "old_entry_window": old_entry_window,
                "new_entry_window": new_entry_window or old_entry_window,
                "new_arrival_time": new_arrival or (actual or {}).get("arrive_at"),
                "new_delivery_window": new_delivery_window or (actual or {}).get("window"),
                "actor": actor,
                "reason": reason,
                "requested_at": now_str(),
                "source": "reassign_filter",
            }
            case.setdefault("entry_adjustments", []).append(adj)

            if booth_appt is not None and new_entry_window:
                booth_appt["window"] = new_entry_window
                booth_appt["entry_window"] = new_entry_window
                booth_appt["adjustment_id"] = adj_id
                booth_appt["status"] = "已按改派筛选调整·待进场"
            if actual is not None:
                if new_entry_window:
                    actual["entry_window"] = new_entry_window
                if new_arrival:
                    actual["arrive_at"] = new_arrival
                if new_delivery_window:
                    actual["window"] = new_delivery_window
                actual["adjustment_id"] = adj_id

            exhibition = case.get("exhibition", {}) or {}
            schedule = {
                "plan_id": exhibition.get("plan_id"),
                "exhibit_name": exhibition.get("name"),
                "hall": exhibition.get("hall"),
                "booth": exhibition.get("booth"),
                "curator": exhibition.get("curator"),
                "artifact_id": aid,
                "artifact_name": adj["artifact_name"],
                "entry_window": adj["new_entry_window"],
                "arrival_time": adj["new_arrival_time"],
                "delivery_window": adj["new_delivery_window"],
                "route_id": adj["route_id"],
                "route_name": adj["route_name"],
                "slot_id": adj["slot_id"],
                "adjustment_id": adj_id,
                "updated_at": adj["requested_at"],
                "updated_by": actor,
            }
            self._event(
                case, actor, "调整单件进场时间",
                f"展览筹划依据改派筛选结果，凭路线 {adj['route_id'] or '—'}（时段 {adj['slot_id'] or '手填'}）"
                f"将 {adj['artifact_name']} 进场时间由 {old_entry_window} 调整为 {adj['new_entry_window']}",
            )
            case["updated_at"] = adj["requested_at"]

        # 案件事务提交后，把单件进场安排同步到展览筹划模块的项目记录。
        if schedule.get("plan_id"):
            self._sync_exhibit_entry(schedule)
        return {
            "message": f"已按改派筛选结果调整 {schedule['artifact_name']} 的单件进场时间为 {schedule['entry_window']}，"
                       "并同步展览筹划项目与实际到展预约",
            "adjustment": adj, "schedule": schedule, "case": case,
        }

    def _sync_exhibit_entry(self, schedule: dict[str, Any]) -> None:
        plan_id = schedule.get("plan_id")
        if not plan_id:
            return
        with store.edit("exhibit_plan"):
            plan = store.find("exhibit_plan", int(plan_id))
            if plan is None:
                return
            arrangements = plan.setdefault("单件进场安排", {})
            arrangements[schedule["artifact_id"]] = {
                key: schedule.get(key)
                for key in (
                    "artifact_id", "artifact_name", "entry_window", "arrival_time",
                    "delivery_window", "route_id", "route_name", "slot_id",
                    "adjustment_id", "updated_at", "updated_by", "hall", "booth",
                )
            }
            plan["单件进场更新时间"] = schedule.get("updated_at")

    def exhibit_entry_schedule(self, plan_id: int) -> dict[str, Any]:
        """展览筹划侧：读取某展览项目下由改派筛选同步的单件进场安排。"""
        plan = store.find("exhibit_plan", plan_id)
        if plan is None:
            raise CaseNotFound(f"展览项目 {plan_id} 不存在")
        case = self.get_case(1)
        adjustments = (case or {}).get("entry_adjustments", []) if case else []
        return {
            "ok": True,
            "plan_id": plan_id,
            "exhibit_name": plan.get("展览名称"),
            "hall": plan.get("展厅区域"),
            "curator": plan.get("策展人"),
            "arrangements": plan.get("单件进场安排", {}),
            "reassign_adjustments": adjustments,
            "filter_summary": self.filter_results().get("summary") if case else None,
        }

    # ─────────────────────────── 动作别名分派 ───────────────────────────

    def run_case_action(
        self, case_id: int, action: str, payload: dict[str, Any] | None = None
    ) -> tuple[dict[str, Any] | None, str]:
        """供统一动作入口（含运输记录通用 actions 路由）按中文动作名分派。"""
        method_name = REASSIGN_ACTION_ALIASES.get(str(action).strip())
        if method_name is None:
            return None, f"动作「{action}」不属于运输改派可执行范围"
        try:
            result = getattr(self, method_name)(case_id, payload or {})
        except CaseNotFound as exc:
            return None, str(exc)
        except ReassignRuleError as exc:
            return None, exc.message
        return result, str(result.get("message", "操作完成"))


reassign_service = TransportReassignService()
