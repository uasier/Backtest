<!-- 拼写检查术语白名单：cspell:ignore GoatCounter Gunicorn -->

# Docker Compose 部署说明

## 部署拓扑

根目录 `docker-compose.yml` 是唯一完整部署入口：

```text
浏览器 -> frontend/Nginx -> /api/*      -> backend/Gunicorn -> SQLite 或外部 MySQL
                       |                      -> Redis 缓存
                       -> /analytics/* -> GoatCounter       -> analytics_data/SQLite
```

Redis 只在 Compose 内部网络开放，不保存需要恢复的业务数据。业务 SQLite、行情快照和应用日志分别持久化到宿主机的 `backend/data/` 与 `backend/logs/`；GoatCounter 访问统计保存在 `analytics_data` 命名卷。

## 首次部署

准备 Docker Engine 与 Docker Compose v2，然后在仓库根目录执行：

```bash
cp .env.example .env
```

编辑 `.env`，至少把 `DJANGO_SECRET_KEY` 与 `ANALYTICS_ADMIN_PASSWORD` 分别替换为随机且唯一的值，并填写 `ANALYTICS_ADMIN_EMAIL`。`ANALYTICS_VHOST` 必须是至少两段且不带端口的域名；默认 `analytics.localhost` 可直接用于本机和 SSH 隧道。Compose 固定以 `APP_ENV=prod` 启动后端，占位密钥会让容器立即退出；GoatCounter 首次启动则由一次性初始化容器创建站点和管理员。

```bash
docker compose config --quiet
docker compose build
docker compose run --rm -e RUN_MIGRATIONS=1 backend true
docker compose up -d
docker compose ps
```

默认入口：

- Web：<http://localhost:40000>
- 后端存活检查：<http://localhost:40001/health>
- 后端就绪检查：<http://localhost:40001/ready>
- GoatCounter 统计后台：<http://analytics.localhost:40002>

后端和统计后台端口只绑定宿主机回环地址；外部用户统一从 Nginx 入口访问。Nginx 仅代理 `/analytics/count.js` 与 `/analytics/count`，不会公开 GoatCounter 管理界面。

## 配置

| 变量 | 默认值 | 说明 |
| --- | --- | --- |
| `FRONTEND_PORT` | `40000` | Web 宿主机端口 |
| `BACKEND_PORT` | `40001` | 本机诊断用后端端口 |
| `ANALYTICS_PORT` | `40002` | 本机访问 GoatCounter 后台的端口，仅绑定 `127.0.0.1` |
| `ANALYTICS_VHOST` | `analytics.localhost` | GoatCounter 站点域名，至少两段且不含端口 |
| `ANALYTICS_ADMIN_EMAIL` | 无 | 首次创建 GoatCounter 管理员时使用 |
| `ANALYTICS_ADMIN_PASSWORD` | 无 | 首次创建 GoatCounter 管理员时使用，必须替换示例值 |
| `DOCKER_ALLOWED_HOSTS` | `localhost,127.0.0.1` | Django 接受的访问主机；域名部署时追加真实域名 |
| `DATABASE_ENGINE` | `sqlite` | 可选 `sqlite` 或 `mysql` |
| `SQLITE_TIMEOUT_SECONDS` | `20` | SQLite 等待写锁的秒数，最小为 1 |
| `WEB_CONCURRENCY` | `1` | Gunicorn worker 数；SQLite 保持 1，MySQL 可在压测后增加 |
| `RUN_MIGRATIONS` | `0` | 常驻服务只检查迁移；一次性迁移命令显式覆盖为 1 |

### 外部 MySQL

把 `DATABASE_ENGINE` 改为 `mysql`，并配置 `MYSQL_DATABASE`、`MYSQL_USER`、`MYSQL_PASSWORD`、`MYSQL_HOST` 与 `MYSQL_PORT`：

- MySQL 在 Docker Desktop 或 Linux 宿主机：`MYSQL_HOST=host.docker.internal`。
- MySQL 在同一 Compose 网络的其他服务：使用服务名，不使用 `127.0.0.1`。
- MySQL 在远程主机：使用容器可解析、可访问的域名或地址。

迁移前可用一次性后端容器验证连通性：

```bash
docker compose run --rm backend python manage.py migrate --check
```

### 分享访问统计

只有格式有效的公开分享路由会异步加载 GoatCounter。浏览器固定上报 `/backtest/share`，不会发送 URL 中的 UUID、账户信息或回测内容。脚本加载和统计请求失败会静默降级，不阻塞公开快照请求。

服务器部署时，通过 SSH 隧道访问仅监听回环地址的统计后台：

```bash
ssh -L 40002:127.0.0.1:40002 <服务器用户>@<服务器地址>
```

保持隧道后访问 <http://analytics.localhost:40002>。如果本机没有自动把 `*.localhost` 解析到回环地址，可在本机 hosts 文件增加 `127.0.0.1 analytics.localhost`。

首次启动后检查服务和采集脚本：

```bash
docker compose ps analytics analytics-init
curl -fsS -H 'Host: analytics.localhost' http://127.0.0.1:40002/status
curl -fsS http://127.0.0.1:40000/analytics/count.js >/dev/null
```

`analytics-init` 正常状态为执行完成并退出码为 0；`analytics` 应保持健康运行。初始化完成后修改 `.env` 中的管理员密码不会自动修改 GoatCounter 内已有密码，需要登录后台后单独更新。

备份统计数据时先短暂停止写入，再复制固定项目名对应的命名卷：

```bash
mkdir -p backups
docker compose stop analytics
docker run --rm \
  -v grid-backtest_analytics_data:/data:ro \
  -v "$PWD/backups:/backup" \
  alpine:3.20 \
  tar -czf /backup/goatcounter-data.tgz -C /data .
docker compose start analytics
```

恢复时先停止并移除 `analytics`、`analytics-init` 容器，将备份解压回 `grid-backtest_analytics_data`，再执行 `docker compose up -d analytics frontend`。恢复前应另存当前卷，避免覆盖后无法回退。

## 更新与回滚

更新前先备份 `backend/data/` 与 `analytics_data`；使用 MySQL 时按数据库平台完成逻辑备份。更新流程：

```bash
docker compose build
docker compose run --rm -e RUN_MIGRATIONS=1 backend true
docker compose up -d
docker compose ps
```

回滚时切回上一个已验证提交或镜像，恢复对应数据库备份，再执行：

```bash
docker compose up -d
```

应用迁移默认不会由常驻容器自动执行；这能避免多个副本同时迁移。若迁移包含不可逆数据变更，必须同时使用该版本文档规定的数据库回滚步骤。

## 验证与诊断

```bash
docker compose ps
docker compose logs --tail=200 backend
docker compose logs --tail=200 analytics analytics-init
curl -fsS http://127.0.0.1:40001/health
curl -fsS http://127.0.0.1:40001/ready
curl -fsS http://127.0.0.1:40000/
curl -fsS http://127.0.0.1:40000/analytics/count.js >/dev/null
curl -i http://127.0.0.1:40000/api/auth/setup-status/
```

`/health` 只确认 Web 进程存活；`/ready` 同时验证数据库与缓存读写。前端只有在后端就绪后才启动，但不依赖统计服务启动，因此 GoatCounter 故障不会阻止主站提供服务。
