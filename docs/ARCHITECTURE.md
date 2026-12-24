# 架构、数据流与设计取舍

## 系统边界

CiteFlow 处理合成客服政策和合成订单。系统提供四类能力：可追溯检索问答、只读订单查询、
确认后的工单写入，以及用于回归的固定评测。它不训练模型、不连接真实支付或退款系统，
也不替代人工审核。

## 运行视图

```mermaid
flowchart LR
    U[浏览器 React] -->|POST /api/chat| N[Nginx]
    N --> A[FastAPI]
    A -->|普通问答查缓存| R[(Redis)]
    A --> G[LangGraph]
    G --> Q[理解规则]
    Q --> S[BM25 + 向量召回]
    S --> F[RRF 融合]
    Q -->|存在订单号| T[只读订单工具]
    T --> L[回答组装]
    F --> L
    L --> A
    A -->|引用、轨迹、建议动作| U
    U -->|仅用户确认后| C[再次调用 /api/chat]
    C --> M[(MySQL 工单)]
```

Compose 还负责健康检查、依赖启动顺序、端口映射与命名数据卷。各组件不是平级并列：
React 只负责展示与收集用户动作；FastAPI 是请求边界；LangGraph 是流程层；检索与工具
提供事实；MySQL 与 Redis 分别承担持久化和短期缓存。

## 一次普通问答

以“订单 A1001 的耳机可以无理由退货吗？”为例：

1. React 向 `/api/chat` 发送问题与会话编号。
2. FastAPI 用会话、问题、嵌入后端、生成后端与语料指纹组成缓存键。第一次未命中 Redis。
3. LangGraph `understand` 节点用规则识别 `refund_return` 意图、提取 `A1001` 并扩展检索词。
4. `retrieve` 节点并行计算 BM25 与余弦相似度排名，各取候选后用 RRF 合并并保留前 5 段。
5. 条件边因为存在订单号而进入 `lookup_order`，在内存合成订单中执行只读查询。
6. `generate` 节点使用确定性模板组合订单事实与政策片段，并附带引用编号。
7. FastAPI 返回答案、引用、分数、四步轨迹和耗时；React 在右侧检查面板显示这些字段。
8. 响应写入 Redis。相同条件下第二次请求直接返回缓存。

## 一次需要人工处理的请求

1. “转人工”被识别为 `human` 意图后跳过政策检索，避免引用含相同词语但不相关的规定。
2. 生成节点给出建议动作 `create_ticket`，但此时没有调用写入存储。
3. 页面出现确认按钮。用户点击后，React 再发一次请求，并携带
   `confirm_create_ticket=true`。
4. FastAPI 在确认标记为真时写入 MySQL。同一会话和问题的未结工单会复用，重复点击不会重复创建。

当前确认令牌是教学用布尔值，没有绑定用户身份或过期时间；它证明人机控制边界，
不是完整生产授权机制。

## 模块职责

### `backend/app/data_loader.py`

把 Markdown 的二级标题段落切成 `KnowledgeChunk`，保留文档编号、标题、分类和正文。
订单从合成 JSON 读取。当前数据规模小，直接在进程内加载，不提供在线上传与增量审批。

### `backend/app/retrieval.py`

- BM25 使用中文单字与二元组作为词项，擅长精确短语；缺点是同义表达召回弱。
- `FastEmbedBackend` 加载 `bge-small-zh-v1.5`，把查询和片段编码为向量，用余弦相似度排序。
- `HashEmbeddingBackend` 是离线测试替身，不具备语义能力。
- RRF 按两路名次计算 `1/(60+rank)` 后求和，避免直接比较 BM25 分数与余弦分数。

向量矩阵当前保存在进程内；演示规模足够，大规模数据需要独立向量索引、批量建库和版本切换。

### `backend/app/llm.py`

包含规则意图识别、订单号提取、查询扩展与回答模型接口。默认定时模板只组合真实检索片段
和订单事实；它可预测、便于测试，但不等于自然语言生成质量。`OllamaAnswerModel`
已写适配代码，尚未完成端到端效果与引用约束验收。

### `backend/app/agent.py`

用 LangGraph `StateGraph` 定义 `understand → retrieve → conditional lookup_order → generate`。
状态包括意图、订单号、证据、引用、订单、回答、建议动作与轨迹。Agent 在这里受显式流程
约束，不是让模型无限自由决定工具。

### `backend/app/runtime.py`

把检索器、回答模型、工作流、MySQL/内存存储和 Redis 缓存组合为运行对象，处理缓存键、
确认写入和响应序列化。没有显式确认时不会写工单。

### `backend/app/repositories.py`

`MySqlTicketStore` 用 SQLAlchemy AsyncEngine 与 `aiomysql` 创建并读写 `tickets` 表；
无数据库配置时使用内存实现便于测试。`ChatCache` 使用异步 Redis 客户端，默认缓存 300 秒。

### `backend/app/main.py`

FastAPI 负责生命周期初始化、CORS、请求校验和响应模型。主要端点：

| 方法 | 路径 | 用途 |
|---|---|---|
| GET | `/health` | 运行状态与存储/模型后端 |
| GET | `/api/documents` | 当前知识片段 |
| POST | `/api/chat` | 问答、工具建议与确认写入 |
| GET | `/api/tickets` | 工单列表 |
| GET | `/api/evaluation` | 最新评测报告 |

### `frontend/`

React 只保存展示状态：问题、消息、当前检查面板、文档和工单。Vite 在构建时生成静态资源；
生产镜像用 Nginx 提供文件并把 `/api`、`/health` 反向代理到 FastAPI。浏览器不直接连接数据库。

### `compose.yaml`

定义 MySQL 8.4、Redis 7.4、后端与前端四个服务。MySQL、Redis 和后端通过 `depends_on`
与健康检查控制启动顺序；`mysql_data`、`redis_data`、`fastembed_cache` 为命名数据卷。
构建阶段通过 `IMAGE_REGISTRY` 可配置基础镜像来源。

## 为什么选这些技术

| 需求 | 选择 | 原因与代价 |
|---|---|---|
| 检索问答逻辑 | Python | 模型与评测生态成熟；纯解释执行对计算密集任务并非最优 |
| 接口边界 | FastAPI + Pydantic | 类型清晰、自动文档、异步生态；项目规模下性能不是瓶颈 |
| 流程控制 | LangGraph | 条件分支、状态与轨迹清楚；当前四节点流程也可用普通函数实现，引入框架主要利于后续扩展 |
| 精确检索 | BM25 + rank-bm25 | 轻量、可解释；中文切词是简化方案，不等同专业分词器 |
| 语义检索 | FastEmbed + BGE | 可在 CPU 上运行；首次模型加载需下载，内存索引不适合大规模 |
| 数据融合 | RRF | 不依赖不同分数分布；损失原始分数差距信息 |
| 长期状态 | MySQL | 事务与持久化；本地容器维护成本高于内存/SQLite |
| 短期缓存 | Redis | 过期与共享缓存简单；当前模板生成很快，缓存收益要在真实慢模型下才更显著 |
| 页面 | React + Vite | 组件状态与构建链成熟；比服务端模板复杂，但适合交互式检查面板 |
| 部署 | Docker Compose | 本地一键复现；不等同 Kubernetes 或生产高可用 |

## 已知边界

- 语料只有 5 份合成政策，无法代表真实文档中的长上下文、表格、扫描件和复杂例外；
- 规则查询理解无法稳定处理多轮指代、复杂条件或混合意图；
- 向量索引未持久化，重启/重建后重新加载模型并编码；
- 缓存键包含语料指纹与后端配置，但没有完整的版本协调、租户隔离和主动失效总线；
- 没有认证、授权、审计、TLS、限流、备份与监控；
- Frontend `localStorage` 只用于离线学习页进度，不参与客服业务；
- 当前生成端不是已验证的真实 LLM。

生产化路线见 [开发与决策记录](DEVELOPMENT_LOG.md#生产环境差距)。
