import { request } from './client'
import type {
  ActionResult,
  HandoverDetail,
  HandoverWorkbench,
  PoolResult,
} from '@/data/types'

async function post(path: string, body: unknown): Promise<ActionResult> {
  const response = await request(path, { method: 'POST', body: JSON.stringify(body) })
  if (!response.ok) throw new Error(`接口返回 ${response.status}，操作未生效`)
  return (await response.json()) as ActionResult
}

async function get<T>(path: string): Promise<T> {
  const response = await request(path)
  if (!response.ok) throw new Error(`接口返回 ${response.status}，数据未读取`)
  return (await response.json()) as T
}

export function loadPool(contract = ''): Promise<PoolResult> {
  const query = contract ? `?contract=${encodeURIComponent(contract)}` : ''
  return get<PoolResult>(`/api/handover/pool${query}`)
}

export function loadWorkbench(): Promise<HandoverWorkbench> {
  return get<HandoverWorkbench>('/api/handover/workbench')
}

export function loadBatch(batchId: number): Promise<HandoverDetail> {
  return get<HandoverDetail>(`/api/handover/batches/${batchId}`)
}

export function createBatch(values: {
  collection_ids: number[]
  repayment_ids: number[]
  handover_team?: string
  handover_leader?: string
  receiving_team?: string
  receiving_clerk?: string
  remark?: string
}): Promise<ActionResult> {
  return post('/api/handover/batches', values)
}

export function reopenBatch(batchId: number): Promise<ActionResult> {
  return post(`/api/handover/batches/${batchId}/reopen`, {})
}

export function claimItem(
  itemId: number,
  values: { claimant: string; verify_date?: string; verify_owner?: string },
): Promise<ActionResult> {
  return post(`/api/handover/items/${itemId}/claim`, values)
}

export function transferItem(
  itemId: number,
  values: { from_claimant: string; to_claimant: string },
): Promise<ActionResult> {
  return post(`/api/handover/items/${itemId}/transfer`, values)
}

export function returnItem(
  itemId: number,
  values: { operator: string; reason?: string },
): Promise<ActionResult> {
  return post(`/api/handover/items/${itemId}/return`, values)
}

export function handBackBatch(batchId: number): Promise<ActionResult> {
  return post(`/api/handover/batches/${batchId}/hand-back`, {})
}

export function submitFollowup(
  batchId: number,
  values: { claimant: string; item_id?: number; repayment_id?: number },
): Promise<ActionResult> {
  return post(`/api/handover/batches/${batchId}/followup`, values)
}

export function writebackReceipts(): Promise<ActionResult> {
  return post('/api/handover/receipts/writeback', {})
}
