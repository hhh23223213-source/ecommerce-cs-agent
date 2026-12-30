# 澄舟售后后端（FastAPI + SQLite + qwen4-max）

## 启动

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements.txt
copy .env.example .env     # 填入 LLM_API_KEY
.\.venv\Scripts\python -m app.seed --embed
.\.venv\Scripts\python -m uvicorn app.main:app --host 127.0.0.1 --port 8010
```

在仓库根目录可用封装脚本：`npm run seed`、`npm run backend`、`npm run test:backend`、`npm run dev:all`。

- 接口文档：<http://127.0.0.1:8010/docs>
- 健康检查：`GET /api/v1/health`（返回模型与开关状态，不包含密钥）
- 数据库：`backend/data/chengzhou.db`（SQLite WAL），可由 `DATABASE_URL` 覆盖为 MySQL / PostgreSQL
- 首次启动空库会自动建表并导入 `seed/seed.json`；`python -m app.seed --embed` 会重建并生成切片向量

## 测试

```bash
.venv/Scripts/python -m pytest -q        # 47 个用例，全部离线（真实 LLM 被替换为规则/FakeLLM）
```

覆盖：登录与角色边界、订单 / 工单归属（不存在泄露）、规则引擎各分支与规则开关、混合检索阈值与草稿隔离、完整对话（未激活 → 提交申请 → 转人工升级原工单）、退款催办幂等、质量问题转人工与复用、工单 API 幂等、知识库上传 / 索引 / 停用、指标对账、演示重置、LLM 意图理解与回复校验 / 回退。

## 关键文件

| 文件 | 说明 |
| --- | --- |
| `app/agent/flow.py` | 确定性编排（8 类工具、4 种资格结论、工单草稿、工具轨迹） |
| `app/agent/policy.py` | 规则引擎（拆封 / 激活 / 超期 / 香氛 / 质量 / 未签收） |
| `app/agent/compose.py` | LLM 受控改写与 `validate_reply` 校验（不通过回退模板） |
| `app/agent/understand.py` | 意图理解（JSON 输出 + 正则回退） |
| `app/agent/llm.py` | OpenAI 兼容客户端（`enable_thinking=false`，超时重试） |
| `app/rag/retrieval.py` | 关键词 0.74 + 向量 0.62 的混合检索 |
| `app/services/chat.py` | 会话编排、工单升级 / 复用、落库与审计 |
| `app/services/tickets.py` | 工单生命周期与幂等 |
| `app/services/knowledge.py` | 切分、向量化、状态流转、检索测试 |

更完整的接口契约、数据库表、Prompt 与校验规则见 [`../docs/后端对接说明.md`](../docs/后端对接说明.md)。
