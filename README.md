# 澄舟售后 · 电商售后客服 Agent（全栈版）

> 模拟商城「栖岸优选」的售后客服 Agent：消费者端 / 客服工作台 / 运营管理三端，  
> **Vue 3 + TypeScript 前端**，**FastAPI + SQLAlchemy + SQLite 后端**，接入 **qwen4-max**（阿里云百炼 OpenAI 兼容接口）与 **text-embedding-v4**。

![消费者端对话](docs/screenshots/02-eligible-decision.png)

## 1. 快速开始

### 1.1 启动后端（FastAPI，默认 `127.0.0.1:8010`）

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements.txt
copy .env.example .env        # 填入 LLM_API_KEY（阿里云百炼）
.\.venv\Scripts\python -m app.seed --embed   # 建库 + 导入种子数据 + 为 18 个知识切片生成向量
.\.venv\Scripts\python -m uvicorn app.main:app --host 127.0.0.1 --port 8010
```

也可以回到仓库根目录用脚本（自动定位 `backend/.venv`）：

```bash
npm run seed          # = python -m app.seed --embed
npm run backend       # = uvicorn app.main:app --port 8010
npm run dev:all       # 同时启动后端(8010) 与前端(5173)
```

- 首次启动若数据库为空，会自动建表并导入种子数据（并尝试生成向量）。
- 交互式接口文档：<http://127.0.0.1:8010/docs>
- 健康检查：<http://127.0.0.1:8010/api/v1/health>（只暴露 host / 模型名，不返回密钥）

### 1.2 启动前端（Vite，默认 `127.0.0.1:5173`）

```bash
npm install
npm run dev          # 开发模式，/api 代理到 http://127.0.0.1:8010
npm run build && npm run preview   # 生产构建（preview 同样代理 /api）
```

打开 <http://127.0.0.1:5173/portal/chat>。前端按区域自动换取演示令牌，**无需手动登录**：

| 区域 | 路由 | 后端角色 | 演示账号 | 密码 |
| --- | --- | --- | --- | --- |
| 消费者端 | `/portal/chat`、`/portal/orders`、`/portal/tickets` | `customer`（林知夏） | `linzhixia` | `demo1234` |
| 客服工作台 | `/workbench` | `agent`（周予安） | `zhouyuan` | `demo1234` |
| 运营管理 | `/admin`、`/admin/knowledge`、`/admin/rules`、`/admin/audit` | `admin`（沈砚） | `shenyan` | `demo1234` |

> 也可以直接调用 `POST /api/v1/auth/login`（用户名 + 密码，PBKDF2 校验后签发 JWT）。  
> 演示免登录依赖 `DEMO_AUTH_ENABLED=true`，上线前请关闭并使用正式登录。

**演示前重置**：工作台左下角「重置演示数据」→ `POST /api/v1/admin/demo/reset`，清空 SQLite 并用种子快照重建（含重新向量化）、页面自动刷新。

## 2. 页面与功能

**消费者端（3 页）**

- 在线售后 `/portal/chat`：快捷提问、选项按钮、订单选择器；消息下可展开「依据与执行过程」（政策引用 + 8 类工具 + 大模型生成步骤）；转人工后与工作台共用同一工单消息线程；新会话展示引导卡片；4 秒轮询同步人工接管 / 回复 / 解决。
- 我的订单 `/portal/orders`：订单列表、商品明细、金额、物流轨迹、售后记录、关联工单。
- 我的工单 `/portal/tickets`：本人工单与完整对话；后端对消费者隐藏内部备注。

**客服工作台 `/workbench`（1 页，三栏）**

- 队列：按状态筛选、搜索、紧急度 / SLA 排序、未读红点、5 秒轮询。
- 会话线程：接管（`assignedTo=当前客服`）→ 常用回复 → 发送回复 → 内部备注 → 标记已解决 / 重新打开。
- 上下文栏：交接摘要、规则预判、订单与物流、政策依据、工具轨迹、内部备注。

**运营管理（4 页）**

- 数据看板 `/admin`：近 7 / 14 天指标、趋势图、意图 / 工具排行、待处理工单与待发布文档；所有数字来自 `GET /admin/metrics/overview`。
- 知识库 `/admin/knowledge`：文档列表、切片预览、上传并切分（`索引中`）→「完成索引并生效」（生成 embedding）→ 停用 / 重新启用；**检索测试**调用后端混合检索并显示是否命中向量。
- 售后规则 `/admin/rules`：11 条规则与开关；停用 `R-DIGI-01` 后，已激活耳机的预判立即由「初步不符合」变为「初步符合」。
- 工具审计 `/admin/audit`：工具调用、转人工、安全拦截实时追加（5 秒刷新），可筛选、搜索、导出 CSV；`Ctrl/⌘ K` 全局搜索。

## 3. 架构

```text
Vue 3 SPA (Pinia: catalog / tickets / chat / ui)
   │  src/api/client.ts  — 按角色缓存 JWT、401 自动换票、统一 ApiError
   │  HTTP  /api/v1  (Vite 代理 → 127.0.0.1:8010)
FastAPI 路由层  app/api/v1/*
   ├── auth / bootstrap / orders / tickets / after-sales / chat
   └── admin: knowledge / rules / audit / metrics / demo reset
应用服务层  app/services/*
   ├── chat.py       会话编排：理解 → 工具与规则 → 工单幂等 → 受控生成 → 落库/追踪/审计
   ├── tickets.py    工单生命周期（幂等创建、接管、回复、备注、解决、重开）
   ├── knowledge.py  切分、向量化、状态流转、混合检索
   ├── orders.py / rules.py / analytics.py / audit.py
Agent 层  app/agent/*
   ├── understand.py   LLM 意图/槽位 JSON（+ 正则回退）
   ├── flow.py         确定性编排（8 工具、4 种资格结论、11 条可开关规则）
   ├── policy.py       规则引擎（纯函数、可复现、不调用模型）
   ├── compose.py      LLM 仅改写回复；validate_reply 校验不通过则回退模板
   └── llm.py          qwen4-max / text-embedding-v4（OpenAI 兼容，超时重试）
RAG 层  app/rag/*
   ├── retrieval.py    关键词 0.74 阈值 + 向量余弦 ≥ 0.62 → (0.74, 0.96]，双命中 +0.02
   └── embeddings.py   查询向量缓存；服务不可用时自动退化为关键词检索
SQLite (backend/data/chengzhou.db, WAL)  ←→  SQLAlchemy 2.0（21 张表）
```

### 3.1 后端目录

```text
backend/
├── app/
│   ├── main.py            FastAPI 入口、CORS、统一错误体 {"error": {"code", "message"}}
│   ├── seed.py            建库 + 导入 seed/seed.json（可 --embed）
│   ├── models.py          21 张表（见 §5）
│   ├── schemas.py         请求体校验（Pydantic v2）
│   ├── core/              config / db / security(JWT+PBKDF2) / clock / errors
│   ├── agent/             llm, understand, intent, flow, policy, compose, data
│   ├── rag/               retrieval, embeddings
│   ├── services/          chat, tickets, knowledge, orders, rules, analytics, audit, serializers
│   └── api/v1/            auth, portal, orders, chat, after_sales, tickets, knowledge, rules, audit, admin
├── seed/seed.json         由前端原始演示数据导出的种子快照（商品 6 / 订单 9 / 工单 6 / 文档 6 / 规则 11 / 28 天指标）
├── tests/                 47 个 pytest 用例（API、规则、检索、LLM 校验与回退）
├── requirements.txt / .env.example
└── data/                  SQLite 文件（运行时生成，已 gitignore）
```

### 3.2 受控 Agent 的一次回复

以「未激活」为例（实测约 2 秒，其中 `qwen4-max` 改写约 1.8 秒）：

1. **输入护栏**：提示注入正则命中 → 不调用任何业务工具，写 `kind=security` 审计并返回拒绝话术。
2. **意图理解**：`understand_intent` 让模型输出固定 JSON（8 类意图 + `after_sales_type`）；选项作答 / 待确认答案 / 注入等场景跳过模型；模型失败或输出非法 → 正则回退（`source=rules-fallback`）。
3. **确定性执行**：`run_agent_flow` 查询本人订单与物流、检索已生效政策、运行规则引擎；每一步产出结构化 `ToolTrace`。规则引擎输出 `decision / eligible / reasonCodes / ruleCodes / explanation`，模型无权更改。
4. **工单与转人工**：工单按幂等键写入；若会话已有进行中的工单，再要求转人工会**升级原工单**（`handoff=true`、优先级提高）而非重复建单。
5. **受控生成**：`compose_reply` 只把「事实包 + 参考回复 + 政策引用」交给模型改写；`validate_reply` 校验：
   - 必须保留工单号、金额（`¥x,xxx.xx`）、时间（`MM-DD HH:mm`）、结论词（初步符合 / 初步不符合 / 需补充信息 / 需人工审核）、「最晚」「48 小时 / 7 天 / 168 小时」等时限、转人工与工单说明；
   - 拒绝「已到账 / 已退款 / 保证 / 一定能」等未授权承诺（否定语境如「不代表退款已到账」放行）；
   - 限制长度与 Markdown，缺失追问问号直接拒绝。
   校验失败或调用失败 → 回退规则模板，同时在证据里留下 `llm_generate` 失败轨迹与原因。
6. **落库与追踪**：消息写入 `messages` / `ticket_messages`，工具轨迹写入 `tool_traces`，创建工单 / 转人工 / 资格预判 / 安全拦截写入 `audit_events`。

### 3.3 混合检索（RAG）

- 仅检索 `status = 已生效` 的文档切片（草稿 `k-promo` 永不参与）。
- 关键词分：术语命中 + 分类加权，`0.55 + 0.44 × (1 − e^(−raw/8))`，保留 0.74 阈值。
- 向量分：`text-embedding-v4`（1024 维）余弦相似度 ≥ 0.62 才计入，映射到 `[0.74, 0.96]`；关键词与向量同时通过再加 0.02（封顶 0.97）。
- 查询向量带 LRU 缓存（256 条）；Embedding 接口不可用时自动只走关键词，不影响回复。
- 实测：`耳机 拆封 还能退吗` → `d-2.1（0.93）`、`r-3.1（0.89）`；只出现在草稿里的「赠品 折抵 价保」→ 无命中。

## 4. API 一览（前缀 `/api/v1`）

| 方法 | 路径 | 角色 | 说明 |
| --- | --- | --- | --- |
| POST | `/auth/login` | 公开 | 用户名密码登录，返回 JWT |
| POST | `/auth/demo-session` | 公开 | 演示环境按角色换取令牌（受 `DEMO_AUTH_ENABLED` 控制） |
| GET | `/auth/me`、`/auth/demo-accounts` | 登录 / 公开 | 当前用户、演示账号提示 |
| GET | `/bootstrap/portal` | customer | 顾客端首屏：档案、商品、本人订单、本人工单 |
| GET | `/bootstrap/staff` | agent/admin | 工作区首屏：档案、全部订单/工单、知识库、规则、审计、检索元数据 |
| GET | `/orders`、`/orders/{id}`、`/orders/{id}/logistics` | 登录 | 顾客仅本人（越权返回 404），客服可看全部 |
| GET | `/chat/sessions/active`、`POST /chat/sessions` | customer | 获取 / 新建会话（新建会停用旧会话） |
| POST | `/chat/sessions/{id}/messages` | customer | 发送消息并获取 Agent 回复（可带 `selectedChoiceLabel` / `forceIntent` / `orderId`） |
| POST | `/after-sales/eligibility-check` | 登录 | 直接调用确定性规则引擎（不经过 LLM） |
| GET | `/tickets`、`GET /tickets/{ref}` | 登录 | 顾客仅本人且不含内部备注；客服按状态 / 关键词筛选 |
| POST | `/tickets` | 登录 | 创建工单，支持 `Idempotency-Key` 请求头；重复未关闭工单返回原单（200） |
| POST | `/tickets/{id}/read` `/takeover` `/messages` `/notes` `/resolve` `/reopen` | agent/admin | 已读、接管、回复（须先接管）、内部备注、解决、重开 |
| GET/POST | `/admin/knowledge/documents` | agent 读 / admin 写 | 文档列表（含切片是否已向量化）、上传并切分（`索引中`） |
| POST/PATCH | `/admin/knowledge/documents/{id}/index`、`/documents/{id}` | admin | 生成 embedding 并生效、停用 / 启用 |
| GET | `/admin/knowledge/search?q=&top_k=` | agent/admin | 混合检索测试（返回 `threshold / hybrid / hits`） |
| GET/PATCH | `/admin/rules`、`/admin/rules/{id}` | agent 读 / admin 写 | 规则列表与开关（立即影响后续预判，写审计） |
| GET | `/admin/audit?kind=&q=&limit=` | agent/admin | 审计事件（追加写） |
| GET | `/admin/metrics/overview?days=7\|14` | agent/admin | 看板全量数据（summary / trend / intents / tools / today） |
| POST | `/admin/demo/reset` | agent/admin | 重建 SQLite 并重新向量化（演示重置） |
| GET | `/health`、`/meta` | 公开 | 服务状态（不含密钥）、规则与检索元数据 |

错误统一为 `{"error": {"code": "...", "message": "..."}}`，前端 `ApiError` 直接展示 `message`。

## 5. 数据库（SQLite，21 张表）

`users`、`customers`、`products`、`orders`、`order_items`、`logistics`、`logistics_events`、`after_sales`、`tickets`、`ticket_messages`、`ticket_notes`、`conversations`、`messages`、`tool_traces`、`knowledge_documents`、`knowledge_chunks`（含 `embedding` JSON 与 `embedding_model`）、`policy_rules`、`audit_events`、`daily_metrics`、`intent_metric_snapshots`、`tool_metric_snapshots`。

- 金额列使用 `Numeric(10,2)`（SQLAlchemy `Decimal`），API 序列化为两位小数。
- 密码只保存 PBKDF2-SHA256 哈希；日志不输出密钥与完整手机号。
- 种子数据：5 位客户、6 件商品、9 笔订单、6 张工单（含完整对话 / 轨迹 / 依据）、6 篇文档（18 个切片，其中 1 篇草稿）、11 条规则、12 条审计、28 天运营指标。
- 库存 / 演示时间：`seed.json` 的历史快照时间为 2026-12-29；新对话按真实东八区时间写入。

## 6. 校验结果（2026-12-30）

| 项目 | 结果 |
| --- | --- |
| `npm run test:backend`（pytest） | **47 passed**（认证与越权、规则引擎、检索、完整对话/人工流程、工单幂等、知识库生命周期、规则开关、指标对账、LLM 理解/改写校验/网络故障回退） |
| `npm test`（Vitest） | **14 passed**（格式化与展示映射、API 客户端：按角色令牌、401 续期、错误归一、断网提示） |
| `npm run type-check` | 通过（TS strict） |
| `npm run build` | 通过 |
| `npm run lint`（设计静态检查） | 0 FAIL，28 条 WARN（人工核对：弹层阴影、kicker 命名、等宽只用于代码类内容等） |
| design `inspect.mjs`（1440 / 768 / 390） | 8 条路由 **0 FAIL / 0 WARN** |
| 真实浏览器端到端（Chrome + 真实 qwen4-max） | **27 / 27**：未激活 → 初步符合（证据含 `qwen4-max`）→ 提交退货申请 → 转人工（升级原工单）→ 接管 / 回复 / 备注 → 顾客端轮询看到人工回复 → 顾客追问 → 解决 → 新会话；看板 7/14 天切换；知识库混合检索；规则停用即时生效；审计实时追加；控制台 0 错误 |

## 7. 与设计文档 MVP 对照

| 设计文档要求 | 实现情况 | 说明 |
| --- | --- | --- |
| 消费者端：对话、订单、工单、转人工 | ✅ | 3 个页面 + 结构化卡片 + 证据面板 |
| 客服工作台：队列、接管、回复、备注、摘要、轨迹、依据 | ✅ | 三栏、移动端单栏切换 |
| 运营管理：看板、知识库、规则、审计 | ✅ | 指标来自 SQLite；审计追加写 |
| 受控 Agent + 确定性规则 | ✅ | LLM 仅做意图理解与受控改写；规则 / 工具 / 工单全部确定性执行 |
| 8 类工具 + 权限 / 归属校验 | ✅ | 工具在 `flow.py` 中执行并产出轨迹；越权订单号 / 工单号返回 404 或拒绝话术 |
| 售后资格规则（拆封、激活、超期、香氛、质量等） | ✅ | 4 种结论、11 条可开关规则，规则版本 `policy-2026.12` |
| RAG 知识库：切片、版本、引用、阈值、拒答 | ✅ | 混合检索（关键词 0.74 + 向量 0.62）；只查已生效文档；来源含版本 / 小节 / 分数 |
| 人工升级策略 | ✅ | 转人工 / 质量投诉 / 签收未收到自动建高优先级工单并附摘要、轨迹、依据 |
| 工单幂等 | ✅ | 数据库唯一幂等键（未关闭范围）+ `Idempotency-Key` |
| 工具审计 | ✅ | `tool_traces` 全量 + `audit_events`（工具 / 转人工 / 安全） |
| 数据库（原设计 MySQL / SQLite） | ✅（SQLite） | SQLAlchemy 模型可切 MySQL（`DATABASE_URL`）；未引入 Alembic 迁移 |
| 真实 LLM 接入 | ✅ | `qwen4-max` 经阿里云百炼 OpenAI 兼容接口；`enable_thinking=false` 保证交互时延 |
| Embedding / 向量检索 | ✅ | `text-embedding-v4`，向量存 `knowledge_chunks.embedding`（JSON）；未引入 Chroma / FAISS |
| SSE 流式输出 | ❌ | 当前为一次请求返回完整回复；前端用“思考中”状态与 4 秒轮询 |
| Redis / 限流 / 异步队列 | ❌ | 演示规模用不上；见 §8 |

## 8. 已知边界（演示与评审时主动说明）

1. **LLM 是「受控表达层」，不是自治代理**：不开放写工具给模型，不让模型改规则或资格结论；工具调用由确定性编排完成。好处是可复现、可审计、不会乱承诺退款到账。
2. **检索是混合打分而非重排模型**：没有 Cross-Encoder rerank、没有 ANN 索引；18 个切片的规模下暴力余弦足够，规模上来应换 pgvector / Chroma + 重排。
3. **SQLite 单机**：写并发靠 WAL；多实例部署需换 MySQL/PostgreSQL，并补充 Alembic 迁移。
4. **指标表是种子快照**：新对话会更新工单、审计与工具轨迹，但不会回写 28 天趋势表（真实系统应对接数仓或实时聚合）。
5. **无支付 / 退款写接口**：退款只读展示「退款处理中」，不承诺到账；催办走工单。
6. **认证**：`/auth/demo-session` 仅为本地演示便利，生产必须设置 `DEMO_AUTH_ENABLED=false`、替换 `JWT_SECRET`、使用正式登录与刷新令牌。
7. **无流式输出与限流**：可加 SSE 与网关限流；LLM 调用目前每轮最多 2 次（理解 + 改写），失败自动降级不阻塞对话。
8. **安全**：`.env` 与 `backend/data/*.db` 已加入 `.gitignore`，仓库不包含 API Key；请勿把 `.env` 提交到远端。

## 9. 文档与截图

- [`docs/后端对接说明.md`](docs/后端对接说明.md) — 后端模块、接口契约、前端替换点、LLM / RAG 细节与生产化清单。
- `docs/screenshots/` — 9 张实机截图：消费者对话、初步符合 + 证据、客服工作台、运营看板、知识库、售后规则、审计、移动端对话 / 工作台。

## 10. 常用命令

```bash
npm run dev:all        # 后端(8010) + 前端(5173)
npm run backend        # 仅后端（可加 -- --reload）
npm run seed           # 重建 SQLite 并重新向量化
npm run test:backend   # pytest（47 用例，不访问外网）
npm test               # Vitest（14 用例）
npm run type-check     # vue-tsc（TS strict）
npm run lint           # 设计静态检查
npm run build          # 生产构建
```
