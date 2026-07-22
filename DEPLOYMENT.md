# Docker Compose 部署说明

## 部署拓扑

根目录 `docker-compose.yml` 是唯一完整部署入口：

```text
浏览器 -> frontend/Nginx -> /api/* -> backend/Gunicorn
                                      -> SQLite 或外部 MySQL
                                      -> Redis 缓存
```

Redis 只在 Compose 内部网络开放，不保存需要恢复的业务数据。SQLite、行情快照和应用日志分别持久化到宿主机的 `backend/data/` 与 `backend/logs/`。

## 首次部署

准备 Docker Engine 与 Docker Compose v2，然后在仓库根目录执行：

```bash
cp .env.example .env
```

编辑 `.env`，至少把 `DJANGO_SECRET_KEY` 替换为随机且唯一的值。Compose 固定以 `APP_ENV=prod` 启动后端，占位密钥会让容器立即退出，避免带错误配置继续运行。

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

后端端口只绑定宿主机回环地址；外部用户统一从 Nginx 入口访问。

## 配置

| 变量 | 默认值 | 说明 |
| --- | --- | --- |
| `FRONTEND_PORT` | `40000` | Web 宿主机端口 |
| `BACKEND_PORT` | `40001` | 本机诊断用后端端口 |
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

## 更新与回滚

更新前先备份 `backend/data/`；使用 MySQL 时按数据库平台完成逻辑备份。更新流程：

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
curl -fsS http://127.0.0.1:40001/health
curl -fsS http://127.0.0.1:40001/ready
curl -fsS http://127.0.0.1:40000/
curl -i http://127.0.0.1:40000/api/auth/setup-status/
```

`/health` 只确认 Web 进程存活；`/ready` 同时验证数据库与缓存读写。前端只有在后端就绪后才启动。
