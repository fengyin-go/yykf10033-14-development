# 信贷审批协作台

客户经理、风控专员和审批主管协同受理贷款申请、执行风险评估、多层审批放款并跟踪贷后管理。

这是一个前后端分离的管理平台：前端 Vue 3 + Vite + TypeScript，后端 FastAPI（Python）。
两边各自独立启动，前端 dev server 已关掉自动打开页面，启动后按终端打印的地址手工打开。

## 目录结构

```text
.
├── frontend/                 Vue 3 + Vite + TypeScript 前端
│   ├── src/views/WorkbenchView.vue|tsx  全部模块共享工作台
│   ├── src/views/CollectionHandoverView.vue  催收交班台（成批下发接班簿）
│   ├── src/views/CollectionWorkbenchView.vue 接班工作台（核认、认领、催办）
│   ├── src/data/modules.ts              18个业务模块配置
│   ├── src/api/              统一请求封装
│   └── vite.config.ts        dev server 配置（open: false）
├── backend/                  FastAPI（Python） 后端
│   ├── app/routers/resource.py  通用查询/导出/登记/动作接口
│   ├── app/routers/handover.py  催收交班固定路由
│   ├── app/services/<key>.py    每个模块独立领域逻辑
│   ├── app/services/handover.py 成批交班、认领、催办与实收回写
│   ├── app/services/base.py     共享服务骨架
│   ├── app/handover_store.py    交班批次/明细/夜班实收仓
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
| 贷款申请 | `application` | 申请单 | 申请人、身份证号、贷款金额 |
| 风险评估 | `risk_assess` | 评估单 | 关联申请、信用评分、收入负债比 |
| 审批流程 | `approval` | 审批单 | 关联申请、审批节点、审批人员 |
| 合同签订 | `contract` | 合同 | 关联申请、合同编号、借款金额 |
| 放款管理 | `disburse` | 放款单 | 关联合同、放款金额、收款账户 |
| 还款记录 | `repayment` | 还款记录 | 关联合同、应还日期、应还金额 |
| 催收管理 | `collection` | 催收单 | 关联合同、关联还款、逾期金额、逾期天数、承诺日期 |
| 抵押物管理 | `collateral` | 抵押物 | 关联申请、抵押物类型、评估价值 |
| 客户档案 | `customer_profile` | 客户 | 客户姓名、身份证号、联系电话 |
| 授信额度 | `credit_line` | 额度单 | 关联客户、授信金额、已用额度 |
| 贷后检查 | `review_report` | 检查单 | 关联合同、检查类型、检查结论 |
| 费用管理 | `fee_mgmt` | 费用单 | 关联合同、费用类型、费用金额 |
| 担保管理 | `guarantee` | 担保单 | 关联申请、担保人、担保方式 |
| 渠道管理 | `channel_mgmt` | 渠道单 | 渠道名称、合作类型、引流数量 |
| 产品配置 | `product` | 产品单 | 产品名称、利率区间、期限范围 |
| 提前还款 | `early_settle` | 提前还款单 | 关联合同、剩余本金、申请日期 |
| 罚息管理 | `overdue_penalty` | 罚息单 | 关联合同、逾期本金、罚息天数 |
| 黑名单管理 | `blacklist` | 黑名单 | 人员姓名、身份证号、列入原因 |
| 报表统计 | `report` | 报表 | 报表名称、统计周期、放款总额 |
| 内审稽核 | `internal_audit` | 审计单 | 审计范围、审计日期、抽样笔数 |

## 催收批量交班

催收组交班不再逐期点派：班长在「催收交班台」按同一合同勾入若干账期（可直接填催收单号），
一次生成一本接班簿交给接班组；接班员在「接班工作台」核认交办日期与归属、认领欠款、
交接未办完的期次并提交催办。

- 还款记录已确认结清的一期不会派发，欠款账期继续保留应催余额。
- 任一笔有效欠款只能有一位当前办理人；交接时原承诺日期与承诺履历随明细保留。
- 原交班簿重开或重复提交只带回首次确认的分派单和仍缺签的事项，不新增明细。
- 夜班实收回写还款记录后，催收待办同步撤下已结清账期；跨班组未交出的一期拒绝提交催办。

接口（固定前缀，先于通用资源路由注册）：

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/api/handover/pool?contract=CONT-0009` | 催收簿勾选池，标记可派发与结清 |
| POST | `/api/handover/batches` | 成批生成接班簿（`collection_ids` / `repayment_ids`） |
| POST | `/api/handover/batches/{id}/reopen` | 重开原交班簿 |
| POST | `/api/handover/items/{id}/claim` | 核认交办日期与归属并认领 |
| POST | `/api/handover/items/{id}/transfer` | 交接当前办理人，保留原承诺 |
| POST | `/api/handover/items/{id}/return` | 接力班员退回交班组，置跨班组未交出 |
| POST | `/api/handover/batches/{id}/hand-back` | 交班组补交退回的期次 |
| POST | `/api/handover/batches/{id}/followup` | 提交催办，生成催收待办 |
| POST | `/api/handover/receipts/writeback` | 夜班实收回写并撤下结清待办 |
| GET | `/api/handover/workbench` | 接班工作台：批次、已领期次、缺签与冲突 |

## 约定

- 全部模块共享`frontend/src/views/WorkbenchView.vue|tsx`和一套资源路由。
- 每个模块仍保留独立`backend/app/services/<模块>.py`；纯前端保留
  `frontend/src/domain/<模块>.ts`，用于承载各模块的业务规则。
- 列表接口统一返回 `{ items, total, page, size }`，动作接口统一返回 `{ ok, message }`。
- 状态流转只允许在 `app/services` 里改，路由层不做业务判断。
