# 项目学习路线

这份路线用于建立阅读、运行、修改和验证 CiteFlow 所需的基础。顺序从能操作、能解释，
再到能修改和设计；不要求先学完机器学习理论。

## 1. 四个能力阶段

| 阶段 | 能做到什么 | 建议验收 |
|---|---|---|
| 使用者 | 启动容器，按演示步骤操作 | 不看文档完成一次带引用问答与确认建单 |
| 解释者 | 用输入、输出和取舍说明每个组件 | 在白纸画出请求在 React、FastAPI、LangGraph、检索、MySQL、Redis 间的流向 |
| 修改者 | 改文档、测试、数据或小段代码 | 新增两个评测案例，运行测试并解释指标变化 |
| 设计者 | 发现缺陷、比较方案、设计扩展 | 为一个生产差距写出接口、权限与评测方案 |

## 2. 先修知识

### Python

- [Python 官方教程（中文）](https://docs.python.org/zh-cn/3/tutorial/)
- 重点：列表、字典、集合、函数、模块、异常、类、虚拟环境。
- 对照 `backend/app/llm.py` 阅读 `detect_intent`、`extract_order_id` 与回答模型接口。

### HTTP 与 JSON

- [MDN：HTTP 概述](https://developer.mozilla.org/zh-CN/docs/Web/HTTP/Guides/Overview)
- [MDN：HTTP 请求方法](https://developer.mozilla.org/zh-CN/docs/Web/HTTP/Reference/Methods)
- 理解浏览器通过 `POST /api/chat` 发送 JSON，后端返回 `answer`、`citations` 与 `trace`。

### FastAPI

- [FastAPI 官方教程（中文）](https://fastapi.tiangolo.com/zh/tutorial/)
- 先读请求体、响应模型、依赖与测试。
- 对照 `backend/app/main.py` 和 `backend/app/schemas.py`，说明为什么用 Pydantic 约束输入输出。

### Git

- [Pro Git：Git 基础](https://git-scm.com/book/zh/v2/%E8%B5%B7%E6%AD%A5-Git-%E7%9A%84%E7%AE%80%E5%8D%95%E7%9F%A5%E8%AF%86)
- 重点：工作区、暂存区、提交、分支、远程仓库。提交前先看 `git diff`，不提交 `.env` 与缓存。

## 3. 检索与 RAG

### BM25

- [BM25 概览](https://en.wikipedia.org/wiki/Okapi_BM25)
- 先理解词频、逆文档频率、文档长度与排序，不必一开始推导全部公式。
- 对照 `backend/app/retrieval.py`，思考中文单字与二元组切词的优点和不足。

### 向量检索

- [FastEmbed](https://github.com/qdrant/fastembed)
- [bge-small-zh-v1.5 模型卡](https://huggingface.co/BAAI/bge-small-zh-v1.5)
- 文本被预训练编码器转换为向量，语义接近的向量方向接近；本项目没有训练该模型。

### RRF 融合

- [RRF 论文](https://plg.uwaterloo.ca/~gvcormac/cormacksigir09-rrf.pdf)
- 两路分别排名，每个候选按 `1 / (k + rank)` 累加。说明它如何避免直接比较不同分数量纲，
  以及为什么仍会损失一部分原始分数信息。

### RAG

- [原始 RAG 论文](https://arxiv.org/abs/2005.11401)
- 本文的生成端是确定性模板，不是已经验证的真实 LLM RAG。阅读论文时区分“检索到片段”、
  “模型生成回答”和“答案每句确有依据”，三者不是同一件事。

## 4. LangGraph 与工具边界

- [LangGraph 概览](https://docs.langchain.com/oss/python/langgraph/overview)
- 理解 State、Node、Edge、条件边与持久化检查点。
- 对照 `backend/app/agent.py` 画出四节点图，并回答：
  - 哪个节点只读？
  - 哪一步根据订单号分支？
  - 为什么创建工单发生在图的写入边界之外，且要求第二次显式确认？

## 5. 数据与容器

### MySQL

- [MySQL 8.4 教程](https://dev.mysql.com/doc/refman/8.4/en/tutorial.html)
- 重点：表、行、主键、INSERT/SELECT、事务。
- 对照 `backend/app/repositories.py` 的 `tickets` 表和 MySQL 存储实现。

### Redis

- [Redis 入门](https://redis.io/docs/latest/develop/get-started/)
- 重点：内存键值、TTL、缓存命中。本项目 Redis 只缓存普通问答，不保存工单。

### Docker

- [Docker Get Started](https://docs.docker.com/get-started/)
- [Compose 启动顺序](https://docs.docker.com/compose/how-tos/startup-order/)
- 重点：镜像、容器、网络、端口、卷、健康检查。
- 解释为什么 `docker compose down` 后命名卷中的数据仍在，为什么 `down -v` 会删除卷数据。

### 检索评测

- [信息检索评测指标](https://en.wikipedia.org/wiki/Evaluation_measures_(information_retrieval))
- 用 `backend/evaluation/cases.json` 自己计算一次 Recall@5 与 MRR@5，确认 23 而不是 25
  作为召回指标分母的原因。

## 6. 前端

- [React 官方教程](https://react.dev/learn)
- 重点：组件、state、props、事件。对照 `frontend/src/App.tsx` 追踪问题文本如何变成请求，
  响应又如何变成引用卡片和执行轨迹。

## 7. 安全与生产化阅读

- [OWASP Top 10 for LLM Applications](https://genai.owasp.org/llm-top-10/)
- 重点：提示注入、敏感信息泄露、供应链、过度代理（Excessive Agency）与系统提示泄露。
- 将每个风险映射到 `docs/DEVELOPMENT_LOG.md` 的生产差距表，不把“有确认按钮”当作完整安全体系。

## 8. 建议的两小时动手顺序

1. 20 分钟：用 Docker 启动，分别试一个政策题、一个订单题和一个转人工题。
2. 25 分钟：读 `data/policies/returns.md`、`retrieval.py` 和 `agent.py`，画数据流。
3. 20 分钟：修改一条演示政策并重建容器，观察引用内容变化。
4. 25 分钟：向 `cases.json` 添加两个不同问法，运行评测并解释结果。
5. 15 分钟：不看文档，用自己的话说明一次请求经过哪些组件。
6. 15 分钟：从生产差距表选一个风险，写出需要补的接口、数据和测试。

## 9. 自测

1. BM25 和向量检索各自擅长什么，为什么使用 RRF？
2. 23 个事实题的 Recall@5=100% 能否说明真实业务准确率也是 100%？
3. LangGraph 在本项目中负责什么，它是不是大模型？
4. 为什么查询订单可以自动，创建工单要确认？当前确认方式还缺什么？
5. MySQL 和 Redis 分别保存什么，数据卷为什么影响持久化？
6. 当前回答生成器与真实 LLM 有何区别？
7. 要接入真实业务，至少还需要哪五项生产工程能力？

参考答案可从 [开发与决策记录](DEVELOPMENT_LOG.md) 和 [工程问答库](PROJECT_QA.md) 查阅。
