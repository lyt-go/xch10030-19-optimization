<template>
  <section class="entry-panel" data-testid="exhibit-entry-panel">
    <header class="ep-head">
      <div>
        <h3>展览筹划 · 单件进场时间（取自运输改派筛选）</h3>
        <p class="ep-desc">
          依据车次改派筛选结果，按策展人选择的路线回查到达时段，仅调整单个藏品的进场时间；
          原邀约、当前改派请求与实际到展预约保持可溯源。
        </p>
      </div>
      <div class="ep-head-actions">
        <label class="ep-plan">
          展览项目ID
          <input v-model.number="planId" type="number" min="1" data-testid="entry-plan-id" />
        </label>
        <button class="btn" type="button" data-testid="entry-reload" :disabled="loading" @click="load">
          {{ loading ? '读取中…' : '读取进场安排' }}
        </button>
        <RouterLink class="btn" to="/transport_record" data-testid="entry-goto-transport">
          前往运输改派筛选
        </RouterLink>
      </div>
    </header>

    <p v-if="message" class="ep-message" :class="message.ok ? 'ok' : 'error'" data-testid="entry-message">
      {{ message.text }}
    </p>

    <div v-if="schedule" class="ep-body">
      <div class="ep-meta">
        <strong>{{ schedule.exhibit_name || `展览项目 ${schedule.plan_id}` }}</strong>
        <span>{{ schedule.hall }}</span>
        <span>策展人 {{ schedule.curator }}</span>
        <span v-if="schedule.filter_summary" class="ep-badges">
          <em>需另约到展 {{ schedule.filter_summary.need_reschedule_count }}</em>
          <em>同车待办 {{ schedule.filter_summary.continued_todo_count }}</em>
          <em>无孤儿 {{ schedule.filter_summary.orphan_artifact_count === 0 ? '是' : '否' }}</em>
        </span>
      </div>

      <div class="ep-cards" data-testid="entry-arrangements">
        <article v-for="(arr, aid) in schedule.arrangements" :key="aid" class="ep-card"
                 :data-testid="`entry-arr-${aid}`">
          <h4>{{ arr.artifact_name || aid }} <code>{{ aid }}</code></h4>
          <p>进场时段：<strong data-testid="entry-window">{{ arr.entry_window || '—' }}</strong></p>
          <p>到展时间：{{ arr.arrival_time || '—' }}</p>
          <p>所选路线：{{ arr.route_name || arr.route_id || '—' }}（时段 {{ arr.slot_id || '—' }}）</p>
          <p class="ep-muted">调整单 {{ arr.adjustment_id }} · {{ arr.updated_by }} · {{ arr.updated_at }}</p>
        </article>
        <article v-if="!Object.keys(schedule.arrangements).length" class="ep-card ep-empty">
          尚未同步单件进场安排；可使用下方按钮按改派筛选推荐路线调整青铜鼎进场时间。
        </article>
      </div>

      <div class="ep-actions">
        <button class="btn primary" type="button" data-testid="entry-adjust-ding"
                :disabled="saving" @click="adjustDing">
          {{ saving ? '同步中…' : '按改派推荐路线（旧站→新站→A展厅，09-19 上午）调整青铜鼎单件进场' }}
        </button>
      </div>

      <div v-if="schedule.reassign_adjustments.length" class="ep-history">
        <h5>单件进场调整记录</h5>
        <ul>
          <li v-for="adj in schedule.reassign_adjustments" :key="adj.id">
            {{ adj.requested_at }} · {{ adj.actor }} · {{ adj.artifact_name }}：
            {{ adj.old_entry_window || '原时段' }} → <strong>{{ adj.new_entry_window }}</strong>
            （路线 {{ adj.route_id || '—' }}，{{ adj.id }}）
          </li>
        </ul>
      </div>
    </div>
    <div v-else-if="loading" class="ep-loading">进场安排加载中…</div>
  </section>
</template>

<script setup lang="ts">
import { onMounted, ref } from 'vue'

import { reassignApi, type EntrySchedule } from '@/api/reassign'

const planId = ref(1)
const loading = ref(false)
const saving = ref(false)
const schedule = ref<EntrySchedule | null>(null)
const message = ref<{ ok: boolean; text: string } | null>(null)

async function load() {
  loading.value = true
  message.value = null
  try {
    schedule.value = await reassignApi.entrySchedule(planId.value)
  } catch (error) {
    message.value = { ok: false, text: error instanceof Error ? error.message : '进场安排读取失败' }
  } finally {
    loading.value = false
  }
}

async function adjustDing() {
  saving.value = true
  message.value = null
  try {
    const result = await reassignApi.exhibitAdjustEntry(planId.value, {
      route_id: 'R-REROUTE-NEW',
      slot_id: 'SLOT-NEW-DING-HALL',
      actor: '高教授',
      reason: '展览筹划用改派筛选结果调整单件进场时间',
    })
    message.value = { ok: result.ok !== false, text: result.message || '单件进场时间已调整' }
    await load()
  } catch (error) {
    message.value = { ok: false, text: error instanceof Error ? error.message : '调整失败' }
  } finally {
    saving.value = false
  }
}

onMounted(load)
</script>

<style scoped>
.entry-panel {
  background: #fff;
  border: 1px solid var(--border);
  border-radius: 10px;
  padding: 14px 16px;
  margin: 12px 0 18px;
}
.ep-head { display: flex; justify-content: space-between; align-items: flex-start; gap: 12px; flex-wrap: wrap; }
.ep-head h3 { margin: 0; font-size: 16px; }
.ep-desc { margin: 4px 0 0; color: var(--muted); font-size: 12.5px; line-height: 1.6; max-width: 760px; }
.ep-head-actions { display: flex; gap: 8px; align-items: flex-end; flex-wrap: wrap; }
.ep-plan { display: flex; flex-direction: column; gap: 4px; font-size: 12px; color: var(--muted); }
.ep-plan input { width: 90px; border: 1px solid var(--border); border-radius: 6px; padding: 6px 9px; font-size: 13px; }
.ep-head-actions .btn { text-decoration: none; display: inline-flex; align-items: center; }
.ep-message { border-radius: 6px; padding: 8px 12px; font-size: 13px; margin: 10px 0; }
.ep-message.ok { background: #ecfdf3; color: #067647; border: 1px solid #abefc6; }
.ep-message.error { background: #fef3f2; color: #b42318; border: 1px solid #fecdca; }
.ep-meta { display: flex; gap: 12px; align-items: center; flex-wrap: wrap; font-size: 13px; margin-bottom: 10px; }
.ep-badges { display: inline-flex; gap: 6px; flex-wrap: wrap; }
.ep-badges em { font-style: normal; font-size: 12px; background: #eef2ff; color: #4338ca; border-radius: 999px; padding: 1px 9px; }
.ep-cards { display: grid; grid-template-columns: repeat(auto-fill, minmax(280px, 1fr)); gap: 10px; }
.ep-card { border: 1px solid var(--border); border-radius: 8px; padding: 10px 12px; background: #fcfdff; font-size: 13px; }
.ep-card h4 { margin: 0 0 6px; font-size: 14px; }
.ep-card code { color: var(--muted); font-size: 12px; font-weight: 400; }
.ep-card p { margin: 3px 0; }
.ep-muted { color: var(--muted); font-size: 12px; }
.ep-empty { color: var(--muted); }
.ep-actions { margin: 12px 0; }
.ep-history h5 { margin: 0 0 6px; font-size: 13px; }
.ep-history ul { margin: 0; padding-left: 18px; display: flex; flex-direction: column; gap: 4px; font-size: 12.5px; color: #334155; }
.ep-loading { color: var(--muted); font-size: 13px; padding: 12px 0; }
</style>
