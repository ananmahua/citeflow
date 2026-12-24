# 验收记录

验收分为自动化测试、检索评测、浏览器端到端与容器持久化四层。所有数字均来自本仓库
脚本或实际命令输出；合成数据结果不代表真实业务流量。

## 自动化测试

测试覆盖：

- 订单号提取、意图识别与查询扩展；
- 中文 BM25、向量入口、混合检索顺序稳定；
- 已知订单走只读工具并返回引用；
- 不存在订单建议人工但不直接写入；
- 明确转人工跳过政策检索；
- 未确认不写工单、确认后写、重复确认复用同一工单；
- FastAPI 响应结构、工单接口幂等与空问题校验。

命令：

```powershell
cd backend
..\.venv\Scripts\python.exe -m pytest -q
..\.venv\Scripts\python.exe -m ruff check app tests evaluation
```

最终结果在收尾验收时更新到 README 与本节底部。

## 检索与流程评测

语料：5 份合成文档、17 个片段。案例：25 个，其中 23 个事实题计算来源文档召回，
2 个明确人工案例参与流程路由。

| 方法 | Recall@5 | MRR@5 | 命中数 |
|---|---:|---:|---:|
| BM25 | 91.30% | 0.8297 | 21/23 |
| `bge-small-zh-v1.5` 向量 | 95.65% | 0.8696 | 22/23 |
| BM25 + 向量 + RRF | 100.00% | 0.8804 | 23/23 |

流程评测：

| 指标 | 结果 |
|---|---:|
| 订单提取与建议动作路由 | 25/25，100% |
| 应有政策依据的样本引用覆盖 | 23/23，100% |

机器报告保存在 `backend/evaluation/summary.json`，包括逐题返回排名与失败列表。
这里的“引用覆盖”只表示返回了至少一个有效检索引用，不衡量真实生成模型是否让答案每一句
都得到正确支撑。

## 浏览器端到端

`frontend/scripts/ui-smoke.mjs` 驱动真实 Microsoft Edge：

1. 输入订单 A1001 问题；
2. 等待回答包含订单工具事实；
3. 切换执行轨迹并确认出现只读工具节点；
4. 输入转人工请求并点击确认；
5. 确认工单出现在列表；
6. 检查没有控制台错误与资源 404。

产物：

- `artifacts/cited-answer-trace.png`
- `artifacts/confirmed-ticket.png`

## Docker 与持久化

完整命令和观察结果见 [DOCKER_VERIFICATION.md](DOCKER_VERIFICATION.md)。

已验证：

- MySQL、Redis、后端、前端四个服务运行；
- MySQL、Redis、后端健康；
- `/health` 同时报告真实嵌入、持久数据库与 Redis 启用；
- 相同问答第一次 `cached=false`，第二次 `cached=true`；
- 用户确认前工单数不变，确认后增加；
- 直接查询 MySQL 能看到对应记录；
- 删除并重建容器后，重建前工单仍存在。

## 最终收尾状态

2026-12-25 最终收尾执行结果：

```text
Ruff: All checks passed
Pytest: 14 passed
FastEmbed evaluation:
  lexical Recall@5=0.9130 MRR@5=0.8297 (21/23)
  vector  Recall@5=0.9565 MRR@5=0.8696 (22/23)
  hybrid  Recall@5=1.0000 MRR@5=0.8804 (23/23)
  workflow routing=1.0000 citation coverage=1.0000
Frontend production build: passed
Docker Compose config: valid
Requirements lock: 74 pinned distributions
Browser E2E against :8080: ok, 2 answers, 1 browser-demo ticket
Redis: first cached=false, second cached=true
Order A1001: 5 citations, trace=understand/retrieve/lookup_order/generate
Tickets before proposal=3, after proposal=3, after confirmation=4
Restart proof: compose down + compose up -d
After recreation: 4 tickets, pre-restart ticket still present, all services healthy
```
