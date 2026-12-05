# 文物修复保护档案系统

文物修复师、检测分析师和保护规划师共同管理可移动文物的检测评估、修复方案和预防性保护记录，核验修复效果后按年度汇总保护成果报告。

界面使用 Vue 3 + Vite + TypeScript，服务使用 FastAPI（Python）。
两边各自独立启动，前端 dev server 已关掉自动打开页面，启动后按终端打印的地址手工打开。

## 目录结构

```text
.
├── frontend/                 Vue 3 + Vite + TypeScript 前端
│   ├── src/views/WorkbenchView.vue|tsx  全部模块共享工作台
│   ├── src/data/modules.ts              18个业务模块配置
│   ├── src/api/              统一请求封装
│   └── vite.config.ts        dev server 配置（open: false）
├── backend/                  FastAPI（Python） 后端
│   ├── app/routers/resource.py  通用查询/导出/登记/动作接口
│   ├── app/services/<key>.py    每个模块独立领域逻辑
│   ├── app/services/base.py     共享服务骨架
│   └── app/store.py          内存数据仓库与示例数据
├── .gitignore
└── docker-compose.yml
```

## 启动

### 后端

```bash
cd backend
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
./run.sh
```

健康检查：`curl http://127.0.0.1:8000/api/health`

### 前端

```bash
cd frontend
npm ci
npm run dev
```

前端默认监听 `http://127.0.0.1:5173/`，dev server 不会自动打开浏览器，
需要自己访问。`/api` 由 vite 代理到后端 `http://127.0.0.1:8000`。

## 业务模块

| 模块 | 目录 | 业务对象 | 主要字段 |
| --- | --- | --- | --- |
| 文物登记 | `artifact_register` | 藏品档案 | 藏品编号、藏品名称、年代 |
| 病害评估 | `damage_assess` | 评估记录 | 关联藏品、病害类型、病害程度 |
| 材料分析 | `material_analysis` | 分析报告 | 分析样品、分析方法、成分结果 |
| 修复方案 | `restore_plan` | 方案文档 | 关联藏品、修复目标、修复工艺 |
| 修复实施 | `restore_process` | 实施记录 | 关联方案、操作步骤、使用材料 |
| 修复验收 | `restore_accept` | 验收记录 | 关联方案、验收项目、验收标准 |
| 环境监控 | `env_monitor` | 环境记录 | 监测区域、温度、湿度 |
| 虫霉防治 | `pest_control` | 防治记录 | 监测区域、虫害种类、霉变程度 |
| 展览筹划 | `exhibit_plan` | 展览项目 | 展览名称、展览主题、借展文物 |
| 外借管理 | `loan_out` | 借展档案 | 藏品编号、借用单位、借展项目 |
| 运输记录 | `transport_record` | 运输档案 | 运输任务、文物清单、运输方式 |
| 保险管理 | `insurance_policy` | 保单档案 | 关联文物、保险公司、保险金额 |
| 数字化项目 | `digitize_project` | 采集任务 | 关联藏品、采集方式、分辨率 |
| 技艺培训 | `skill_training` | 培训记录 | 培训主题、培训对象、培训讲师 |
| 学术成果 | `research_pub` | 研究成果 | 成果标题、研究领域、作者 |
| 年度报告 | `annual_report` | 保护年报 | 报告年份、保护项目、完成数量 |
| 设备校准 | `equipment_calib` | 计量档案 | 设备名称、设备型号、校准参数 |
| 标准管理 | `standard_reg` | 标准文献 | 标准编号、标准名称、发布机构 |

## 运输车次改派筛选（同车次改线）

运输记录在通用列表之外，新增「车次改派」领域（`backend/app/services/transport_reassign.py`、
`backend/app/routers/reassign.py`，数据存于 `transport_reassign` 模块），把同一车次的多件展品
按车次分组、按运输分段投影，避免改线时逐段重复核对。内置演示案例 `RA-20260916-001`
（车次 `CC-20260916-01`）：青铜鼎 `ARTI-0001` 与甲骨文残片 `ARTI-0006` 共用车次，
临时改道只影响青铜鼎下一程 `D-S2`；旧中继站 `ST-OLD` 改派创建时已实际收鼎但回执迟到，
策展人已发下一程与展位进场预约、司机未领单；旧站与新站 `ST-NEW` 离 A 展厅各有一次配送能力。

关键规则：已签收结束的分段只进 `closed_segments`，绝不进入剩余/待改派路段；同车未到达的
甲骨文残片标记 `continues_todo` 继续待办；改派展品必须始终有后续去处（`destination_ready`）。

接口（均返回统一 `{ok, message, ...}` 回执，业务失败为 HTTP 200 + `ok:false`，冲突带
`conflict:true`）：

- `GET /api/transport-reassign/filter`（别名 `/api/transport_record/reassign-filter`、
  `/api/transport-record/reassign-filter`、`/api/transport_reassign/filter`、
  `/api/transport-reassign`）：按车次分组的筛选结果，支持 `trip_no`、`artifact`、`keyword`、
  `need_reschedule`、`affected_only`。
- `GET /api/transport-reassign/routes` 与 `/api/transport-reassign/routes/{route_id}/arrival-slots`：
  凭选择的路线回查到达时段、进场时段、对应藏品与站点配送能力占用。
- `GET /api/transport-reassign/cases`、`/cases/{id}`、`/cases/{id}/trace`、`/cases/{id}/receipts`。
- `POST /api/transport-reassign/cases/{id}/issue-new-appointment`：发出新路线预约并中断司机端旧单领取。
- `POST .../backfill-receipt`：补录旧站迟到回执（可核对）。
- `POST .../warehouse-confirm`：库房确认实际签收与接续责任（责任落到真正收鼎的旧站）。
- `POST .../retry-dispatch`：凭核对后的签收重试续派，生成续派订单与实际到展预约并锁定站点配送能力。
- `POST .../claim`：司机领单；订单版本号 + 领取令牌 + 订单/文物级占用检查，两辆车不能领取同一件文物。
- `POST .../adjust-entry-time` 与 `POST /api/exhibit-plan/{plan_id}/adjust-item-entry`：
  展览筹划用筛选结果按所选路线调整单件进场时间，并同步到 `exhibit_plan` 的 `单件进场安排`；
  `GET /api/exhibit-plan/{plan_id}/entry-schedule` 回读安排。
- `POST /api/transport-reassign/cases/{id}/actions` 支持中文动作名统一分派
  （发出新路线预约 / 补录旧站回执 / 库房确认签收与接续责任 / 重试续派 / 司机领单 /
  调整单件进场时间）；`POST /api/transport_record/{id}/actions` 对改派类动作同样分派到该领域
  （分段记录通过 `reassign_case_id` 关联案件）。

前端在「运输记录」页内嵌 `TransportReassignPanel.vue`（筛选、路线时段回查、六步流程、
领取冲突提示、三层溯源弹窗），在「展览筹划」页内嵌 `ExhibitEntryPanel.vue`（单件进场安排）。

## 约定

- 全部模块共享`frontend/src/views/WorkbenchView.vue|tsx`和一套资源路由。
- 各模块的校验和状态流转位于对应的服务文件中。
- 列表接口统一返回 `{ items, total, page, size }`，动作接口统一返回 `{ ok, message }`。
- 状态流转只允许在 `app/services` 里改，路由层不做业务判断。
