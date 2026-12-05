"""运输改派演示案例数据（与 app.store / app.seed 解耦，避免循环导入）。

场景主线（对应需求叙述）：
- 车次 CC-20260916-01 共载两件展品：ARTI-0001 青铜鼎、ARTI-0006 甲骨文残片；
- 临时改道只影响青铜鼎的下一程分段（D-S2）；
- 改派单创建时，旧中继站 ST-OLD 已实际收下青铜鼎，但签收回执迟到未补录；
- 策展人高教授已发出下一程预约与展位进场预约，司机尚未领单；
- 旧中继站与新中继站离 A 展厅各有且仅有一次配送能力（hall_slots）；
- 已签收结束的 D-S1 不得进入待改派剩余路段；同车甲骨文残片未到达，继续待办。
"""
from __future__ import annotations

from typing import Any

REASSIGN_CASES: list[dict[str, Any]] = [
    {
        "id": 1,
        "case_no": "RA-20260916-001",
        "status": "改派已创建",
        "pending": True,
        "abnormal": True,
        "title": "车次CC-20260916-01临时改道·青铜鼎下一程改派",
        "trip_no": "CC-20260916-01",
        "effective_route_id": "R-ORIG-DING",
        "vehicle": {
            "plate": "浙A·W1024",
            "vehicle_type": "恒温恒湿文物运输车",
            "carrier": "省博文物运输队",
            "escort": "张卫东",
        },
        "route_change": {
            "notice_no": "GD-20260916-03",
            "reason": "城西干道夜间临时交通管制（路面抢修），原下一程直达分段无法通行",
            "notified_at": "2026-09-16 17:40",
            "affected_artifact_ids": ["ARTI-0001"],
            "affected_segment_ids": ["D-S2"],
        },
        "exhibition": {
            "plan_id": 1,
            "name": "商周青铜器精品展",
            "hall": "A展厅一层",
            "booth": "A1-03 青铜重器展位",
            "curator": "高教授",
            "original_entry_window": "2026-09-18 09:00-11:00",
            "original_arrival_time": "2026-09-18 09:20",
        },
        "stations": [
            {
                "id": "WH-QT", "name": "省博物馆青铜器库", "kind": "起运库房",
                "compliant": True, "hall_delivery_capacity": 0, "hall_slots": [],
            },
            {
                "id": "WH-JG", "name": "省博物馆甲骨文库", "kind": "起运库房",
                "compliant": True, "hall_delivery_capacity": 0, "hall_slots": [],
            },
            {
                "id": "ST-OLD", "name": "西城中转中继站（旧中继站）", "kind": "中继站",
                "compliant": True, "hall_delivery_capacity": 1,
                "hall_slots": [
                    {
                        "slot_id": "OLD-HALL-0918",
                        "window": "2026-09-18 08:00-10:00",
                        "depart_at": "2026-09-18 08:00",
                        "arrive_at": "2026-09-18 09:20",
                        "used": False, "reserved_by": None,
                    }
                ],
            },
            {
                "id": "ST-JG", "name": "城南甲骨专项中转站", "kind": "中继站",
                "compliant": True, "hall_delivery_capacity": 1,
                "hall_slots": [
                    {
                        "slot_id": "JG-HALL-0919",
                        "window": "2026-09-19 14:00-16:00",
                        "depart_at": "2026-09-19 14:00",
                        "arrive_at": "2026-09-19 15:00",
                        "used": False, "reserved_by": None,
                    }
                ],
            },
            {
                "id": "ST-NEW", "name": "东环合规中继站（新站）", "kind": "中继站",
                "compliant": True, "hall_delivery_capacity": 1,
                "hall_slots": [
                    {
                        "slot_id": "NEW-HALL-0919",
                        "window": "2026-09-19 09:00-11:00",
                        "depart_at": "2026-09-19 09:00",
                        "arrive_at": "2026-09-19 10:20",
                        "used": False, "reserved_by": None,
                    }
                ],
            },
            {
                "id": "HALL-A", "name": "A展厅一层展位交接区", "kind": "展厅",
                "compliant": True, "hall_delivery_capacity": 0, "hall_slots": [],
            },
        ],
        "routes": [
            {
                "id": "R-ORIG-DING", "name": "原路线·青铜鼎：青铜器库→旧中继站→A展厅",
                "kind": "original", "artifact_id": "ARTI-0001",
                "segment_ids": ["D-S1", "D-S2"], "selectable": True,
                "arrival_slots": [
                    {
                        "slot_id": "SLOT-ORIG-DING-HALL", "segment_id": "D-S2",
                        "arrive_at": "2026-09-18 09:20", "window": "2026-09-18 08:00-10:00",
                        "entry_window": "2026-09-18 09:00-11:00",
                        "station_id": "HALL-A", "artifact_ids": ["ARTI-0001"],
                    }
                ],
            },
            {
                "id": "R-ORIG-JIA", "name": "原路线·甲骨文残片：甲骨文库→城南中转站→A展厅",
                "kind": "original", "artifact_id": "ARTI-0006",
                "segment_ids": ["J-S1", "J-S2"], "selectable": True,
                "arrival_slots": [
                    {
                        "slot_id": "SLOT-ORIG-JIA-HALL", "segment_id": "J-S2",
                        "arrive_at": "2026-09-19 15:00", "window": "2026-09-19 14:00-16:00",
                        "entry_window": "2026-09-19 15:00-17:00",
                        "station_id": "HALL-A", "artifact_ids": ["ARTI-0006"],
                    }
                ],
            },
            {
                "id": "R-REROUTE-NEW", "name": "临时改道路线·青铜鼎：旧中继站→东环新站→A展厅",
                "kind": "reroute", "artifact_id": "ARTI-0001",
                "segment_ids": ["D-R1", "D-R2"], "selectable": True,
                "arrival_slots": [
                    {
                        "slot_id": "SLOT-NEW-DING-HALL", "segment_id": "D-R2",
                        "arrive_at": "2026-09-19 10:20", "window": "2026-09-19 09:00-11:00",
                        "entry_window": "2026-09-19 09:30-11:30",
                        "station_id": "HALL-A", "artifact_ids": ["ARTI-0001"],
                    }
                ],
            },
            {
                "id": "R-CONTINUE-OLD", "name": "凭签收续派路线·青铜鼎：旧中继站直达A展厅",
                "kind": "continue", "artifact_id": "ARTI-0001",
                "segment_ids": ["D-C1"], "selectable": True,
                "arrival_slots": [
                    {
                        "slot_id": "SLOT-OLD-DING-HALL", "segment_id": "D-C1",
                        "arrive_at": "2026-09-18 09:20", "window": "2026-09-18 08:00-10:00",
                        "entry_window": "2026-09-18 09:00-11:00",
                        "station_id": "HALL-A", "artifact_ids": ["ARTI-0001"],
                    }
                ],
            },
        ],
        "segments": [
            {
                "id": "D-S1", "artifact_id": "ARTI-0001", "seq": 1,
                "trip_no": "CC-20260916-01",
                "name": "省博物馆青铜器库→西城中转中继站",
                "from_station_id": "WH-QT", "to_station_id": "ST-OLD",
                "mode": "恒温恒湿专业运输车",
                "planned_depart": "2026-09-16 06:00", "planned_arrive": "2026-09-16 09:30",
                "status": "已签收", "closed": True,
                "signed_at": "2026-09-16 09:12", "signer": "吴建国（旧站接收员）",
                "receipt_id": "RC-OLD-DING-01",
                "note": "旧站实际收下青铜鼎；回执迟到，系统内尚未补录",
            },
            {
                "id": "D-S2", "artifact_id": "ARTI-0001", "seq": 2,
                "trip_no": "CC-20260916-01",
                "name": "西城中转中继站→A展厅（原下一程直达分段）",
                "from_station_id": "ST-OLD", "to_station_id": "HALL-A",
                "mode": "恒温恒湿专业运输车",
                "planned_depart": "2026-09-18 08:00", "planned_arrive": "2026-09-18 09:20",
                "status": "待改派", "closed": False,
                "affected_by_route_change": True,
                "order_id": "DO-OLD-NEXT-01", "appointment_id": "AP-NEXT-OLD-01",
                "hall_slot_id": "OLD-HALL-0918",
                "note": "临时改道直接影响的下一程分段；预约已发、司机未领单",
            },
            {
                "id": "D-R1", "artifact_id": "ARTI-0001", "seq": 2,
                "trip_no": "CC-20260916-01",
                "name": "西城中转中继站→东环合规中继站（改道首段）",
                "from_station_id": "ST-OLD", "to_station_id": "ST-NEW",
                "mode": "恒温恒湿专业运输车",
                "planned_depart": "2026-09-18 06:30", "planned_arrive": "2026-09-18 08:40",
                "status": "待执行", "closed": False,
                "route_id": "R-REROUTE-NEW",
                "note": "改道后新增中转分段",
            },
            {
                "id": "D-R2", "artifact_id": "ARTI-0001", "seq": 3,
                "trip_no": "CC-20260916-01",
                "name": "东环合规中继站→A展厅（改道末段）",
                "from_station_id": "ST-NEW", "to_station_id": "HALL-A",
                "mode": "恒温恒湿专业运输车",
                "planned_depart": "2026-09-19 09:00", "planned_arrive": "2026-09-19 10:20",
                "status": "待执行", "closed": False,
                "route_id": "R-REROUTE-NEW", "hall_slot_id": "NEW-HALL-0919",
                "note": "占用新站离展厅唯一一次配送能力",
            },
            {
                "id": "D-C1", "artifact_id": "ARTI-0001", "seq": 2,
                "trip_no": "CC-20260916-01",
                "name": "西城中转中继站→A展厅（凭签收续派直达段）",
                "from_station_id": "ST-OLD", "to_station_id": "HALL-A",
                "mode": "恒温恒湿专业运输车",
                "planned_depart": "2026-09-18 08:00", "planned_arrive": "2026-09-18 09:20",
                "status": "待执行", "closed": False,
                "route_id": "R-CONTINUE-OLD", "hall_slot_id": "OLD-HALL-0918",
                "note": "旧站凭实际签收续派，占用旧站离展厅唯一一次配送能力",
            },
            {
                "id": "J-S1", "artifact_id": "ARTI-0006", "seq": 1,
                "trip_no": "CC-20260916-01",
                "name": "省博物馆甲骨文库→城南甲骨专项中转站",
                "from_station_id": "WH-JG", "to_station_id": "ST-JG",
                "mode": "防震专业运输车",
                "planned_depart": "2026-09-16 06:00", "planned_arrive": "2026-09-17 16:00",
                "status": "运输中", "closed": False,
                "note": "与青铜鼎共用同一车次发运，当前在途、尚未到达",
            },
            {
                "id": "J-S2", "artifact_id": "ARTI-0006", "seq": 2,
                "trip_no": "CC-20260916-01",
                "name": "城南甲骨专项中转站→A展厅",
                "from_station_id": "ST-JG", "to_station_id": "HALL-A",
                "mode": "防震专业运输车",
                "planned_depart": "2026-09-19 14:00", "planned_arrive": "2026-09-19 15:00",
                "status": "待运输", "closed": False,
                "route_id": "R-ORIG-JIA", "hall_slot_id": "JG-HALL-0919",
                "note": "不受临时改道影响，继续按原计划待办",
            },
        ],
        "receipts": [
            {
                "id": "RC-OLD-DING-01",
                "segment_id": "D-S1",
                "artifact_id": "ARTI-0001",
                "station_id": "ST-OLD",
                "receipt_no": "JZ-20260916-07",
                "actual_signed_at": "2026-09-16 09:12",
                "signer": "吴建国",
                "custody_confirmed_physically": True,
                "evidence": "纸质签收回执 + 交接单 HD-20260916-11（旧站系统故障，回执迟到未回传）",
                "recorded": False,
                "backfilled_at": None,
                "backfill_actor": None,
                "warehouse_verified": False,
                "warehouse_confirmed_at": None,
                "warehouse_confirmer": None,
                "continuation_responsibility": None,
            }
        ],
        "appointments": [
            {
                "id": "INV-20260910-A103",
                "kind": "original_invitation",
                "title": "商周青铜器精品展·A1-03展位进场邀约（原邀约）",
                "source_type": "exhibition_invitation",
                "source_ref": "展方进场邀约 YQ-20260910-002",
                "issued_by": "展览组委会 何主任",
                "issued_at": "2026-09-10 10:00",
                "artifact_ids": ["ARTI-0001", "ARTI-0006"],
                "hall": "A展厅一层", "booth": "A1-03 青铜重器展位",
                "window": "2026-09-18 09:00-11:00",
                "item_windows": [
                    {"artifact_id": "ARTI-0001", "window": "2026-09-18 09:00-11:00"},
                    {"artifact_id": "ARTI-0006", "window": "2026-09-19 15:00-17:00"},
                ],
                "status": "有效",
            },
            {
                "id": "AP-NEXT-OLD-01",
                "kind": "next_leg",
                "title": "青铜鼎下一程配送预约（旧路线·旧中继站→A展厅）",
                "source_type": "curator_issued",
                "source_ref": "INV-20260910-A103",
                "issued_by": "高教授",
                "issued_at": "2026-09-16 15:20",
                "artifact_id": "ARTI-0001",
                "route_id": "R-ORIG-DING",
                "segment_id": "D-S2",
                "from_station_id": "ST-OLD",
                "to_station_id": "HALL-A",
                "window": "2026-09-18 08:00-10:00",
                "entry_window": "2026-09-18 09:00-11:00",
                "status": "已发出·司机未领单",
                "interrupted": False,
            },
            {
                "id": "AP-BOOTH-DING-01",
                "kind": "booth_entry",
                "title": "青铜鼎A1-03展位进场预约（原时段）",
                "source_type": "curator_issued",
                "source_ref": "INV-20260910-A103",
                "issued_by": "高教授",
                "issued_at": "2026-09-16 15:25",
                "artifact_id": "ARTI-0001",
                "hall": "A展厅一层",
                "booth": "A1-03 青铜重器展位",
                "window": "2026-09-18 09:00-11:00",
                "status": "已发出·待进场",
            },
            {
                "id": "AP-BOOTH-JIA-01",
                "kind": "booth_entry",
                "title": "甲骨文残片A1-03展位进场预约",
                "source_type": "curator_issued",
                "source_ref": "INV-20260910-A103",
                "issued_by": "高教授",
                "issued_at": "2026-09-16 15:26",
                "artifact_id": "ARTI-0006",
                "hall": "A展厅一层",
                "booth": "A1-03 青铜重器展位",
                "window": "2026-09-19 15:00-17:00",
                "status": "已发出·待进场",
            },
        ],
        "orders": [
            {
                "id": "DO-OLD-NEXT-01",
                "kind": "next_leg",
                "title": "青铜鼎旧路线下一程运输订单",
                "artifact_id": "ARTI-0001",
                "route_id": "R-ORIG-DING",
                "segment_ids": ["D-S2"],
                "origin_station_id": "ST-OLD",
                "destination_station_id": "HALL-A",
                "appointment_id": "AP-NEXT-OLD-01",
                "status": "待领取",
                "pickup_interrupted": False,
                "claim_version": 0,
                "claim": None,
            }
        ],
        "dispatch_attempts": [
            {
                "id": "DA-20260916-01",
                "at": "2026-09-16 18:12",
                "actor": "调度员 宋涛",
                "action": "重试续派（改派创建后首次）",
                "result": "拦截",
                "reason": "旧中继站青铜鼎签收回执尚未补录，实际签收与接续责任无法核对，续派不予放行",
            }
        ],
        "continuation_order_id": None,
        "new_route_appointment_id": None,
        "actual_appointment_id": None,
        "entry_adjustments": [],
        "events": [
            {"at": "2026-09-16 06:00", "actor": "张卫东", "action": "同车发运",
             "detail": "车次CC-20260916-01（浙A·W1024）共载青铜鼎ARTI-0001与甲骨文残片ARTI-0006自省博院区发运"},
            {"at": "2026-09-16 09:12", "actor": "吴建国", "action": "旧站实际签收",
             "detail": "西城中转中继站实际收下青铜鼎，签收单JZ-20260916-07；因站点系统故障回执迟到未回传"},
            {"at": "2026-09-16 15:20", "actor": "高教授", "action": "发出下一程预约",
             "detail": "按原路线发出旧中继站→A展厅下一程配送预约AP-NEXT-OLD-01（09-18 08:00-10:00）"},
            {"at": "2026-09-16 15:25", "actor": "高教授", "action": "发出展位进场预约",
             "detail": "发出青铜鼎A1-03展位进场预约AP-BOOTH-DING-01（2026-09-18 09:00-11:00）"},
            {"at": "2026-09-16 17:40", "actor": "交通管制通知", "action": "临时改道通知",
             "detail": "GD-20260916-03：城西干道管制，仅影响青铜鼎下一程分段D-S2，不影响同车甲骨文残片"},
            {"at": "2026-09-16 18:05", "actor": "调度员 宋涛", "action": "创建改派单",
             "detail": "创建RA-20260916-001；旧站已实际收鼎但回执迟到；策展预约已发，司机尚未领单"},
            {"at": "2026-09-16 18:12", "actor": "调度员 宋涛", "action": "续派被拦截",
             "detail": "回执缺失无法核对实际签收，首次续派重试被拦截（DA-20260916-01）"},
        ],
        "updated_at": "2026-09-16 18:12",
    }
]


# 追加到既有 transport_record 模块的分段级运输记录：
# 让“运输记录”现有列表/筛选能直接看到同一车次的分段与改派关联。
EXTRA_TRANSPORT_ROWS: list[dict[str, Any]] = [
    {
        "id": 6, "status": "已到达", "pending": False, "abnormal": False,
        "运输任务": "车次CC-20260916-01 青铜鼎首程 青铜器库→西城中转站",
        "文物清单": "ARTI-0001青铜鼎1件（同车共运ARTI-0006甲骨文残片）",
        "运输方式": "恒温恒湿专业运输车", "承运单位": "省博文物运输队",
        "起运时间": "2026-09-16 06:00", "到达时间": "2026-09-16 09:12",
        "押运人": "张卫东",
        "备注说明": "旧站已实际签收（JZ-20260916-07），签收回执迟到待补录；改派单RA-20260916-001",
        "车次": "CC-20260916-01", "路段": "D-S1", "路段状态": "已签收",
        "签收状态": "已签收-回执待补录", "改派单号": "RA-20260916-001",
        "reassign_case_id": 1,
    },
    {
        "id": 7, "status": "待运输", "pending": True, "abnormal": True,
        "运输任务": "车次CC-20260916-01 青铜鼎下一程 旧中转站→A展厅（原分段）",
        "文物清单": "ARTI-0001青铜鼎1件",
        "运输方式": "恒温恒湿专业运输车", "承运单位": "省博文物运输队",
        "起运时间": "", "到达时间": "计划2026-09-18 09:20",
        "押运人": "张卫东",
        "备注说明": "临时改道影响分段D-S2；策展已发下一程与展位进场预约，司机尚未领单",
        "车次": "CC-20260916-01", "路段": "D-S2", "路段状态": "待改派",
        "签收状态": "未签收", "改派单号": "RA-20260916-001",
        "reassign_case_id": 1,
    },
    {
        "id": 8, "status": "待运输", "pending": True, "abnormal": False,
        "运输任务": "车次CC-20260916-01 青铜鼎改道 旧中转站→东环新站",
        "文物清单": "ARTI-0001青铜鼎1件",
        "运输方式": "恒温恒湿专业运输车", "承运单位": "省博文物运输队",
        "起运时间": "", "到达时间": "计划2026-09-18 08:40",
        "押运人": "张卫东",
        "备注说明": "改道路线R-REROUTE-NEW首段D-R1",
        "车次": "CC-20260916-01", "路段": "D-R1", "路段状态": "待执行",
        "签收状态": "未签收", "改派单号": "RA-20260916-001",
        "reassign_case_id": 1,
    },
    {
        "id": 9, "status": "待运输", "pending": True, "abnormal": False,
        "运输任务": "车次CC-20260916-01 青铜鼎改道末程 东环新站→A展厅",
        "文物清单": "ARTI-0001青铜鼎1件",
        "运输方式": "恒温恒湿专业运输车", "承运单位": "省博文物运输队",
        "起运时间": "", "到达时间": "计划2026-09-19 10:20",
        "押运人": "张卫东",
        "备注说明": "占用新站离展厅唯一配送能力NEW-HALL-0919；到展时段需另约",
        "车次": "CC-20260916-01", "路段": "D-R2", "路段状态": "待执行",
        "签收状态": "未签收", "改派单号": "RA-20260916-001",
        "reassign_case_id": 1,
    },
    {
        "id": 10, "status": "运输中", "pending": True, "abnormal": False,
        "运输任务": "车次CC-20260916-01 甲骨文残片首程 甲骨文库→城南中转站",
        "文物清单": "ARTI-0006甲骨文残片1件",
        "运输方式": "防震专业运输车", "承运单位": "省博文物运输队",
        "起运时间": "2026-09-16 06:00", "到达时间": "预计2026-09-17 16:00",
        "押运人": "张卫东",
        "备注说明": "与青铜鼎共用车次，未到达；临时改道不影响本件，继续待办",
        "车次": "CC-20260916-01", "路段": "J-S1", "路段状态": "运输中",
        "签收状态": "未签收", "改派单号": "",
        "reassign_case_id": 0,
    },
]
