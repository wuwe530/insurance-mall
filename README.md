# 安心保 · 保险智能客服与保险商城

一个面向保险业务场景的全栈演示项目：前端提供保险商城与智能顾问页面，后端 `agent-service` 基于 FastAPI + LangGraph 提供多轮对话、意图路由、保险方案推荐、条款 RAG 检索与会话管理，`deploy` 提供 PostgreSQL、Milvus 等基础设施的 Docker Compose 编排。

> 当前定位是教学/演示项目。`agent-service` 已完成产品查询、会话管理、SSE 对话、方案确认与条款检索；前端的登录和投保流程为演示实现，部分业务接口（订单、保单、理赔等）不在本仓库范围内。

## 整体架构

```text
┌─────────────────────────────┐
│ frontend                    │
│ React + Ant Design + Vite   │
│ 商城 / 智能顾问 / 投保演示  │
└──────────────┬──────────────┘
               │ /api 代理
┌──────────────▼──────────────┐
│ agent-service               │
│ FastAPI + LangGraph         │
│ 意图路由 / 对话 / RAG / 方案 │
└───────┬───────────┬─────────┘
        │           │
┌───────▼──────┐ ┌──▼────────────────┐
│ PostgreSQL   │ │ Milvus             │
│ 会话/方案/块 │ │ 条款向量与稀疏索引 │
└──────────────┘ └───────────────────┘
        │
┌───────▼──────────────────────┐
│ 外部服务                      │
│ DeepSeek / DashScope / MinerU │
└──────────────────────────────┘
```

## 目录结构

```text
code/
├── agent-service/          # 智能客服后端（本项目核心）
│   ├── app/
│   │   ├── agents/         # LangGraph 编排、意图路由、子 Agent、工具
│   │   ├── modules/        # 聊天、会话、产品、保险方案
│   │   ├── rag/            # MinerU 解析、切分、Milvus 检索
│   │   ├── infra/          # 数据库、Checkpointer
│   │   └── main.py         # FastAPI 入口与生命周期
│   ├── scripts/            # RAG 知识库构建脚本
│   ├── data/raw/           # 保险条款与费率表 PDF
│   ├── notebooks/          # LangChain / RAG 学习笔记
│   └── pyproject.toml
├── frontend/               # React 商城与智能顾问前端
└── deploy/                 # PostgreSQL / Milvus / MinIO / Attu 编排
```

## 核心功能

- **保险商城**：按医疗、重疾、寿险、意外分类浏览产品，查看保费、保障人群、亮点与条款来源。
- **智能顾问**：SSE 流式对话，多会话管理，历史消息回放，条款引用展示。
- **意图路由**：`recommendation_plan`、`claim`、`human_handoff`、`chitchat`、`fallback` 五类工作流。
- **方案推荐**：根据险种与预算查询候选产品，生成组合方案，经用户确认后写入 `insurance_plans`。
- **条款 RAG**：MinerU 解析 PDF，Markdown 层级切分父块/子块，Milvus 混合检索 + 重排，返回条款引用。
- **人在回路**：方案保存前通过 LangGraph `interrupt` 暂停，前端确认后以 `Command(resume=...)` 继续。
- **会话持久化**：会话元数据存 PostgreSQL，消息与 Graph 状态由 LangGraph Postgres Checkpointer 保存。

## 技术栈

| 层 | 技术 |
| --- | --- |
| 前端 | React 18、TypeScript、Ant Design 5、Vite 6 |
| 后端 | Python 3.14、FastAPI、Uvicorn、Pydantic v2 |
| Agent | LangChain 1.x、LangGraph 1.x、DeepSeek Chat |
| 数据库 | PostgreSQL 16、SQLAlchemy 2（asyncpg） |
| 向量库 | Milvus 3.0、langchain-milvus、DashScope Embedding |
| 文档解析 | MinerU |
| 基础设施 | Docker Compose、MinIO、etcd、Attu |

## 本地启动

### 1. 启动基础设施

```powershell
cd D:\develop\code\deploy
Copy-Item milvus\user.yaml.example milvus\user.yaml
docker compose up -d
```

`deploy/milvus/user.yaml` 含 Milvus 重排模型使用的 DashScope 密钥，已加入 `.gitignore`。首次启动前请把示例文件中的 `your-dashscope-key` 替换为真实密钥。

默认端口：

- PostgreSQL：`5432`
- Milvus：`19530`
- MinIO：`9000` / 控制台 `9001`
- Attu：`3000`

首次创建数据卷时，`postgres/init` 下的 SQL 会自动执行，创建业务表、Agent 表并写入 12 个演示产品和演示用户。若数据卷已存在，初始化脚本不会重复执行。

### 2. 配置 agent-service

```powershell
cd D:\develop\code\agent-service
Copy-Item .env.example .env
```

在 `.env` 中填入真实的 DeepSeek、DashScope、MinerU 密钥，并确认数据库和 Milvus 地址。

### 3. 安装并启动后端

```powershell
cd D:\develop\code\agent-service
uv sync
python -m app.main
```

服务默认监听 `http://127.0.0.1:8001`，健康检查：

```powershell
Invoke-RestMethod http://127.0.0.1:8001/healthy
```

> Windows 下 psycopg 异步连接必须使用 `SelectorEventLoop`。`python -m app.main` 已内置该事件循环；如果直接用 uvicorn 命令启动，请使用：
>
> ```powershell
> uvicorn app.main:app --loop app.main:selector_event_loop
> ```
>
> 或使用 `--reload`，它会走子进程模式并自动选择 `SelectorEventLoop`。

### 4. 启动前端

```powershell
cd D:\develop\code\frontend
npm install
npm run dev
```

访问 `http://localhost:5173`。开发环境会把 `/api` 代理到 `127.0.0.1:8001`，可通过 `frontend/.env.local` 覆盖 `VITE_BACKEND_HOST` 和 `VITE_BACKEND_PORT`。

### 5. 构建 RAG 知识库（可选）

确保 `agent-service/data/raw/kb` 下有与产品 `clause_name` 同名的 PDF，然后执行：

```powershell
cd D:\develop\code\agent-service
python scripts/ingest_rag.py
```

脚本会逐产品解析 PDF、优化 Markdown、切分父子块，并将子块写入 Milvus、父块写入 PostgreSQL。首次运行前需保证 Milvus 和 DashScope 可用。

## 配置项

`agent-service/.env` 主要变量：

| 变量 | 说明 |
| --- | --- |
| `APP_NAME` / `APP_HOST` / `APP_PORT` | 应用名称、监听地址和端口 |
| `APP_DEBUG` | FastAPI Debug 模式 |
| `LOGGING_LEVEL` | 日志级别，默认 `INFO` |
| `DB_HOST` / `DB_PORT` / `DB_NAME` / `DB_USER` / `DB_PASSWORD` | PostgreSQL 连接配置 |
| `DEEPSEEK_API_KEY` | DeepSeek 模型密钥 |
| `CHAT_MODEL` | 对话模型名称 |
| `DASHSCOPE_API_KEY` | DashScope Embedding 密钥 |
| `DASHSCOPE_BASE_URL` | DashScope 服务地址（可选） |
| `MINERU_TOKEN` | MinerU 文档解析 Token |
| `MILVUS_HOST` / `MILVUS_PORT` | Milvus 地址 |

`deploy/docker-compose.yml` 还支持通过环境变量覆盖 PostgreSQL、MinIO、Milvus 的端口和账号密码。

## API 概览

所有业务接口以 `/api/v1` 为前缀；除健康检查外，聊天与会话接口通过 `x-user-id` 请求头识别演示用户。

### 健康检查

```http
GET /healthy
```

### 产品

```http
GET /api/v1/products?category=medical
GET /api/v1/products/candidates?categories=medical&categories=accident&premium_min=500
```

`category` 可选值：`medical`、`critical_illness`、`life`、`accident`。

### 会话

```http
POST   /api/v1/chat-threads
GET    /api/v1/chat-threads
PATCH  /api/v1/chat-threads/{thread_id}
DELETE /api/v1/chat-threads/{thread_id}
GET    /api/v1/chat-threads/{thread_id}/messages
```

创建会话请求体：

```json
{"title": "保险咨询"}
```

### 对话（SSE）

```http
POST /api/v1/chat
Content-Type: application/json
x-user-id: 1
```

首次提问：

```json
{
  "thread_id": "4dc27207-8974-4216-b1ee-02a048a906e0",
  "message": "你好，我想了解重疾险"
}
```

确认/拒绝方案时：

```json
{
  "thread_id": "4dc27207-8974-4216-b1ee-02a048a906e0",
  "decision": {"action": "approve"}
}
```

SSE 事件：

| event | data | 说明 |
| --- | --- | --- |
| `message` | 纯文本 | 模型增量或完整回复 |
| `additional_info` | JSON | 条款引用，如 `{"ref-001": {...}}` |
| `interrupt` | JSON | 方案确认中断，含 `plan`、`confirm_info`、`action` |
| `done` | `[DONE]` | 本轮结束 |

## RAG 处理流程

1. MinerU 将保险条款 PDF 解析为 Markdown。
2. DeepSeek 修正 Markdown 标题层级和表格错乱。
3. `MarkdownHeaderTextSplitter` 按标题切分父块，保存到 `parent_chunks`。
4. `RecursiveCharacterTextSplitter` 将父块切成子块，并在正文前拼接章节路径。
5. 子块写入 Milvus，同时建立 dense 向量和 BM25 sparse 索引。
6. 检索时按产品过滤，混合召回后用 `gte-rerank-v2` 重排，再按 `parent_id` 回查父块。
7. 工具通过自定义事件把引用信息推送给前端，并在对话结束后写回 Graph 状态。

## 数据库与持久化

- 业务表与 Agent 表由 `deploy/postgres/init/01-init-biz-schema.sql`、`02-init-agent-schema.sql` 初始化。
- 会话消息由 `AsyncPostgresSaver` Checkpointer 保存，首次启动时自动创建 checkpoint 相关表。
- `chat_threads` 保存会话元数据；`parent_chunks` 保存 RAG 父块；`insurance_plans` / `insurance_plan_items` 保存推荐方案。
- 项目当前没有 Alembic 迁移；修改表结构时需要同步维护初始化 SQL，或自行引入迁移工具。

## 部署说明

`deploy/docker-compose.yml` 目前只编排基础设施，不包含后端和前端应用容器：

```powershell
cd D:\develop\code\deploy
docker compose up -d
```

前端提供了 `frontend/Dockerfile`，可单独构建：

```powershell
cd D:\develop\code\frontend
docker build -t insurance-frontend .
docker run -p 5173:80 -e BACKEND_HOST=host.docker.internal -e BACKEND_PORT=8001 insurance-frontend
```

生产部署时建议补充 `agent-service` 的 Dockerfile，并把前端、后端、基础设施放到同一 Compose 网络。

## 已知限制与注意事项

- `x-user-id` 目前是演示用的用户标识，不是正式鉴权；生产环境应改为 JWT / 网关鉴权，不能信任客户端传入的用户 ID。
- 前端登录为本地演示会话（`localStorage`），不调用真实登录接口。
- 前端包含投保演示页，但订单、保单、理赔等业务接口不在本仓库的 `agent-service` 中实现。
- `agent-service` 目前没有自动化测试；接入真实环境前建议补充接口测试和 Graph 节点测试。
- `.env` 含真实密钥时不要提交到 Git；本仓库已通过 `.gitignore` 排除 `.env`、`.venv`、`node_modules`、构建产物和缓存。
- Milvus 不可达时 `app.rag` 初始化会失败，应用启动会中止；部署前先确认 PostgreSQL 与 Milvus 均可用。
