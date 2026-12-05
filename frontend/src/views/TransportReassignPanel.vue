<template>
  <section class="reassign-panel" data-testid="reassign-panel">
    <header class="rp-head">
      <div>
        <h3 class="rp-title">车次改派筛选 · 按剩余路段核对</h3>
        <p class="rp-desc">
          同一车次只核对一次：已签收路段自动归档，仅展开未结束的剩余路段；临时改道只影响青铜鼎下一程，
          同车甲骨文残片继续待办。
        </p>
      </div>
      <div class="rp-head-actions">
        <button class="btn" data-testid="reassign-refresh" type="button" :disabled="loading" @click="reload">
          {{ loading ? '加载中…' : '刷新筛选' }}
        </button>
        <button class="btn primary" data-testid="reassign-trace-top" type="button" @click="openTrace(1)">
          溯源：原邀约 / 当前请求 / 到展预约
        </button>
      </div>
    </header>

    <form class="rp-filter" @submit.prevent="reload">
      <label class="rp-field">
        <span>车次</span>
        <input v-model="form.tripNo" data-testid="reassign-filter-trip" placeholder="如 CC-20260916-01" />
      </label>
      <label class="rp-field">
        <span>藏品</span>
        <input v-model="form.artifact" data-testid="reassign-filter-artifact" placeholder="编号或名称" />
      </label>
      <label class="rp-check">
        <input v-model="form.needReschedule" type="checkbox" data-testid="reassign-filter-need" />
        <span>仅看需另约到展</span>
      </label>
      <label class="rp-check">
        <input v-model="form.affectedOnly" type="checkbox" data-testid="reassign-filter-affected" />
        <span>仅看改道影响件</span>
      </label>
      <button class="btn primary" data-testid="reassign-query" type="submit">应用筛选</button>
      <button class="btn ghost" type="button" @click="resetForm">重置</button>
    </form>

    <div v-if="filterDoc" class="rp-summary" data-testid="reassign-summary">
      <article class="rp-chip"><span>车次分组</span><strong>{{ filterDoc.summary.trip_group_count }}</strong></article>
      <article class="rp-chip warn"><span>改派候选</span><strong>{{ filterDoc.summary.reassign_candidate_count }}</strong></article>
      <article class="rp-chip danger"><span>需另约到展</span><strong data-testid="reassign-need-count">{{ filterDoc.summary.need_reschedule_count }}</strong></article>
      <article class="rp-chip"><span>同车继续待办</span><strong>{{ filterDoc.summary.continued_todo_count }}</strong></article>
      <article class="rp-chip ok"><span>已签收排除路段</span><strong>{{ filterDoc.summary.closed_segment_count }}</strong></article>
      <article class="rp-chip" :class="{ danger: filterDoc.summary.orphan_artifact_count > 0 }">
        <span>无后续去处展品</span><strong>{{ filterDoc.summary.orphan_artifact_count }}</strong>
      </article>
    </div>

    <p v-if="message" class="rp-message" :class="message.ok ? 'ok' : 'error'" data-testid="reassign-message">
      {{ message.text }}
    </p>
    <p v-if="errorText" class="rp-message error" data-testid="reassign-error">{{ errorText }}</p>

    <div v-if="loading && !filterDoc" class="rp-loading">改派筛选加载中…</div>

    <div v-for="group in filterDoc?.groups ?? []" :key="group.group_key" class="rp-group"
         :data-testid="`reassign-group-${group.trip_no}`">
      <div class="rp-group-head">
        <div>
          <h4>
            车次 <code data-testid="reassign-trip-no">{{ group.trip_no }}</code>
            <span class="rp-badge">{{ group.vehicle.plate }}</span>
            <span class="rp-badge">{{ group.vehicle.carrier }}</span>
            <span class="rp-badge">押运 {{ group.vehicle.escort }}</span>
          </h4>
          <p class="rp-sub">
            {{ group.exhibition.name }} · {{ group.exhibition.hall }} · {{ group.exhibition.booth }} ·
            策展人 {{ group.exhibition.curator }}
            <span class="rp-case-status" :data-status="group.case_status">{{ group.case_no }} · {{ group.case_status }}</span>
          </p>
          <p class="rp-notice" v-if="group.route_change.notice_no">
            改道通知 {{ group.route_change.notice_no }}（{{ group.route_change.notified_at }}）：
            {{ group.route_change.reason }}
          </p>
        </div>
        <button class="btn" type="button" :data-testid="`reassign-trace-${group.case_id}`"
                @click="openTrace(group.case_id)">查溯源</button>
      </div>

      <div v-for="item in group.items" :key="item.artifact_id" class="rp-item"
           :class="{ affected: item.affected_by_route_change, todo: item.continues_todo }"
           :data-testid="`reassign-item-${item.artifact_id}`">
        <div class="rp-item-head">
          <div class="rp-item-title">
            <strong data-testid="reassign-artifact-name">{{ item.artifact_name }}</strong>
            <code>{{ item.artifact_id }}</code>
            <span v-if="item.affected_by_route_change" class="rp-tag danger">改道影响 · 改派对象</span>
            <span v-else class="rp-tag">同车展品 · 未到达</span>
            <span class="rp-tag" :class="rescheduleTagClass(item)">{{ item.reschedule_state }}</span>
            <span v-if="item.entry_time_adjusted" class="rp-tag ok">单件进场已调整</span>
          </div>
          <p class="rp-reason">{{ item.reschedule_reason }}</p>
        </div>

        <div class="rp-custody" data-testid="reassign-custody">
          <span>当前保管：<strong>{{ item.current_custody.station_name || '—' }}</strong>（{{ item.current_custody.station_kind || '站点' }}）</span>
          <span v-if="item.current_custody.physically_received" class="rp-tag ok">站点已实际收下</span>
          <span v-if="item.current_custody.receipt_no" class="rp-tag"
                :class="item.current_custody.receipt_recorded ? 'ok' : 'warn'"
                :data-testid="`receipt-state-${item.artifact_id}`">
            回执 {{ item.current_custody.receipt_no }}：{{ item.current_custody.receipt_recorded ? '已补录可核对' : '迟到未补录' }}
          </span>
          <span v-if="item.current_custody.warehouse_verified" class="rp-tag ok">库房已确认接续责任</span>
        </div>

        <div class="rp-segments">
          <div class="rp-seg-col">
            <h5>已签收结束路段（{{ item.closed_segment_count }}，不计入待改派）</h5>
            <ul>
              <li v-for="seg in item.closed_segments" :key="seg.segment_id" class="rp-seg closed"
                  :data-testid="`closed-segment-${seg.segment_id}`">
                <div class="rp-seg-line">{{ seg.segment_id }} · {{ seg.name }}</div>
                <div class="rp-seg-meta">{{ seg.from_station.station_name }} → {{ seg.to_station.station_name }} ·
                  {{ seg.signed_at }} 签收（{{ seg.signer }}）</div>
              </li>
              <li v-if="!item.closed_segments.length" class="rp-seg-empty">无已签收路段</li>
            </ul>
          </div>
          <div class="rp-seg-col">
            <h5>剩余路段（{{ item.remaining_segment_count }}，按当前有效路线）</h5>
            <ul>
              <li v-for="seg in item.remaining_segments" :key="seg.segment_id" class="rp-seg open"
                  :data-testid="`remaining-segment-${seg.segment_id}`" :data-status="seg.status">
                <div class="rp-seg-line">{{ seg.segment_id }} · {{ seg.name }}
                  <span v-if="seg.affected_by_route_change" class="rp-tag danger">改道影响段</span>
                </div>
                <div class="rp-seg-meta">{{ seg.from_station.station_name }} → {{ seg.to_station.station_name }} ·
                  计划 {{ seg.planned_depart }} → {{ seg.planned_arrive }} · 状态 {{ seg.status }}</div>
                <div v-if="seg.note" class="rp-seg-note">{{ seg.note }}</div>
              </li>
              <li v-if="!item.remaining_segments.length" class="rp-seg-empty">当前路线无剩余路段</li>
            </ul>
          </div>
        </div>

        <div class="rp-routes">
          <h5>选择路线回查到达时段与对应藏品</h5>
          <div class="rp-route-list">
            <label v-for="route in item.route_options" :key="route.route_id" class="rp-route-option"
                   :class="{ active: selectedRoute[item.artifact_id] === route.route_id }"
                   :data-testid="`route-option-${route.route_id}`">
              <input type="radio" :name="`route-${item.artifact_id}`" :value="route.route_id"
                     :checked="selectedRoute[item.artifact_id] === route.route_id"
                     @change="selectRoute(item.artifact_id, route.route_id)" />
              <span>
                <strong>{{ route.route_name }}</strong>
                <small>
                  剩余 {{ route.remaining_segment_ids.length }} 段 ·
                  {{ route.arrival_slots[0]?.arrive_at || '—' }} 到展 ·
                  藏品 {{ route.arrival_slots[0]?.artifact_names.join('、') || item.artifact_name }}
                </small>
              </span>
            </label>
          </div>
          <div v-if="lookupLoading[item.artifact_id]" class="rp-lookup">路线时段回查中…</div>
          <div v-else-if="routeLookup[selectedRouteId(item)]" class="rp-lookup"
               data-testid="route-lookup">
            <table class="rp-slot-table">
              <thead>
                <tr><th>到达时段</th><th>进场时段</th><th>到达时间</th><th>对应藏品</th><th>站点配送能力</th></tr>
              </thead>
              <tbody>
                <tr v-for="slot in slotsFor(item)" :key="slot.slot_id" :data-testid="`arrival-slot-${slot.slot_id}`">
                  <td>{{ slot.window || '—' }}</td>
                  <td>{{ slot.entry_window || '—' }}</td>
                  <td>{{ slot.arrive_at || '—' }}</td>
                  <td>{{ slot.artifact_names.join('、') }}</td>
                  <td>
                    <span v-if="slot.capacity">
                      {{ slot.capacity.station_name }}：{{ slot.capacity.used ? `已占用（${slot.capacity.reserved_by}）` : `可用 ${slot.capacity.capacity_total} 次` }}
                    </span>
                    <span v-else>—</span>
                  </td>
                </tr>
              </tbody>
            </table>
          </div>
        </div>

        <div v-if="item.affected_by_route_change" class="rp-actions" data-testid="reassign-actions">
          <button class="btn primary" type="button" data-testid="reassign-action-issue"
                  :disabled="busyKey === `${item.case_id}:issue`"
                  @click="act(item.case_id, 'issue', () => reassignApi.issueNewAppointment(item.case_id, {
                    route_id: selectedRoute[item.artifact_id] || 'R-REROUTE-NEW', actor: '高教授',
                  }))">
            ① 发出新路线预约（中断旧单领取）
          </button>
          <button class="btn" type="button" data-testid="reassign-action-backfill"
                  :disabled="busyKey === `${item.case_id}:backfill`"
                  @click="act(item.case_id, 'backfill', () => reassignApi.backfillReceipt(item.case_id, { actor: '旧中继站 吴建国' }))">
            ② 补录旧站迟到回执
          </button>
          <button class="btn" type="button" data-testid="reassign-action-warehouse"
                  :disabled="busyKey === `${item.case_id}:warehouse`"
                  @click="act(item.case_id, 'warehouse', () => reassignApi.warehouseConfirm(item.case_id, { actor: '库房保管员 孙德海' }))">
            ③ 库房确认签收与接续责任
          </button>
          <button class="btn primary" type="button" data-testid="reassign-action-retry"
                  :disabled="busyKey === `${item.case_id}:retry`"
                  @click="act(item.case_id, 'retry', () => reassignApi.retryDispatch(item.case_id, { actor: '调度员 宋涛' }))">
            ④ 凭签收重试续派
          </button>
          <span class="rp-claim-form">
            <input v-model="claimDriver" data-testid="claim-driver" placeholder="领取司机" />
            <input v-model="claimPlate" data-testid="claim-plate" placeholder="领取车辆车牌" />
            <button class="btn" type="button" data-testid="reassign-action-claim"
                    :disabled="busyKey === `${item.case_id}:claim`"
                    @click="claimOrder(item)">
              ⑤ 司机领单（冲突防护）
            </button>
          </span>
          <button class="btn" type="button" data-testid="reassign-action-adjust"
                  :disabled="busyKey === `${item.case_id}:adjust`"
                  @click="adjustEntry(item)">
            ⑥ 按所选路线调整单件进场时间
          </button>
        </div>

        <div v-if="item.pickup" class="rp-pickup" data-testid="reassign-pickup">
          <template v-if="item.pickup.claim">
            领取锁定：{{ item.pickup.claim.driver_name }}（{{ item.pickup.claim.vehicle_plate }}）于
            {{ item.pickup.claim.claimed_at }} 领取订单 {{ item.pickup.order_id }}；其他车辆不可重复领取。
          </template>
          <template v-else-if="item.pickup.pickup_interrupted">
            旧订单 {{ item.pickup.order_id }} 司机端领取已中断（新路线预约已发出）。
          </template>
          <template v-else>
            订单 {{ item.pickup.order_id }} 状态「{{ item.pickup.order_status }}」，司机尚未领单。
          </template>
        </div>
      </div>
    </div>

    <div v-if="!loading && !filterDoc?.groups.length" class="rp-empty">当前筛选条件下没有车次改派结果。</div>

    <!-- 溯源弹窗 -->
    <div v-if="traceVisible" class="modal-backdrop" data-testid="reassign-trace-modal" @click.self="closeTrace">
      <div class="modal rp-trace-modal">
        <div class="rp-trace-head">
          <h3>改派溯源 · {{ trace?.case_no ?? `案件 ${traceCaseId}` }} · {{ trace?.artifact_id ?? 'ARTI-0001' }}</h3>
          <button class="btn ghost" type="button" data-testid="reassign-trace-close" @click="closeTrace">关闭</button>
        </div>
        <div v-if="traceLoading" class="rp-loading">溯源信息加载中…</div>
        <template v-else-if="trace">
          <section class="rp-trace-layer">
            <h4>原邀约（策展依据）</h4>
            <div v-for="a in trace.original_invitation" :key="a.appointment_id" class="rp-trace-card">
              <strong>{{ a.title }}</strong>
              <p>{{ a.issued_by }} 于 {{ a.issued_at }} 发出 · 来源 {{ a.source_ref }} · 时段 {{ a.window }}</p>
            </div>
          </section>
          <section class="rp-trace-layer">
            <h4>策展已发出的下一程 / 进场预约（来源可查）</h4>
            <div v-for="a in trace.layers.curator_issued_appointments" :key="a.appointment_id" class="rp-trace-card">
              <strong>{{ a.title }}</strong>
              <p>{{ a.status }} · {{ a.issued_by }} {{ a.issued_at }} · 引用原邀约 {{ a.source_ref }}
                · 时段 {{ a.window }}<span v-if="a.interrupted"> · 领取已中断</span></p>
            </div>
          </section>
          <section class="rp-trace-layer">
            <h4>当前请求（改派单与时间线）</h4>
            <div class="rp-trace-card">
              <p>单号 {{ trace.current_request.request_no }} · 状态 {{ trace.current_request.status }}
                · 通知 {{ trace.current_request.route_change?.notice_no }}</p>
              <ol class="rp-timeline">
                <li v-for="(e, idx) in trace.current_request.timeline" :key="idx">
                  <time>{{ e.at }}</time><b>{{ e.actor }} · {{ e.action }}</b><span>{{ e.detail }}</span>
                </li>
              </ol>
            </div>
          </section>
          <section class="rp-trace-layer">
            <h4>实际到展的预约</h4>
            <div v-if="trace.actual_arrival_appointment.length">
              <div v-for="a in trace.actual_arrival_appointment" :key="a.appointment_id" class="rp-trace-card ok">
                <strong>{{ a.title }}</strong>
                <p>订单 {{ a.order_id }} · 到展 {{ a.arrive_at }} · 进场 {{ a.entry_window }} · {{ a.status }}</p>
              </div>
            </div>
            <p v-else class="rp-seg-empty">尚未生成实际到展预约（补录回执并重试续派后生成）。</p>
          </section>
          <section class="rp-trace-layer">
            <h4>回执核对与领取</h4>
            <div v-for="r in trace.receipts" :key="String(r.receipt_id)" class="rp-trace-card">
              <p>回执 {{ r.receipt_no }} · 实际签收 {{ r.actual_signed_at }}（{{ r.signer }}）·
                补录 {{ r.recorded ? r.backfilled_at : '未补录' }} ·
                库房确认 {{ r.warehouse_verified ? r.warehouse_confirmed_at : '未确认' }}</p>
            </div>
            <div v-for="c in trace.claims" :key="c.order_id" class="rp-trace-card">
              <p>领取：{{ c.claim.driver_name }} / {{ c.claim.vehicle_plate }} 于 {{ c.claim.claimed_at }} 领取订单 {{ c.order_id }}</p>
            </div>
            <p class="rp-integrity" :class="{ error: !trace.integrity.destination_ready }">
              完整性检查：{{ trace.integrity.destination_ready ? '全部改派展品均有后续去处' : `存在无去处展品：${trace.integrity.orphan_artifacts.join('、')}` }}
            </p>
          </section>
        </template>
      </div>
    </div>
  </section>
</template>

<script setup lang="ts">
import { onMounted, reactive, ref } from 'vue'

import {
  reassignApi,
  type ActionResponse,
  type ArrivalSlot,
  type ArtifactItem,
  type ReassignFilter,
  type RouteArrivalResponse,
  type TraceResponse,
} from '@/api/reassign'

const loading = ref(false)
const errorText = ref('')
const filterDoc = ref<ReassignFilter | null>(null)
const message = ref<{ ok: boolean; text: string } | null>(null)
const busyKey = ref('')

const form = reactive({ tripNo: '', artifact: '', needReschedule: false, affectedOnly: false })
const selectedRoute = reactive<Record<string, string>>({})
const routeLookup = reactive<Record<string, RouteArrivalResponse>>({})
const lookupLoading = reactive<Record<string, boolean>>({})

const claimDriver = ref('陈启航')
const claimPlate = ref('浙A·D8266')

const trace = ref<TraceResponse | null>(null)
const traceVisible = ref(false)
const traceCaseId = ref(1)
const traceLoading = ref(false)

function rescheduleTagClass(item: ArtifactItem): string {
  if (item.reschedule_state === '待另约到展时间') return 'danger'
  if (item.reschedule_state === '已另约到展') return 'ok'
  return ''
}

function selectedRouteId(item: ArtifactItem): string {
  return selectedRoute[item.artifact_id] || ''
}

function slotsFor(item: ArtifactItem): ArrivalSlot[] {
  const rid = selectedRouteId(item)
  return routeLookup[rid]?.route.arrival_slots ?? []
}

async function reload() {
  loading.value = true
  errorText.value = ''
  try {
    filterDoc.value = await reassignApi.filter({
      trip_no: form.tripNo || undefined,
      artifact: form.artifact || undefined,
      need_reschedule: form.needReschedule ? true : undefined,
      affected_only: form.affectedOnly,
    })
    // 为每个展品初始化默认路线并回查时段
    for (const group of filterDoc.value.groups) {
      for (const item of group.items) {
        if (!selectedRoute[item.artifact_id]) {
          const preferred =
            item.route_options.find((r) => r.route_id === 'R-REROUTE-NEW')
            ?? item.route_options.find((r) => r.kind !== 'original')
            ?? item.route_options[0]
          if (preferred) selectedRoute[item.artifact_id] = preferred.route_id
        }
        await loadRoute(item.artifact_id, selectedRoute[item.artifact_id])
      }
    }
  } catch (error) {
    errorText.value = error instanceof Error ? error.message : '改派筛选读取失败'
  } finally {
    loading.value = false
  }
}

function resetForm() {
  form.tripNo = ''
  form.artifact = ''
  form.needReschedule = false
  form.affectedOnly = false
  void reload()
}

async function selectRoute(artifactId: string, routeId: string) {
  selectedRoute[artifactId] = routeId
  await loadRoute(artifactId, routeId)
}

async function loadRoute(artifactId: string, routeId: string) {
  if (!routeId) return
  lookupLoading[artifactId] = true
  try {
    routeLookup[routeId] = await reassignApi.routeArrival(routeId)
  } catch (error) {
    message.value = { ok: false, text: `路线时段回查失败：${error instanceof Error ? error.message : error}` }
  } finally {
    lookupLoading[artifactId] = false
  }
}

async function runAction(
  caseId: number,
  key: string,
  call: () => Promise<ActionResponse>,
) {
  busyKey.value = `${caseId}:${key}`
  errorText.value = ''
  try {
    const result = await call()
    message.value = { ok: result.ok !== false, text: result.message || '操作完成' }
    await reload()
    if (traceVisible.value && traceCaseId.value === caseId) await loadTrace(caseId)
  } catch (error) {
    message.value = { ok: false, text: error instanceof Error ? error.message : '操作失败' }
  } finally {
    busyKey.value = ''
  }
}

function act(caseId: number, key: string, call: () => Promise<ActionResponse>) {
  void runAction(caseId, key, call)
}

function claimOrder(item: ArtifactItem) {
  if (!claimDriver.value.trim() || !claimPlate.value.trim()) {
    message.value = { ok: false, text: '请填写领取司机与车辆车牌后再领单' }
    return
  }
  void runAction(item.case_id, 'claim', () =>
    reassignApi.claim(item.case_id, {
      driver_name: claimDriver.value.trim(),
      vehicle_plate: claimPlate.value.trim(),
    }),
  )
}

function adjustEntry(item: ArtifactItem) {
  const routeId = selectedRoute[item.artifact_id]
  const lookup = routeLookup[routeId]
  const slotId = lookup?.route.arrival_slots[0]?.slot_id
  void runAction(item.case_id, 'adjust', () =>
    reassignApi.adjustEntryTime(item.case_id, {
      route_id: routeId,
      slot_id: slotId,
      actor: '高教授',
      reason: '展览筹划用改派筛选结果调整单件进场时间',
    }),
  )
}

function openTrace(caseId: number) {
  traceCaseId.value = caseId
  traceVisible.value = true
  void loadTrace(caseId)
}

function closeTrace() {
  traceVisible.value = false
}

async function loadTrace(caseId: number) {
  traceLoading.value = true
  try {
    trace.value = await reassignApi.trace(caseId)
  } catch (error) {
    message.value = { ok: false, text: `溯源读取失败：${error instanceof Error ? error.message : error}` }
    trace.value = null
  } finally {
    traceLoading.value = false
  }
}

onMounted(reload)
</script>

<style scoped>
.reassign-panel {
  background: #fff;
  border: 1px solid var(--border);
  border-radius: 10px;
  padding: 14px 16px;
  margin: 12px 0 18px;
}
.rp-head { display: flex; justify-content: space-between; align-items: flex-start; gap: 12px; flex-wrap: wrap; }
.rp-title { margin: 0; font-size: 16px; }
.rp-desc { margin: 4px 0 0; color: var(--muted); font-size: 12.5px; line-height: 1.6; max-width: 820px; }
.rp-head-actions { display: flex; gap: 8px; flex-wrap: wrap; }
.rp-filter { display: flex; flex-wrap: wrap; gap: 10px; align-items: flex-end; margin: 12px 0; }
.rp-field { display: flex; flex-direction: column; gap: 4px; font-size: 12px; color: var(--muted); }
.rp-field input { border: 1px solid var(--border); border-radius: 6px; padding: 6px 9px; min-width: 190px; font-size: 13px; }
.rp-check { display: flex; align-items: center; gap: 6px; font-size: 13px; color: #334155; padding-bottom: 7px; }
.rp-summary { display: flex; gap: 10px; flex-wrap: wrap; margin-bottom: 10px; }
.rp-chip { flex: 1; min-width: 110px; background: #f8fafc; border: 1px solid var(--border); border-radius: 8px; padding: 8px 12px; }
.rp-chip span { display: block; font-size: 12px; color: var(--muted); }
.rp-chip strong { font-size: 20px; }
.rp-chip.warn { border-color: #f0c36d; background: #fff8ec; }
.rp-chip.danger { border-color: #f0a3a3; background: #fef3f2; }
.rp-chip.ok { border-color: #9bd3ae; background: #f0fbf4; }
.rp-message { border-radius: 6px; padding: 8px 12px; font-size: 13px; margin: 8px 0; }
.rp-message.ok { background: #ecfdf3; color: #067647; border: 1px solid #abefc6; }
.rp-message.error { background: #fef3f2; color: #b42318; border: 1px solid #fecdca; }
.rp-loading, .rp-empty { color: var(--muted); font-size: 13px; padding: 12px 0; }
.rp-group { border: 1px solid var(--border); border-radius: 10px; padding: 12px 14px; margin-bottom: 14px; background: #fcfdff; }
.rp-group-head { display: flex; justify-content: space-between; gap: 10px; align-items: flex-start; }
.rp-group-head h4 { margin: 0 0 4px; font-size: 15px; display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
.rp-sub { margin: 2px 0; font-size: 12.5px; color: var(--muted); }
.rp-notice { margin: 4px 0 0; font-size: 12.5px; color: #92400e; background: #fffbeb; border: 1px solid #fde68a; border-radius: 6px; padding: 6px 10px; }
.rp-case-status { margin-left: 8px; padding: 1px 8px; border-radius: 999px; background: #eef2ff; color: #4338ca; font-size: 12px; }
.rp-item { border-top: 1px dashed var(--border); padding: 12px 0; }
.rp-item.affected { border-left: 3px solid #d92d20; padding-left: 12px; }
.rp-item.todo { border-left: 3px solid #1f6feb; padding-left: 12px; }
.rp-item-head { margin-bottom: 8px; }
.rp-item-title { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; font-size: 14px; }
.rp-item-title code { color: var(--muted); font-size: 12px; }
.rp-reason { margin: 4px 0 0; font-size: 12.5px; color: var(--muted); }
.rp-badge, .rp-tag { display: inline-block; font-size: 12px; padding: 1px 8px; border-radius: 999px; background: #eef2f7; color: #334155; border: 1px solid var(--border); }
.rp-tag.danger { background: #fef3f2; color: #b42318; border-color: #fecdca; }
.rp-tag.warn { background: #fff8ec; color: #b54708; border-color: #fde68a; }
.rp-tag.ok { background: #ecfdf3; color: #067647; border-color: #abefc6; }
.rp-custody { display: flex; gap: 8px; flex-wrap: wrap; align-items: center; font-size: 12.5px; background: #f8fafc; border: 1px solid var(--border); border-radius: 6px; padding: 7px 10px; margin-bottom: 10px; }
.rp-segments { display: grid; grid-template-columns: 1fr 1fr; gap: 12px; margin-bottom: 10px; }
@media (max-width: 980px) { .rp-segments { grid-template-columns: 1fr; } }
.rp-seg-col h5, .rp-routes h5 { margin: 0 0 6px; font-size: 13px; color: #334155; }
.rp-seg-col ul { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; gap: 6px; }
.rp-seg { border-radius: 6px; padding: 7px 10px; font-size: 12.5px; border: 1px solid var(--border); }
.rp-seg.closed { background: #f0fbf4; border-color: #abefc6; }
.rp-seg.open { background: #fff; }
.rp-seg.open[data-status='待改派'] { border-color: #fecdca; background: #fff7f6; }
.rp-seg-line { font-weight: 600; display: flex; gap: 6px; align-items: center; flex-wrap: wrap; }
.rp-seg-meta { color: var(--muted); margin-top: 2px; }
.rp-seg-note { color: #92400e; margin-top: 2px; }
.rp-seg-empty { color: var(--muted); font-size: 12.5px; padding: 4px 0; }
.rp-routes { margin-bottom: 10px; }
.rp-route-list { display: flex; flex-direction: column; gap: 6px; }
.rp-route-option { display: flex; gap: 8px; align-items: flex-start; border: 1px solid var(--border); border-radius: 6px; padding: 7px 10px; cursor: pointer; background: #fff; }
.rp-route-option.active { border-color: var(--brand); background: #f0f6ff; }
.rp-route-option strong { font-size: 13px; display: block; }
.rp-route-option small { color: var(--muted); font-size: 12px; }
.rp-lookup { margin-top: 8px; }
.rp-slot-table { width: 100%; border-collapse: collapse; font-size: 12.5px; }
.rp-slot-table th, .rp-slot-table td { border: 1px solid var(--border); padding: 6px 8px; text-align: left; }
.rp-slot-table th { background: #f1f5f9; }
.rp-actions { display: flex; flex-wrap: wrap; gap: 8px; align-items: center; padding: 10px; background: #f8fafc; border-radius: 8px; border: 1px dashed var(--border); }
.rp-claim-form { display: inline-flex; gap: 6px; align-items: center; }
.rp-claim-form input { border: 1px solid var(--border); border-radius: 6px; padding: 6px 9px; font-size: 13px; width: 120px; }
.rp-pickup { margin-top: 8px; font-size: 12.5px; color: #334155; background: #eef2ff; border-radius: 6px; padding: 7px 10px; }
.rp-trace-modal { width: min(860px, 100%); }
.rp-trace-head { display: flex; justify-content: space-between; align-items: center; margin-bottom: 10px; }
.rp-trace-head h3 { margin: 0; font-size: 16px; }
.rp-trace-layer { margin-bottom: 14px; }
.rp-trace-layer h4 { margin: 0 0 6px; font-size: 13.5px; color: #1e3a8a; }
.rp-trace-card { border: 1px solid var(--border); border-radius: 6px; padding: 8px 10px; margin-bottom: 6px; font-size: 12.5px; background: #fff; }
.rp-trace-card.ok { border-color: #abefc6; background: #f0fbf4; }
.rp-trace-card p { margin: 4px 0 0; color: #334155; }
.rp-timeline { list-style: none; margin: 6px 0 0; padding: 0; display: flex; flex-direction: column; gap: 4px; }
.rp-timeline li { display: grid; grid-template-columns: 130px 170px 1fr; gap: 8px; font-size: 12.5px; padding: 4px 0; border-bottom: 1px dotted var(--border); }
.rp-timeline time { color: var(--muted); }
.rp-integrity { font-size: 12.5px; color: #067647; margin: 6px 0 0; }
.rp-integrity.error { color: #b42318; }
</style>
