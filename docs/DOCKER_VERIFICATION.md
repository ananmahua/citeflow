# Docker 与持久化验收记录

首次验收日期：2026-12-15；最终收尾复验：2026-12-25

环境：Windows、WSL 3.0.5、Docker Desktop 4.102.0、Docker Engine 29.10.1

## 启动结果

命令：

```powershell
docker compose up -d --build
docker compose ps
```

四个服务状态：

| 服务 | 结果 |
|---|---|
| mysql | `Up ... (healthy)` |
| redis | `Up ... (healthy)` |
| backend | `Up ... (healthy)` |
| frontend | `Up ...`，8080 端口返回 HTTP 200 |

通过 Nginx 访问 `/health`：

```json
{
  "status": "ok",
  "embedding_backend": "fastembed",
  "llm_provider": "deterministic",
  "persistent_database": true,
  "redis_enabled": true
}
```

## Redis 缓存

同一问题、同一会话连续发送两次：

- 第一次：`cached=false`
- 第二次：`cached=true`

这证明响应经过应用层 Redis 缓存，不只是启动了一个闲置的 Redis 容器。

## 确认与 MySQL

新建一个会话发送需要人工处理的请求：

| 时点 | 工单数量 |
|---|---:|
| 最终复验请求前 | 3 |
| 系统提出工单建议但用户尚未确认 | 3 |
| 用户显式确认后 | 4 |

从 MySQL 直接查询到新增工单：

```text
1ef54a24-9350-4468-95f5-4d280be4bf76
session=final-persistence-20261225
intent=human
status=open
```

## 删除并重建容器

执行：

```powershell
docker compose down
docker compose up -d
```

`down` 停止并删除四个容器和项目网络，但未使用 `down -v`，因此命名数据卷保留。新容器启动并健康后再次查询：

- 工单总数仍为 4；
- 重建前刚创建的 `1ef54a24-9350-4468-95f5-4d280be4bf76` 仍存在；
- Redis 与前端的健康/访问检查通过。

## 限制

- 使用仓库中的演示口令和合成数据，只用于本地演示；
- 模型下载与镜像拉取曾受网络影响，构建阶段使用公共镜像加速地址；
- 当前没有用户认证、细粒度授权、TLS、备份或高可用，不能把这次验收描述成生产上线；
- 日志、截图与命令输出是证据；对外说明时必须同时说明测试集与部署环境的规模限制。
