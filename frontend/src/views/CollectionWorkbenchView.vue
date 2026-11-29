<template>
  <section class="page" data-module="collection-workbench">
    <header class="page-head">
      <div>
        <h2>接班工作台</h2>
        <p class="page-desc">
          接班员在这里核认交办日期与归属、认领欠款、交接未办完的期次并提交催办；
          还款端确认结清的账期会同步撤下，不再出现认领入口。
        </p>
      </div>
      <div class="page-actions">
        <RouterLink class="btn" to="/collection-handover" data-testid="goto-handover">回交班台</RouterLink>
        <button class="btn" type="button" data-testid="reload-workbench" @click="reload">刷新</button>
      </div>
    </header>

    <p v-if="errorMessage" class="error-banner" data-testid="error">{{ errorMessage }}</p>
    <p v-if="notice" class="notice-banner" data-testid="notice">{{ notice }}</p>

    <div class="workbench-bar">
      <label class="filter-item">
        <span>当前接班员</span>
        <input v-model="clerk" data-testid="clerk" />
      </label>
      <label class="filter-item">
        <span>接班簿</span>
        <select v-model.number="batchId" data-testid="batch-select" @change="openSelected">
          <option v-for="row in workbench['批次']" :key="row.id" :value="row.id">
            {{ row['批次号'] }} · {{ row['关联合同'] }} · 缺签{{ row['缺签数'] }}
          </option>
        </select>
      </label>
      <button class="btn" type="button" data-testid="writeback" :disabled="writing" @click="writeback">
        {{ writing ? '回写中…' : '夜班实收回写' }}
      </button>
    </div>

    <section class="receipts" data-testid="receipts">
      <h3>夜班实收</h3>
      <table class="data-table compact">
        <thead><tr><th>合同</th><th>还款ID</th><th>实收金额</th><th>到账时间</th><th>渠道</th><th>登记人</th><th>回写状态</th></tr></thead>
        <tbody>
          <tr v-for="row in workbench['夜班实收']" :key="row.id" :data-testid="`receipt-${row.id}`">
            <td>{{ row['关联合同'] }}</td>
            <td>{{ row['还款ID'] }}</td>
            <td>{{ money(row['实收金额']) }}</td>
            <td>{{ row['到账时间'] }}</td>
            <td>{{ row['收款渠道'] }}</td>
            <td>{{ row['登记人'] }}</td>
            <td>{{ row['状态'] }}</td>
          </tr>
        </tbody>
      </table>
    </section>

    <section v-if="detail" class="batch-card" data-testid="workbench-batch">
      <p v-if="hasHeld" class="held-note" data-testid="held-note">
        本批有跨班组未交出的期次，已暂停认领与催办。
        <button class="link" type="button" data-testid="hand-back" @click="handBack">交班组补交</button>
      </p>
      <header class="batch-head">
        <div>
          <h3>{{ detail.batch['批次号'] }}</h3>
          <p class="hint">
            合同 {{ detail.batch['关联合同'] }} · {{ detail.batch['交班班组'] }} → {{ detail.batch['接班班组'] }} ·
            重开 {{ detail.batch['重开次数'] }} 次 · 首次提交 {{ detail.batch['首次提交时间'] }}
          </p>
        </div>
        <span class="tag" data-testid="workbench-state">{{ detail.batch['状态'] }}</span>
      </header>

      <table class="data-table workbench-table">
        <thead>
          <tr>
            <th>期次</th><th>账期</th><th>应催余额</th><th>原办理人</th><th>交办日期</th>
            <th>原承诺</th><th>当前办理人</th><th>归属核验</th><th>办到哪一步</th><th>操作</th>
          </tr>
        </thead>
        <tbody>
          <tr
            v-for="item in detail.items"
            :key="item.id"
            :data-testid="`workbench-item-${item.id}`"
            :data-item-status="item['状态']"
            :class="{ settled: item['状态'] === '已结清' }"
          >
            <td>{{ item['期次'] }}</td>
            <td>{{ item['账期'] }}</td>
            <td><strong>{{ money(item['欠款金额']) }}</strong></td>
            <td>{{ item['原办理人'] }}</td>
            <td>{{ item['交办日期'] }}</td>
            <td>{{ item['承诺日期'] || '—' }} {{ item['承诺内容'] }}</td>
            <td>{{ item['当前办理人'] || '未认领' }}</td>
            <td>{{ item['归属核验'] }}</td>
            <td>
              <span class="tag" :class="item['状态'] === '已结清' ? 'muted' : 'ok'">{{ item['状态'] }}</span>
              <small v-if="item['结清凭据']">{{ item['结清凭据'] }}</small>
            </td>
            <td class="row-actions">
              <template v-if="item['状态'] !== '已结清'">
                <div class="mini-form">
                  <input v-model="draftOf(item).date" :data-testid="`verify-date-${item.id}`" placeholder="交办日期" />
                  <input v-model="draftOf(item).owner" :data-testid="`verify-owner-${item.id}`" placeholder="原办理人" />
                  <button class="link" type="button" :data-testid="`claim-${item.id}`" @click="claim(item)">
                    核认并认领
                  </button>
                </div>
                <div class="mini-form">
                  <input v-model="draftOf(item).to" :data-testid="`transfer-to-${item.id}`" placeholder="接收人" />
                  <button class="link" type="button" :data-testid="`transfer-${item.id}`" @click="transfer(item)">
                    交接
                  </button>
                  <button class="link" type="button" :data-testid="`followup-${item.id}`" @click="followup(item)">
                    提交催办
                  </button>
                  <button class="link" type="button" :data-testid="`return-${item.id}`" @click="returnToHandover(item)">
                    退回交班组
                  </button>
                </div>
              </template>
              <span v-else class="hint">已确认结清，不再派发</span>
            </td>
          </tr>
        </tbody>
      </table>

      <div v-if="detail['缺签事项'].length" class="missing-list" data-testid="workbench-missing">
        <h4>还缺签的事项</h4>
        <ul>
          <li v-for="row in detail['缺签事项']" :key="row.明细ID">
            {{ row.期次 }}（{{ money(row.欠款金额) }}元）：{{ row.缺签原因 }}
          </li>
        </ul>
      </div>
      <p v-else class="hint" data-testid="workbench-missing-none">本批签名已齐，可交回班长归档。</p>

      <div v-if="detail['冲突记录'].length" class="conflict-list" data-testid="workbench-conflicts">
        <h4>认领与交接冲突</h4>
        <ul>
          <li v-for="(row, index) in detail['冲突记录']" :key="index">{{ row.期次 }}：{{ row.说明 }}</li>
        </ul>
      </div>
    </section>

    <section class="claimed" data-testid="claimed-list">
      <h3>接班结果：已领期次</h3>
      <table class="data-table compact">
        <thead>
          <tr><th>批次号</th><th>期次</th><th>账期</th><th>办理人</th><th>应催余额</th><th>原办理人</th><th>承诺日期</th><th>状态</th></tr>
        </thead>
        <tbody>
          <tr v-for="(row, index) in workbench['已领期次']" :key="index" :data-testid="`claimed-${index}`">
            <td>{{ row['批次号'] }}</td>
            <td>{{ row['期次'] }}</td>
            <td>{{ row['账期'] }}</td>
            <td>{{ row['办理人'] }}</td>
            <td>{{ money(row['欠款金额']) }}</td>
            <td>{{ row['原办理人'] }}</td>
            <td>{{ row['承诺日期'] || '—' }}</td>
            <td>{{ row['状态'] }}</td>
          </tr>
          <tr v-if="!workbench['已领期次'].length">
            <td colspan="8" class="empty-state">还没有人认领，先在明细里核认交办日期与归属</td>
          </tr>
        </tbody>
      </table>
    </section>

    <section class="owed" data-testid="owed-list">
      <h3>还款端核对：其余两期余额</h3>
      <table class="data-table compact">
        <thead><tr><th>期次</th><th>账期</th><th>应还金额</th><th>实还金额</th><th>应催余额</th><th>还款状态</th></tr></thead>
        <tbody>
          <tr v-for="row in pool.items" :key="row['还款ID']" :data-testid="`owed-${row['还款ID']}`">
            <td>{{ row['期次'] }}</td>
            <td>{{ row['账期'] }}</td>
            <td>{{ money(row['应还金额']) }}</td>
            <td>{{ money(row['实还金额']) }}</td>
            <td>{{ money(row['应催余额']) }}</td>
            <td>{{ row['还款状态'] }}</td>
          </tr>
        </tbody>
      </table>
      <p class="hint">190 元凭据：还款记录已确认结清，实还 190.00 元；320 元与 510 元账期继续保留应催余额。</p>
    </section>
  </section>
</template>

<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue'

import {
  claimItem,
  handBackBatch,
  loadBatch,
  loadPool,
  loadWorkbench,
  returnItem,
  submitFollowup,
  transferItem,
  writebackReceipts,
} from '@/api/handover-service'
import type { HandoverDetail, HandoverItem, HandoverWorkbench, PoolResult } from '@/data/types'

const workbench = ref<HandoverWorkbench>({
  '批次': [],
  '已领期次': [],
  '缺签事项': [],
  '冲突记录': [],
  '夜班实收': [],
})
const pool = ref<PoolResult>({ contract: '', contracts: [], items: [], '派发条数': 0, '结清条数': 0 })
const detail = ref<HandoverDetail | null>(null)
const batchId = ref<number | null>(null)
const clerk = ref('接班员甲')
const drafts = reactive<Record<number, { date: string; owner: string; to: string }>>({})
const errorMessage = ref('')
const notice = ref('')
const writing = ref(false)
const hasHeld = computed(() =>
  (detail.value?.items ?? []).some((item) => item['交出状态'] !== '已交出' && item['状态'] !== '已结清'),
)

function money(value: number | string): string {
  const amount = Number(value ?? 0)
  return Number.isFinite(amount) ? amount.toFixed(2) : '0.00'
}

function draftOf(item: HandoverItem) {
  if (!drafts[item.id]) {
    drafts[item.id] = { date: item['交办日期'], owner: item['原办理人'], to: '' }
  }
  return drafts[item.id]
}

function prepareDrafts(detailValue: HandoverDetail) {
  for (const item of detailValue.items) {
    if (!drafts[item.id]) {
      drafts[item.id] = { date: item['交办日期'], owner: item['原办理人'], to: '' }
    }
  }
}

async function reload() {
  errorMessage.value = ''
  try {
    workbench.value = await loadWorkbench()
    pool.value = await loadPool()
    if (!workbench.value['批次'].length) {
      detail.value = null
      batchId.value = null
      return
    }
    const exists = workbench.value['批次'].some((row) => row.id === batchId.value)
    if (!exists) {
      const withMissing = workbench.value['批次'].find((row) => (row['缺签数'] ?? 0) > 0)
      batchId.value = (withMissing ?? workbench.value['批次'].at(-1))!.id
    }
    detail.value = await loadBatch(batchId.value!)
    prepareDrafts(detail.value)
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '接班数据读取失败'
  }
}

async function openSelected() {
  if (batchId.value == null) return
  errorMessage.value = ''
  try {
    detail.value = await loadBatch(batchId.value)
    prepareDrafts(detail.value)
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '接班簿读取失败'
  }
}

async function act(
  promise: Promise<{ ok: boolean; message: string }>,
) {
  errorMessage.value = ''
  notice.value = ''
  try {
    const result = await promise
    if (!result.ok) throw new Error(result.message)
    notice.value = result.message
    await reload()
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '操作失败'
  }
}

function claim(item: HandoverItem) {
  const draft = drafts[item.id]
  void act(claimItem(item.id, {
    claimant: clerk.value,
    verify_date: draft.date,
    verify_owner: draft.owner,
  }))
}

function transfer(item: HandoverItem) {
  void act(transferItem(item.id, {
    from_claimant: item['当前办理人'] || clerk.value,
    to_claimant: drafts[item.id].to || clerk.value,
  }))
}

function followup(item: HandoverItem) {
  void act(submitFollowup(item['批次ID'], {
    claimant: clerk.value,
    item_id: item.id,
  }))
}

function returnToHandover(item: HandoverItem) {
  void act(returnItem(item.id, {
    operator: item['当前办理人'] || clerk.value,
    reason: '跨班组未交出，退回交班组补交',
  }))
}

async function handBack() {
  if (!detail.value) return
  await act(handBackBatch(detail.value.batch.id))
}

async function writeback() {
  writing.value = true
  errorMessage.value = ''
  notice.value = ''
  try {
    const result = await writebackReceipts()
    notice.value = result.message
    await reload()
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '实收回写失败'
  } finally {
    writing.value = false
  }
}

onMounted(reload)
</script>

<style scoped>
.hint { color: var(--muted); font-size: 12px; }
.held-note { background: #fff7ed; border: 1px solid #fdba74; color: #9a3412; border-radius: 6px; padding: 8px 10px; font-size: 12px; margin: 0 0 8px; }
.workbench-bar { display: flex; gap: 12px; align-items: flex-end; margin-bottom: 12px; }
.filter-item { display: flex; flex-direction: column; gap: 4px; font-size: 12px; color: var(--muted); }
.filter-item input, .filter-item select { border: 1px solid var(--border); border-radius: 6px; padding: 6px 8px; min-width: 150px; }
.receipts, .batch-card, .claimed, .owed { background: #fff; border: 1px solid var(--border); border-radius: 8px; padding: 12px 16px; margin-bottom: 16px; }
.receipts h3, .claimed h3, .owed h3 { margin: 0 0 8px; font-size: 14px; }
.batch-head { display: flex; justify-content: space-between; align-items: flex-start; }
.batch-head h3 { margin: 0; }
.tag { display: inline-block; border-radius: 10px; padding: 1px 8px; font-size: 12px; }
.tag.ok { background: #dcfce7; color: #166534; }
.tag.muted { background: #f1f5f9; color: #64748b; }
.workbench-table td { vertical-align: top; }
.row-actions { min-width: 240px; }
.mini-form { display: flex; gap: 6px; align-items: center; margin-bottom: 6px; flex-wrap: wrap; }
.mini-form input { width: 96px; border: 1px solid var(--border); border-radius: 6px; padding: 3px 6px; font-size: 12px; }
tr.settled { background: #f8fafc; color: #94a3b8; }
.data-table.compact th, .data-table.compact td { padding: 6px 8px; font-size: 12px; }
.missing-list { background: #fffbeb; border: 1px solid #fcd34d; border-radius: 6px; padding: 8px 12px; margin-top: 12px; }
.missing-list ul, .conflict-list ul { margin: 6px 0 0; padding-left: 18px; font-size: 12px; }
.conflict-list { background: #fef2f2; border: 1px solid #fca5a5; border-radius: 6px; padding: 8px 12px; margin-top: 12px; }
.error-banner { background: #fef2f2; border: 1px solid #fca5a5; color: #b42318; padding: 8px 12px; border-radius: 6px; }
.notice-banner { background: #eff6ff; border: 1px solid #93c5fd; color: #1d4ed8; padding: 8px 12px; border-radius: 6px; }
</style>
