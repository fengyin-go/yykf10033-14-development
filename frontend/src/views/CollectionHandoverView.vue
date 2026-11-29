<template>
  <section class="page" data-module="collection-handover">
    <header class="page-head">
      <div>
        <h2>催收交班台</h2>
        <p class="page-desc">
          按同一合同勾选账期，成批生成接班簿交给接班组；已确认结清的账期不派发，原承诺随簿带出。
        </p>
      </div>
      <div class="page-actions">
        <RouterLink class="btn" to="/collection-workbench" data-testid="goto-workbench">
          去接班工作台
        </RouterLink>
        <button class="btn" type="button" data-testid="reload-pool" @click="reload">刷新催收簿</button>
      </div>
    </header>

    <p v-if="errorMessage" class="error-banner" data-testid="error">{{ errorMessage }}</p>
    <p v-if="notice" class="notice-banner" data-testid="notice">{{ notice }}</p>

    <form class="filter-bar" @submit.prevent="reload">
      <label class="filter-item">
        <span>关联合同</span>
        <select v-model="contract" data-testid="contract-select" @change="reload">
          <option v-for="item in contracts" :key="item" :value="item">{{ item }}</option>
        </select>
      </label>
      <button class="btn" type="submit" data-testid="query">按合同取数</button>
      <label class="filter-item">
        <span>勾入催收单号（可留空）</span>
        <input v-model="collectionIdsText" data-testid="collection-ids" placeholder="如 7,8,9" />
      </label>
      <span class="hint">本班可派发 {{ pool['派发条数'] }} 期，已结清 {{ pool['结清条数'] }} 期</span>
    </form>

    <table class="data-table handover-pool">
      <thead>
        <tr>
          <th>勾选</th>
          <th>期次</th>
          <th>账期</th>
          <th>应还金额</th>
          <th>实还金额</th>
          <th>应催余额</th>
          <th>还款状态</th>
          <th>原催收归属</th>
          <th>原承诺</th>
          <th>可派发</th>
        </tr>
      </thead>
      <tbody>
        <tr
          v-for="item in pool.items"
          :key="item['还款ID']"
          :data-testid="`pool-row-${item['还款ID']}`"
          :data-settled="String(item['结清'])"
          :class="{ settled: item['结清'], selected: selected.includes(item['还款ID']) }"
        >
          <td>
            <input
              type="checkbox"
              :data-testid="`pool-check-${item['还款ID']}`"
              :disabled="!item['可派发']"
              :checked="selected.includes(item['还款ID'])"
              @change="toggle(item['还款ID'], ($event.target as HTMLInputElement).checked)"
            />
          </td>
          <td>{{ item['期次'] }}</td>
          <td>{{ item['账期'] }}</td>
          <td>{{ money(item['应还金额']) }}</td>
          <td>{{ money(item['实还金额']) }}</td>
          <td><strong>{{ money(item['应催余额']) }}</strong></td>
          <td>{{ item['还款状态'] }}</td>
          <td>{{ item['催收人员'] || '—' }}<small v-if="item['催收日期']">（{{ item['催收日期'] }}）</small></td>
          <td>
            <template v-if="item['承诺日期'] || item['承诺内容']">
              {{ item['承诺日期'] || '—' }} {{ item['承诺内容'] }}
            </template>
            <template v-else>—</template>
          </td>
          <td>
            <span v-if="item['可派发']" class="tag ok">可派发</span>
            <span v-else class="tag muted" :data-testid="`pool-blocked-${item['还款ID']}`">
              {{ item['不可派发原因'] }}
            </span>
          </td>
        </tr>
        <tr v-if="!pool.items.length">
          <td colspan="10" class="empty-state">该合同暂无还款账期</td>
        </tr>
      </tbody>
    </table>

    <form class="handover-form" data-testid="dispatch-form" @submit.prevent="submitBatch">
      <h3>成批交班</h3>
      <p class="hint">
        已勾选 {{ selected.length }} 期，应催余额合计 {{ money(selectedOwed) }} 元；
        一期结清的账期勾不上，也不会被派发。
      </p>
      <div class="form-grid">
        <label><span>交班班组</span><input v-model="form.handover_team" data-testid="handover-team" /></label>
        <label><span>交班班长</span><input v-model="form.handover_leader" data-testid="handover-leader" /></label>
        <label><span>接班班组</span><input v-model="form.receiving_team" data-testid="receiving-team" /></label>
        <label><span>接班人员</span><input v-model="form.receiving_clerk" data-testid="receiving-clerk" /></label>
        <label class="wide"><span>交班说明</span><input v-model="form.remark" data-testid="handover-remark" /></label>
      </div>
      <div class="page-actions">
        <button class="btn primary" type="submit" data-testid="dispatch-submit" :disabled="submitting || !selected.length">
          {{ submitting ? '提交中…' : '生成接班簿并下发' }}
        </button>
      </div>
    </form>

    <section v-if="detail" class="handover-result" data-testid="batch-result">
      <article class="batch-card">
        <header class="batch-head">
          <div>
            <h3>{{ detail.batch['批次号'] }}</h3>
            <p class="hint">
              {{ detail.batch['交班班组'] }} → {{ detail.batch['接班班组'] }} ·
              合同 {{ detail.batch['关联合同'] }} ·
              提交 {{ detail.batch['提交时间'] }} · 重开 {{ detail.batch['重开次数'] }} 次
            </p>
          </div>
          <div class="page-actions">
            <span class="tag" data-testid="batch-state">{{ detail.batch['状态'] }}</span>
            <button class="btn" type="button" data-testid="reopen-batch" @click="reopen">
              重开本批
            </button>
          </div>
        </header>

        <div v-if="skipped.length" class="settled-note" data-testid="skipped-note">
          未派发：{{ skipped.map((row) => `${row.期次 || row['还款ID']}（${row.原因}）`).join('；') }}
        </div>

        <h4>首次确认的分派单</h4>
        <table class="data-table compact">
          <thead>
            <tr><th>期次</th><th>账期</th><th>欠款金额</th><th>原办理人</th><th>交办日期</th><th>原承诺日期</th><th>原承诺内容</th></tr>
          </thead>
          <tbody>
            <tr v-for="row in detail['首次分派']" :key="row.明细ID" :data-testid="`first-dispatch-${row.明细ID}`">
              <td>{{ row.期次 }}</td>
              <td>{{ row.账期 }}</td>
              <td>{{ money(row.欠款金额) }}</td>
              <td>{{ row.原办理人 }}</td>
              <td>{{ row.交办日期 }}</td>
              <td>{{ row.承诺日期 || '—' }}</td>
              <td>{{ row.承诺内容 || '—' }}</td>
            </tr>
          </tbody>
        </table>

        <h4>当前明细</h4>
        <table class="data-table compact">
          <thead>
            <tr><th>期次</th><th>欠款金额</th><th>当前办理人</th><th>归属核验</th><th>办到哪一步</th><th>承诺</th></tr>
          </thead>
          <tbody>
            <tr v-for="item in detail.items" :key="item.id" :data-testid="`item-row-${item.id}`">
              <td>{{ item['期次'] }}</td>
              <td>{{ money(item['欠款金额']) }}</td>
              <td>{{ item['当前办理人'] || '未认领' }}</td>
              <td>{{ item['归属核验'] }}</td>
              <td>{{ item['状态'] }}<small v-if="item['结清凭据']">（{{ item['结清凭据'] }}）</small></td>
              <td>{{ item['承诺日期'] || '—' }} {{ item['承诺内容'] }}</td>
            </tr>
          </tbody>
        </table>

        <div v-if="detail['缺签事项'].length" class="missing-list" data-testid="missing-list">
          <h4>还缺签的事项</h4>
          <ul>
            <li v-for="row in detail['缺签事项']" :key="row.明细ID">
              {{ row.期次 }}：{{ row.缺签原因 }}
            </li>
          </ul>
        </div>
        <p v-else class="hint" data-testid="missing-none">本期分派已全部签认，可交回保管。</p>

        <div v-if="detail['冲突记录'].length" class="conflict-list" data-testid="conflict-list">
          <h4>冲突记录</h4>
          <ul>
            <li v-for="(row, index) in detail['冲突记录']" :key="index">
              {{ row.期次 }}：{{ row.说明 }}
            </li>
          </ul>
        </div>
      </article>
    </section>

    <section class="batch-history">
      <h3>已下发的接班簿</h3>
      <table class="data-table compact">
        <thead>
          <tr><th>批次号</th><th>合同</th><th>交班→接班</th><th>明细</th><th>已认领</th><th>缺签</th><th>冲突</th><th>重开次数</th><th>操作</th></tr>
        </thead>
        <tbody>
          <tr v-for="row in batches" :key="row.id" :data-testid="`batch-row-${row.id}`">
            <td>{{ row['批次号'] }}</td>
            <td>{{ row['关联合同'] }}</td>
            <td>{{ row['交班班组'] }} → {{ row['接班班组'] }}</td>
            <td>{{ row['明细数'] }}</td>
            <td>{{ row['已认领数'] }}</td>
            <td>{{ row['缺签数'] }}</td>
            <td>{{ row['冲突数'] }}</td>
            <td>{{ row['重开次数'] }}</td>
            <td>
              <button class="link" type="button" :data-testid="`open-batch-${row.id}`" @click="openBatch(row.id)">
                查看
              </button>
            </td>
          </tr>
          <tr v-if="!batches.length">
            <td colspan="9" class="empty-state">还没有接班簿，先在上方勾选账期下发</td>
          </tr>
        </tbody>
      </table>
    </section>
  </section>
</template>

<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue'

import { createBatch, loadBatch, loadPool, loadWorkbench, reopenBatch } from '@/api/handover-service'
import type { HandoverBatch, HandoverDetail, PoolResult } from '@/data/types'

const pool = ref<PoolResult>({ contract: '', contracts: [], items: [], '派发条数': 0, '结清条数': 0 })
const contract = ref('CONT-0009')
const collectionIdsText = ref('')
const selected = ref<number[]>([])
const batches = ref<HandoverBatch[]>([])
const detail = ref<HandoverDetail | null>(null)
const skipped = ref<{ 期次?: string; 还款ID: number; 原因: string }[]>([])
const errorMessage = ref('')
const notice = ref('')
const submitting = ref(false)
const form = reactive({
  handover_team: '夜班',
  handover_leader: '催收班长',
  receiving_team: '白班',
  receiving_clerk: '接班员',
  remark: '同合同账期成批交班',
})

const contracts = computed(() => pool.value.contracts)
const selectedOwed = computed(() =>
  pool.value.items
    .filter((item) => selected.value.includes(item['还款ID']))
    .reduce((sum, item) => sum + item['应催余额'], 0),
)

function money(value: number | string): string {
  const amount = Number(value ?? 0)
  return Number.isFinite(amount) ? amount.toFixed(2) : '0.00'
}

function toggle(repaymentId: number, checked: boolean) {
  if (checked) {
    if (!selected.value.includes(repaymentId)) selected.value.push(repaymentId)
  } else {
    selected.value = selected.value.filter((id) => id !== repaymentId)
  }
}

async function reload() {
  errorMessage.value = ''
  try {
    pool.value = await loadPool(contract.value)
    contract.value = pool.value.contract
    const payable = new Set(pool.value.items.filter((item) => item['可派发']).map((item) => item['还款ID']))
    selected.value = selected.value.filter((id) => payable.has(id))
    await reloadBatches()
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '催收簿读取失败'
  }
}

async function reloadBatches() {
  const workbench = await loadWorkbench()
  batches.value = workbench['批次']
}

async function submitBatch() {
  submitting.value = true
  errorMessage.value = ''
  notice.value = ''
  try {
    const collectionIds = collectionIdsText.value
      .split(/[,，\s]+/)
      .map((value) => Number(value))
      .filter((value) => Number.isInteger(value) && value > 0)
    const result = await createBatch({
      // 填了催收单号就按勾入的催收单成批交班，否则按勾选的还款期次下发。
      collection_ids: collectionIds,
      repayment_ids: collectionIds.length ? [] : selected.value,
      ...form,
    })
    skipped.value = (result.data as HandoverDetail & { skipped?: typeof skipped.value })?.skipped ?? []
    if (!result.ok) throw new Error(result.message)
    notice.value = result.message
    const data = result.data as HandoverDetail | undefined
    detail.value = data ?? null
    await reload()
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '交班下发失败'
  } finally {
    submitting.value = false
  }
}

async function openBatch(batchId: number) {
  errorMessage.value = ''
  try {
    detail.value = await loadBatch(batchId)
    skipped.value = []
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '接班簿读取失败'
  }
}

async function reopen() {
  errorMessage.value = ''
  notice.value = ''
  if (!detail.value) return
  try {
    const result = await reopenBatch(detail.value.batch.id)
    if (!result.ok) throw new Error(result.message)
    notice.value = result.message
    detail.value = (result.data as HandoverDetail) ?? detail.value
    await reloadBatches()
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '重开失败'
  }
}

onMounted(reload)
</script>

<style scoped>
.hint { color: var(--muted); font-size: 12px; }
.handover-pool tr.settled { background: #f8fafc; color: #94a3b8; }
.handover-pool tr.selected { background: #eef6ff; }
.tag { display: inline-block; border-radius: 10px; padding: 1px 8px; font-size: 12px; }
.tag.ok { background: #dcfce7; color: #166534; }
.tag.muted { background: #f1f5f9; color: #64748b; }
.handover-form { background: #fff; border: 1px solid var(--border); border-radius: 8px; padding: 12px 16px; margin: 14px 0; }
.form-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(160px, 1fr)); gap: 10px; }
.form-grid label { display: flex; flex-direction: column; font-size: 12px; color: var(--muted); gap: 4px; }
.form-grid input { border: 1px solid var(--border); border-radius: 6px; padding: 6px 8px; }
.form-grid .wide { grid-column: 1 / -1; }
.batch-card { background: #fff; border: 1px solid var(--border); border-radius: 10px; padding: 14px 18px; margin-top: 12px; }
.batch-head { display: flex; justify-content: space-between; align-items: flex-start; }
.batch-head h3 { margin: 0; }
.settled-note { background: #fff7ed; border: 1px solid #fdba74; border-radius: 6px; padding: 8px 10px; font-size: 12px; color: #9a3412; margin: 8px 0; }
.missing-list { background: #fffbeb; border: 1px solid #fcd34d; border-radius: 6px; padding: 8px 12px; margin-top: 12px; }
.missing-list ul, .conflict-list ul { margin: 6px 0 0; padding-left: 18px; font-size: 12px; }
.conflict-list { background: #fef2f2; border: 1px solid #fca5a5; border-radius: 6px; padding: 8px 12px; margin-top: 12px; }
.data-table.compact th, .data-table.compact td { padding: 6px 8px; font-size: 12px; }
.error-banner { background: #fef2f2; border: 1px solid #fca5a5; color: #b42318; padding: 8px 12px; border-radius: 6px; }
.notice-banner { background: #eff6ff; border: 1px solid #93c5fd; color: #1d4ed8; padding: 8px 12px; border-radius: 6px; }
.batch-history { margin-top: 24px; }
</style>
