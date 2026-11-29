/** 纯前端数据层的公共类型：与全栈版后端返回的结构保持一致，换回后端时页面不用改。 */

export type EntryRow = {
  id: number
  status: string
  pending: boolean
  abnormal: boolean
  [field: string]: string | number | boolean
}

export type ModuleMeta = {
  key: string
  name: string
  entity: string
  desc: string
  fields: string[]
  statuses: string[]
  actions: string[]
  actionTargets: Record<string, string>
  metrics: string[]
}

export type PageResult = {
  items: EntryRow[]
  total: number
  page: number
  size: number
}

export type ActionResult = {
  ok: boolean
  message: string
  entry?: EntryRow | null
  data?: unknown
}

export type PoolItem = {
  '还款ID': number
  '关联合同': string
  '期次': string
  '账期': string
  '应还金额': number
  '实还金额': number
  '应催余额': number
  '结清': boolean
  '还款状态': string
  '催收单ID': number | null
  '催收人员': string
  '催收日期': string
  '催收结果': string
  '承诺日期': string
  '承诺内容': string
  '可派发': boolean
  '不可派发原因': string
}

export type PoolResult = {
  contract: string
  contracts: string[]
  items: PoolItem[]
  '派发条数': number
  '结清条数': number
}

export type HandoverItem = {
  id: number
  '批次ID': number
  '还款ID': number
  '关联合同': string
  '期次': string
  '账期': string
  '欠款金额': number
  '实收金额': number
  '原班组': string
  '原办理人': string
  '交办日期': string
  '原催收单': number | null
  '原催收结果': string
  '承诺日期': string
  '承诺内容': string
  '承诺履历': { 日期: string; 内容: string; 来源: string }[]
  '状态': string
  '当前办理人': string
  '认领时间': string
  '归属核验': string
  '交出状态': string
  '催办状态': string
  '催办提交时间': string
  '催办次数': number
  '冲突说明': string
  '结清凭据': string
  '备注说明': string
  '交接履历': { 交出人: string; 接收人: string; 时间: string }[]
}

export type HandoverBatch = {
  id: number
  '批次号': string
  '关联合同': string
  '交班班组': string
  '交班班长': string
  '接班班组': string
  '接班人员': string
  '交班日期': string
  '提交时间': string
  '首次提交时间': string
  '状态': string
  '重开次数': number
  '备注说明': string
  '首次分派': {
    明细ID: number
    期次: string
    账期: string
    欠款金额: number
    原办理人: string
    交办日期: string
    承诺日期: string
    承诺内容: string
  }[]
  '冲突记录': { 明细ID: number; 期次: string; 说明: string; 时间: string }[]
  '明细数'?: number
  '已认领数'?: number
  '缺签数'?: number
  '冲突数'?: number
}

export type MissingSignoff = {
  '明细ID': number
  '期次': string
  '账期': string
  '欠款金额': number
  '缺签原因': string
}

export type HandoverDetail = {
  batch: HandoverBatch
  items: HandoverItem[]
  '首次分派': HandoverBatch['首次分派']
  '缺签事项': MissingSignoff[]
  '冲突记录': HandoverBatch['冲突记录']
}

export type HandoverWorkbench = {
  '批次': HandoverBatch[]
  '已领期次': {
    批次号: string
    期次: string
    账期: string
    办理人: string
    欠款金额: number
    原办理人: string
    承诺日期: string
    状态: string
  }[]
  '缺签事项': { 批次号: string; 期次: string; 缺签原因: string }[]
  '冲突记录': { 批次号: string; 期次: string; 说明: string; 时间: string }[]
  '夜班实收': {
    id: number
    还款ID: number
    关联合同: string
    实收金额: number
    到账时间: string
    收款渠道: string
    登记人: string
    状态: string
  }[]
}

export type OverviewResult = {
  cards: { label: string; value: number }[]
  modules: { name: string; created: number; pending: number; abnormal: number }[]
}
