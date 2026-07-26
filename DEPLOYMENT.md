<!-- 拼写检查术语白名单：cspell:ignore createdb dropdb Gunicorn Umami -->

# Docker Compose 部署说明

## 部署拓扑

根目录 `docker-compose.yml` 是唯一完整部署入口：

```text
浏览器 -> frontend/Nginx -> /api/*                         -> backend/Gunicorn -> SQLite 或外部 MySQL
                       |                                         -> Redis 缓存
                       -> /analytics/site-config.json           -> 运行时站点配置
                       -> /analytics/script.js                  -> Umami
                       -> /analytics/api/send                  -> Umami -> PostgreSQL
管理员 -> SSH 隧道 -> 127.0.0.1:40002                         -> Umami 控制台
```

Redis 只在 Compose 内部网络开放，不保存需要恢复的业务数据。业务 SQLite、行情快照和应用日志分别持久化到宿主机的 `backend/data/` 与 `backend/logs/`；Umami 访问统计保存在 `umami_postgres_data` 命名卷。

## 首次部署

准备 Docker Engine 与 Docker Compose v2，然后在仓库根目录执行：

```bash
cp .env.example .env
```

编辑 `.env`，至少替换 `DJANGO_SECRET_KEY`、`UMAMI_DATABASE_PASSWORD`、`UMAMI_APP_SECRET` 与 `UMAMI_ADMIN_PASSWORD` 的全部示例值。`UMAMI_WEBSITE_ID` 必须是 UUID；`UMAMI_WEBSITE_DOMAIN` 填写用户访问 Web 时使用的域名或 IP，不含协议与端口。Compose 固定以 `APP_ENV=prod` 启动后端，占位 Django 密钥会让容器立即退出；Umami 初始化器也会拒绝示例管理员密码。

```bash
docker compose config --quiet
docker compose build
docker compose run --rm -e RUN_MIGRATIONS=1 backend true

# 先启动统计数据库和 Umami，再立即替换默认密码并创建统计站点
docker compose up -d analytics-db analytics
docker compose --profile bootstrap run --rm analytics-init

# 启动业务服务
docker compose up -d
docker compose ps
```

`analytics-init` 是按需运行的一次性工具：首次运行会把 Umami 默认 `admin/umami` 密码替换为 `.env` 中的密码，并用指定 UUID 创建统计站点；后续运行会幂等同步站点名称和域名，不会创建重复站点。它不作为常驻服务运行。

默认入口：

- Web：<http://localhost:40000>
- 后端存活检查：<http://localhost:40001/health>
- 后端就绪检查：<http://localhost:40001/ready>
- Umami 统计后台：<http://localhost:40002>

后端和统计后台端口只绑定宿主机回环地址；外部用户统一从 Nginx 入口访问。Nginx 仅公开 `/analytics/site-config.json`、`/analytics/script.js` 与 `/analytics/api/send` 三个全站统计端点，不代理 Umami 登录页或管理 API。

## 配置

| 变量 | 默认值 | 说明 |
| --- | --- | --- |
| `FRONTEND_PORT` | `40000` | Web 宿主机端口 |
| `BACKEND_PORT` | `40001` | 本机诊断用后端端口 |
| `ANALYTICS_PORT` | `40002` | 本机访问 Umami 后台的端口，仅绑定 `127.0.0.1` |
| `UMAMI_DATABASE_PASSWORD` | 示例值 | Umami 专属 PostgreSQL 密码，使用字母数字随机值可避免连接串转义问题 |
| `UMAMI_APP_SECRET` | 示例值 | Umami 认证令牌密钥，应使用独立随机值 |
| `UMAMI_ADMIN_USERNAME` | `admin` | 初始化器使用的管理员用户名 |
| `UMAMI_ADMIN_PASSWORD` | 示例值 | 初始化器设置的管理员密码，至少 12 位 |
| `UMAMI_WEBSITE_ID` | 示例 UUID | 全站统计站点 ID，不是密钥 |
| `UMAMI_WEBSITE_NAME` | `Backtest 全站` | Umami 控制台中的站点名称 |
| `UMAMI_WEBSITE_DOMAIN` | `localhost` | 被统计站点的域名或 IP，不含协议和端口 |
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

### 全站访问统计

Vue Router 每次成功完成页面导航后都会异步发送 Umami pageview，覆盖登录、账户、行情、回测、设置、系统管理、公开分享和 404 页面。浏览器关闭 Umami 自动采集，由路由钩子手动提供页面路径和标题，避免自动与手动重复计数；查询参数与 hash 不会上报，公开分享 URL 统一归一为 `/backtest/share`，404 统一归一为 `/404`。运行时配置、脚本或采集请求失败都会静默降级，不阻塞路由和业务请求。

服务器部署时，通过 SSH 隧道访问仅监听回环地址的统计后台：

```bash
ssh -N -L 40002:127.0.0.1:40002 <服务器用户>@<服务器地址>
```

保持隧道后访问 <http://localhost:40002>，使用 `.env` 中的 `UMAMI_ADMIN_USERNAME` 与 `UMAMI_ADMIN_PASSWORD` 登录。

检查服务、运行时配置和采集脚本：

```bash
docker compose ps analytics-db analytics
curl -fsS http://127.0.0.1:40002/api/heartbeat
curl -fsS http://127.0.0.1:40000/analytics/site-config.json
curl -fsS http://127.0.0.1:40000/analytics/script.js >/dev/null
```

如果在 Umami 控制台手动修改管理员密码，应同步更新 `.env`；否则下一次运行 `analytics-init` 会因无法验证管理员身份而失败，但已运行的统计和业务服务不会受影响。

备份 Umami 时使用 PostgreSQL 逻辑备份，不需要停止主站：

```bash
mkdir -p backups
docker compose exec -T analytics-db \
  pg_dump -U umami -d umami -Fc > backups/umami.dump
```

恢复前先为当前数据库另建备份，再停止 Umami 并重建数据库：

```bash
docker compose stop analytics
docker compose exec -T analytics-db dropdb -U umami umami
docker compose exec -T analytics-db createdb -U umami umami
docker compose exec -T analytics-db \
  pg_restore -U umami -d umami --clean --if-exists < backups/umami.dump
docker compose start analytics
```

从旧 GoatCounter 切换时，不要执行 `docker compose down -v`。旧版 `grid-backtest_analytics_data` 卷不会被新配置挂载，但应先压缩备份并保留到确认 Umami 数据完整之后；本项目不自动转换两套统计工具的历史数据。

## 更新与回滚

更新前先备份 `backend/data/` 与 Umami PostgreSQL；使用 MySQL 时按数据库平台完成逻辑备份。更新流程：

```bash
docker compose build
docker compose run --rm -e RUN_MIGRATIONS=1 backend true
docker compose up -d analytics-db analytics
docker compose --profile bootstrap run --rm analytics-init
docker compose up -d
docker compose ps
```

回滚时切回上一个已验证提交或镜像，恢复对应 `.env` 和数据库备份，再执行 `docker compose up -d`。从 Umami 回滚到 GoatCounter 时保留 `umami_postgres_data`，并恢复旧 `grid-backtest_analytics_data` 卷；不要删除任一统计卷。

应用迁移默认不会由常驻后端容器自动执行；这能避免多个副本同时迁移。若迁移包含不可逆数据变更，必须同时使用该版本文档规定的数据库回滚步骤。

## 验证与诊断

```bash
docker compose ps
docker compose logs --tail=200 backend
docker compose logs --tail=200 analytics-db analytics
curl -fsS http://127.0.0.1:40001/health
curl -fsS http://127.0.0.1:40001/ready
curl -fsS http://127.0.0.1:40000/
curl -fsS http://127.0.0.1:40000/analytics/site-config.json
curl -fsS http://127.0.0.1:40000/analytics/script.js >/dev/null
curl -i http://127.0.0.1:40000/api/auth/setup-status/
```

`/health` 只确认 Web 进程存活；`/ready` 同时验证数据库与缓存读写。前端只依赖后端就绪，不依赖统计服务启动，因此 Umami 或 PostgreSQL 暂时故障不会阻止主站提供服务。
