"""运输记录领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。

车次改线/改派的聚合筛选与状态流转在 ``app.services.transport_reassign`` 中实现；
本服务保留通用运输档案能力，并把改派类动作按 ``reassign_case_id`` 分派过去，
这样运输记录页面上的既有动作入口也能驱动改派流程。
"""
from __future__ import annotations

from typing import Any

from app.services.base import BaseModuleService
from app.services.transport_reassign import REASSIGN_ACTION_ALIASES, reassign_service


class TransportRecordService(BaseModuleService):
    MODULE = "transport_record"
    ENTITY = "运输档案"
    OPERATION_TERM = "安排运输"
    ACTION_HOLD = None
    LIST_FIELDS = ["运输任务", "文物清单", "运输方式", "承运单位", "起运时间", "到达时间", "押运人", "备注说明"]
    # 分段级记录携带的车次/路段字段：支持「按车次一次筛出同一车次全部路段」。
    FILTER_FIELDS = ["车次", "路段", "路段状态", "签收状态", "改派单号"]
    REQUIRED_FIELDS = ["运输任务", "文物清单", "运输方式"]
    STATUS_ORDER = ["待运输", "运输中", "已到达", "异常滞留"]
    ACTION_RULES = {"安排运输": "运输中", "起运登记": "已到达", "到达验收": "异常滞留", "异常报告": "待运输"}
    NEGATIVE_ACTIONS = []

    def run_action(
        self,
        entry_id: int,
        action: str,
        remark: str | None = None,
    ) -> tuple[dict[str, Any] | None, str]:
        """改派类动作分派到改派领域；其余动作走运输档案通用状态机。"""
        if action in REASSIGN_ACTION_ALIASES:
            row = self.get_entry(entry_id)
            case_id = int((row or {}).get("reassign_case_id") or 1)
            payload: dict[str, Any] = {}
            if remark:
                payload["actor"] = remark
            entry, message = reassign_service.run_case_action(case_id, action, payload)
            # 既有动作契约要求返回运输档案行；改派动作返回案件视图作为 entry。
            return entry, message
        return super().run_action(entry_id, action, remark=remark)
