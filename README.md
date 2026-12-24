# CiteFlow

CiteFlow 是一个面向售后客服场景的可溯源知识助手。它把政策检索、订单查询、
回答生成、人工确认和工单持久化串联成一条可运行、可检查、可重复评测的流程。

> 项目中的政策与订单均为合成演示数据，不代表任何真实企业。当前回答生成器是
> 确定性模板；检索使用真实中文嵌入模型。项目没有训练或微调大语言模型。

![引用回答与执行轨迹](artifacts/cited-answer-trace.png)

## 目标与边界

直接让语言模型回答客服问题，存在四个工程问题：

1. 无法确认答案来自哪条政策；
2. 不知道某个订单的真实状态；
3. 可能在未经确认时执行写操作；
4. 更换检索策略后，难以判断效果是否真的改善。

CiteFlow 的解决方式是：先用关键词和语义两路搜索找到政策片段，再按需查询只读订单，
把依据和步骤返回页面；创建工单则先提出建议，收到明确确认后才写入数据库。

## 已实现能力

- 政策 Markdown 切块：5 份合成文档，共 17 个知识片段；
- BM25 关键词召回与 `bge-small-zh-v1.5` 语义召回；
- Reciprocal Rank Fusion（RRF）合并两路排名；
- LangGraph 四节点流程：理解、检索、条件查询订单、生成；
- 每个回答返回引用片段、检索分数和执行轨迹；
- 只读订单工具与“建议工单 → 用户确认 → 写入”的控制边界；
- FastAPI 接口与 React/Vite 页面；
- Redis 普通问答缓存；
- MySQL 工单持久化与重复确认去重；
- Docker Compose 管理四个服务及命名数据卷；
- 25 个固定问题的离线评测脚本与 14 项后端自动化测试。

## 已运行结果

合成知识库包含 5 份文档、17 个片段。`evaluation/cases.json` 包含 25 个问题，
其中 23 个事实题标注了预期来源文档。

| 检索方式 | Recall@5（23 题） | MRR@5 |
|---|---:|---:|
| BM25 关键词 | 91.30%（21/23） | 0.8297 |
| `bge-small-zh-v1.5` 向量 | 95.65%（22/23） | 0.8696 |
| BM25 + 向量 + RRF | 100.00%（23/23） | 0.8804 |

同一版本的验证结果：

- 工具与动作路由准确率：100%（25/25）；
- 有效引用覆盖率：100%（23/23）；
- 后端自动化测试：14 项通过；
- React 生产构建与浏览器端到端检查通过；
- 同一问题首次未命中 Redis、第二次命中；
- 删除并重建全部容器后，MySQL 中已有工单仍可查询。

这些结果只证明固定小型合成集上的实现与回归能力，不能外推到真实业务流量。
指标定义与原始结果分别见 [评测说明](backend/evaluation/README.md) 和
[summary.json](backend/evaluation/summary.json)。

## 快速启动

要求：Docker Desktop 正常运行，并已启用 WSL 2 或等效的 Linux 容器环境。

```powershell
cd C:\Users\mahua\Documents\Codex\2026-12-15\w\outputs\citeflow
docker compose up -d --build
docker compose ps
```

服务入口：

| 地址 | 用途 |
|---|---|
| `http://localhost:8080` | React + Nginx 页面 |
| `http://localhost:8080/health` | 经 Nginx 代理的健康检查 |
| `http://localhost:8000/docs` | FastAPI 交互式接口文档 |
| `localhost:3306` | MySQL，仅绑定本机回环地址 |
| `localhost:6379` | Redis，仅绑定本机回环地址 |

打开页面后可以先试：

- `订单 A1001 的耳机可以无理由退货吗？`
- `订单 A1002 刻字款能无理由退款吗？`
- `快递显示签收，但我没有收到怎么办？`
- `请帮我转人工客服处理。`

停止服务但保留数据库：

```powershell
docker compose down
```

`down` 会删除容器与项目网络，但不会删除命名数据卷。不要执行 `docker compose down -v`，
除非确定要删除 MySQL、Redis 和模型缓存的全部卷数据。

### 镜像来源

构建阶段默认通过 `docker.1ms.run` 拉取官方基础镜像，便于 Docker Hub 直连不稳定的
网络使用。网络可直连时，将 `.env` 中的 `IMAGE_REGISTRY` 改为 `docker.io`；这只改变
镜像来源，不改变应用代码。构建完成后，运行本身不依赖该镜像站。

## 本地开发

后端要求 Python 3.12。以下命令从项目根目录执行：

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e "backend[dev]"
Set-Location backend
..\.venv\Scripts\python.exe -m pytest -q
..\.venv\Scripts\python.exe -m ruff check app tests evaluation
```

启动不依赖容器的开发服务：

```powershell
$env:EMBEDDING_BACKEND = "fastembed"
$env:HF_ENDPOINT = "https://hf-mirror.com"
$env:LLM_PROVIDER = "deterministic"
..\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000
```

前端要求 Node.js 22 或更高版本：

```powershell
Set-Location frontend
npm install
npm run dev
npm run build
```

本地前端开发服务器把 `/api` 与 `/health` 代理到 `127.0.0.1:8000`。

## 配置

Compose 内置了仅供演示的默认数据库口令，可直接启动。需要覆盖时：

```powershell
Copy-Item .env.example .env
```

主要环境变量：

| 变量 | 默认值 | 作用 |
|---|---|---|
| `EMBEDDING_BACKEND` | `fastembed` | `fastembed` 为真实语义检索；`hash` 仅用于离线测试 |
| `FASTEMBED_MODEL` | `BAAI/bge-small-zh-v1.5` | 中文嵌入模型 |
| `LLM_PROVIDER` | `deterministic` | 当前可复现的回答生成器 |
| `DATABASE_URL` | Compose 自动提供 | FastAPI 的异步 MySQL 连接 |
| `REDIS_URL` | Compose 自动提供 | 普通问答缓存 |
| `IMAGE_REGISTRY` | `docker.1ms.run` | 构建时基础镜像来源 |

代码包含可选 Ollama 适配器，但尚未完成真实 LLM 生成的质量与引用约束验收，因此
默认镜像不启用它，也不把模板输出描述为真实大模型效果。`.env` 不应提交到 Git。

## 项目结构

```text
citeflow/
├─ backend/
│  ├─ app/                 FastAPI、检索、LangGraph、存储与缓存
│  ├─ data/                合成政策与订单
│  ├─ evaluation/          固定问题、评测脚本与结果
│  ├─ tests/               单元测试与接口测试
│  ├─ Dockerfile
│  ├─ requirements.lock    容器运行时依赖锁定版本
│  └─ pyproject.toml
├─ frontend/
│  ├─ src/                 React 页面
│  ├─ scripts/ui-smoke.mjs 浏览器端到端检查
│  ├─ Dockerfile
│  └─ nginx.conf
├─ docs/
│  ├─ ARCHITECTURE.md      组件边界、数据流与取舍
│  ├─ DEVELOPMENT_LOG.md  目标、决策、搭建路径、效果与生产差距
│  ├─ VERIFICATION.md      测试与验收证据
│  ├─ DOCKER_VERIFICATION.md
│  ├─ DEMO_GUIDE.md        两分钟演示脚本
│  ├─ PROJECT_PRIMER.md    大一学生可懂的入门说明
│  ├─ LEARNING_ROADMAP.md  先修知识与阅读顺序
│  └─ PROJECT_QA.md        项目工程问答库与资料来源
├─ learning-hub/            可选离线学习导航页
├─ bookmarks/               可选浏览器书签导入文件
├─ artifacts/               浏览器验收截图
├─ compose.yaml
├─ .env.example
└─ LICENSE
```

## 文档入口

- 第一次接触项目：[一页速懂](docs/PROJECT_PRIMER.md)
- 准备修改代码：[学习路线](docs/LEARNING_ROADMAP.md)
- 理解系统设计：[架构与取舍](docs/ARCHITECTURE.md)
- 查看如何一步步做成：[开发与决策记录](docs/DEVELOPMENT_LOG.md)
- 查看实测结果：[验收记录](docs/VERIFICATION.md)
- 演示与口头说明：[演示指南](docs/DEMO_GUIDE.md)
- 深入问题与回答：[工程问答库](docs/PROJECT_QA.md)

## 生产环境差距

当前版本是单机演示系统，不应直接暴露到公网或接入真实业务。上线前至少还需要身份认证、
租户与角色隔离、细粒度工具授权、密钥管理、TLS、限流、审计、引用到原句的事实性校验、
真实模型评测、文档版本与索引原子更新、数据库迁移、备份恢复、监控告警和高可用部署。
详细差距及风险见 [开发记录](docs/DEVELOPMENT_LOG.md#生产环境差距)。

## 许可证

[MIT License](LICENSE)
