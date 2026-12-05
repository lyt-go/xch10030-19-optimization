/** 运输车次改派筛选与改派闭环接口封装。 */
import { request } from './client'

export interface StationBrief {
  station_id: string
  station_name: string
  station_kind?: string
  capacity_total?: number
  slot_id?: string
  used?: boolean
  reserved_by?: string | null
  slot_window?: string
}

export interface SegmentBrief {
  segment_id: string
  seq?: number
  name: string
  artifact_id: string
  trip_no?: string
  from_station: { station_id?: string; station_name?: string }
  to_station: { station_id?: string; station_name?: string }
  mode?: string
  planned_depart?: string
  planned_arrive?: string
  status: string
  closed: boolean
  signed_at?: string | null
  signer?: string | null
  receipt_id?: string | null
  receipt_recorded?: boolean
  affected_by_route_change?: boolean
  hall_slot_id?: string
  route_id?: string
  note?: string
}

export interface ArrivalSlot {
  slot_id: string
  segment_id?: string
  arrive_at?: string
  window?: string
  entry_window?: string
  station_id?: string
  artifact_ids: string[]
  artifact_names: string[]
  capacity?: StationBrief | null
}

export interface RouteOption {
  route_id: string
  route_name: string
  kind: string
  artifact_id?: string
  selectable: boolean
  segment_ids: string[]
  closed_segment_ids: string[]
  remaining_segment_ids: string[]
  arrival_slots: ArrivalSlot[]
}

export interface AppointmentBrief {
  appointment_id: string
  id?: string
  kind: string
  title: string
  source_type?: string
  source_ref?: string
  issued_by?: string
  issued_at?: string
  window?: string
  entry_window?: string
  arrive_at?: string
  status: string
  route_id?: string
  interrupted?: boolean
}

export interface ClaimInfo {
  claim_id?: string
  order_id: string
  artifact_id: string
  driver_name: string
  vehicle_plate: string
  driver_phone?: string
  claimed_at: string
  claim_token?: string
}

export interface PickupState {
  order_id: string
  order_status: string
  pickup_interrupted: boolean
  claim_version: number
  claimed: boolean
  claim: ClaimInfo | null
}

export interface CustodyInfo {
  station_id?: string
  station_name?: string
  station_kind?: string
  physically_received: boolean
  receipt_no?: string
  actual_signed_at?: string
  signer?: string
  receipt_recorded: boolean
  warehouse_verified: boolean
  receipt_verifiable: boolean
}

export interface EntryAdjustment {
  id: string
  artifact_id: string
  artifact_name?: string
  route_id?: string | null
  route_name?: string | null
  slot_id?: string | null
  old_entry_window?: string | null
  new_entry_window?: string
  new_arrival_time?: string
  actor?: string
  reason?: string
  requested_at?: string
}

export interface ArtifactItem {
  artifact_id: string
  artifact_name: string
  affected_by_route_change: boolean
  case_id: number
  case_no: string
  case_status: string
  trip_no: string
  closed_segments: SegmentBrief[]
  closed_segment_count: number
  remaining_segments: SegmentBrief[]
  remaining_segment_count: number
  affected_pending_segment_ids: string[]
  all_pending_segment_ids: string[]
  effective_route_id?: string
  route_options: RouteOption[]
  current_custody: CustodyInfo
  appointments: AppointmentBrief[]
  pickup: PickupState | null
  need_separate_arrival_appointment: boolean
  reschedule_state: string
  reschedule_reason: string
  continues_todo: boolean
  todo_reason?: string | null
  entry_adjustments: EntryAdjustment[]
  entry_time_adjusted: boolean
  destination_ready: boolean
}

export interface ReassignGroup {
  trip_no: string
  case_id: number
  case_no: string
  case_status: string
  group_key: string
  verification_hint: string
  vehicle: { plate?: string; vehicle_type?: string; carrier?: string; escort?: string }
  exhibition: {
    plan_id?: number
    name?: string
    hall?: string
    booth?: string
    curator?: string
    original_entry_window?: string
    original_arrival_time?: string
  }
  route_change: {
    notice_no?: string
    reason?: string
    notified_at?: string
    affected_artifact_ids?: string[]
    affected_segment_ids?: string[]
  }
  stations: Array<{
    station_id: string
    station_name: string
    kind: string
    compliant: boolean
    hall_delivery_capacity: number
    hall_slots: Array<{ slot_id: string; window: string; used: boolean; reserved_by?: string | null }>
  }>
  items: ArtifactItem[]
}

export interface ReassignFilter {
  ok: boolean
  generated_at: string
  summary: {
    trip_group_count: number
    case_count: number
    reassign_candidate_count: number
    need_reschedule_count: number
    continued_todo_count: number
    closed_segment_count: number
    orphan_artifact_count: number
  }
  groups: ReassignGroup[]
  results: ArtifactItem[]
}

export interface RouteArrivalResponse {
  ok: boolean
  case_id: number
  case_no: string
  trip_no: string
  route: RouteOption
  lookup_note: string
}

export interface TraceLayer {
  id?: string
  appointment_id?: string
  kind: string
  title: string
  source_type?: string
  source_ref?: string
  issued_by?: string
  issued_at?: string
  window?: string
  entry_window?: string
  arrive_at?: string
  route_id?: string
  order_id?: string
  status?: string
  interrupted?: boolean
}

export interface TraceCurrentRequest {
  request_no: string
  request_type: string
  status: string
  title: string
  route_change: ReassignGroup['route_change']
  timeline: Array<{ at: string; actor: string; action: string; detail: string }>
}

export interface TraceResponse {
  ok: boolean
  case_id: number
  case_no: string
  artifact_id: string
  curator?: string
  layers: {
    original_invitation: TraceLayer[]
    curator_issued_appointments: TraceLayer[]
    current_request: TraceCurrentRequest
    actual_arrival_appointment: TraceLayer[]
  }
  original_invitation: TraceLayer[]
  current_request: TraceCurrentRequest
  actual_arrival_appointment: TraceLayer[]
  appointment_source_chain: TraceLayer[]
  receipts: Array<Record<string, unknown>>
  claims: Array<{ order_id: string; artifact_id: string; claim: ClaimInfo; status: string }>
  integrity: { orphan_artifacts: string[]; destination_ready: boolean }
}

export interface ActionResponse {
  ok: boolean
  message: string
  conflict?: boolean
  interrupted?: boolean
  idempotent?: boolean
  [key: string]: unknown
}

export interface EntrySchedule {
  ok: boolean
  plan_id: number
  exhibit_name?: string
  hall?: string
  curator?: string
  arrangements: Record<string, {
    artifact_id: string
    artifact_name?: string
    entry_window?: string
    arrival_time?: string
    delivery_window?: string
    route_id?: string
    route_name?: string
    slot_id?: string
    adjustment_id?: string
    updated_at?: string
    updated_by?: string
    hall?: string
    booth?: string
  }>
  reassign_adjustments: EntryAdjustment[]
  filter_summary?: ReassignFilter['summary'] | null
}

function buildQuery(params: Record<string, string | boolean | undefined>): string {
  const query = new URLSearchParams()
  for (const [key, value] of Object.entries(params)) {
    if (value !== undefined && value !== '') query.set(key, String(value))
  }
  const text = query.toString()
  return text ? `?${text}` : ''
}

async function getJson<T>(path: string): Promise<T> {
  const response = await request(path)
  if (!response.ok) {
    let detail = `接口返回 ${response.status}`
    try {
      const data = await response.json() as { message?: string }
      if (data?.message) detail = data.message
    } catch {
      /* 忽略非 JSON 错误体 */
    }
    throw new Error(detail)
  }
  return (await response.json()) as T
}

async function postJson<T = ActionResponse>(path: string, body: Record<string, unknown> = {}): Promise<T> {
  const response = await request(path, { method: 'POST', body: JSON.stringify(body) })
  const data = (await response.json().catch(() => ({}))) as T & { message?: string }
  if (!response.ok) {
    throw new Error(data?.message ?? `接口返回 ${response.status}`)
  }
  return data
}

export const reassignApi = {
  filter(params: Record<string, string | boolean | undefined> = {}): Promise<ReassignFilter> {
    return getJson<ReassignFilter>(`/api/transport-reassign/filter${buildQuery(params)}`)
  },
  routeArrival(routeId: string): Promise<RouteArrivalResponse> {
    return getJson<RouteArrivalResponse>(
      `/api/transport-reassign/routes/${encodeURIComponent(routeId)}/arrival-slots`,
    )
  },
  trace(caseId: number, artifactId?: string): Promise<TraceResponse> {
    return getJson<TraceResponse>(
      `/api/transport-reassign/cases/${caseId}/trace${buildQuery({ artifact_id: artifactId })}`,
    )
  },
  issueNewAppointment(caseId: number, body: Record<string, unknown>): Promise<ActionResponse> {
    return postJson(`/api/transport-reassign/cases/${caseId}/issue-new-appointment`, body)
  },
  backfillReceipt(caseId: number, body: Record<string, unknown> = {}): Promise<ActionResponse> {
    return postJson(`/api/transport-reassign/cases/${caseId}/backfill-receipt`, body)
  },
  warehouseConfirm(caseId: number, body: Record<string, unknown> = {}): Promise<ActionResponse> {
    return postJson(`/api/transport-reassign/cases/${caseId}/warehouse-confirm`, body)
  },
  retryDispatch(caseId: number, body: Record<string, unknown> = {}): Promise<ActionResponse> {
    return postJson(`/api/transport-reassign/cases/${caseId}/retry-dispatch`, body)
  },
  claim(caseId: number, body: Record<string, unknown>): Promise<ActionResponse> {
    return postJson(`/api/transport-reassign/cases/${caseId}/claim`, body)
  },
  adjustEntryTime(caseId: number, body: Record<string, unknown>): Promise<ActionResponse> {
    return postJson(`/api/transport-reassign/cases/${caseId}/adjust-entry-time`, body)
  },
  entrySchedule(planId: number): Promise<EntrySchedule> {
    return getJson<EntrySchedule>(`/api/exhibit-plan/${planId}/entry-schedule`)
  },
  exhibitAdjustEntry(planId: number, body: Record<string, unknown>): Promise<ActionResponse> {
    return postJson(`/api/exhibit-plan/${planId}/adjust-item-entry`, body)
  },
}
