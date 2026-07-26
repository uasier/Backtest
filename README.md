<!-- 拼写检查术语白名单：cspell:ignore Gunicorn OHLC Umami -->

# 回测系统 / Backtest System

面向沪深证券的本地多策略回测平台。项目提供五年行情提取、动态双向委托网格、三类分档加仓策略、逐日回撤收益分析、交易费用模拟、可视化绩效分析和公开回测快照，适合学习量化策略、验证交易想法和研究资金周转效率。

> 本项目只进行历史数据模拟，不连接券商、不发送实盘委托，回测结果不构成投资建议。

[功能特性](#功能特性) · [快速开始](#快速开始) · [工作原理](#工作原理) · [本地开发](#本地开发) · [参与贡献](#参与贡献)

## 功能特性

### 四种回测策略

| 策略 | 核心逻辑 | 执行特点 |
| --- | --- | --- |
| 动态双向委托网格 | 以基准价上下各挂一笔买/卖委托，成交后以成交价为新基准重挂 | 支持固定价差或固定涨跌幅间距、固定股数或固定金额规模；按确定的 K 线路径处理连续触发与跳空 |
| 跌幅加仓 | 单日跌幅达到阈值后按固定数量或固定金额买入 | 收盘生成信号，下一交易日开盘成交 |
| 持仓亏损加仓 | 持仓净亏损依次触发多个加仓档位 | 同一档位只触发一次；达到净收益阈值后清仓并重置 |
| 回撤买入 | 相对本轮最高收盘价的累计回撤依次触发买入 | 创出新高后重算档位；达到累计净收益阈值后清仓 |

### 回撤收益分析

指定回撤阈值后，系统会计算区间内每个交易日相对历史最高收盘价的当前回撤和截至当日最大回撤，并把所有达到阈值的日期列为独立候选买点。再指定目标收益率，即可通过回撤折线图、买点标记、交易日柱形图和可排序明细查看每个候选买点首次达到目标收盘价所需的交易日、总体达标率以及平均、中位、最短和最长达标时间。

### 完整的研究工作流

- **沪深五年行情**：输入六位证券代码，自动完成首次提取、增量更新和滚动五年快照维护。
- **多周期 K 线**：预生成 `1m`、`5m`、`15m`、`30m`、`60m` 和 `1d` 数据，并按可见区间自动选择周期。
- **费用与滑点**：支持佣金率、最低佣金、卖出印花税和单边滑点，执行时按当前用户配置统一计算。
- **绩效分析**：展示总收益、年化收益、买入持有基准、超额收益、最大回撤、资金周转值、资金收益率、费用和成交明细。
- **互斥加仓方式**：三类分档加仓可选择固定数量或固定金额；固定金额按实际开盘成交价向下换算为 100 股/份整数手。
- **交互式图表**：提供 K 线、权益曲线、持仓与现金数据、买卖标记和悬浮明细，兼容亮色与暗色模式。
- **公开回测快照**：将参数和服务端重新执行得到的权威结果冻结为只读链接，可匿名查看。
- **隐私友好统计**：公开快照使用自托管 Umami 汇总访问人数、来源与趋势，不上传分享令牌、账户或回测内容。
- **本地账号与权限**：内置首管理员向导、注册审批、角色权限和动态菜单。
- **前后端接口隔离**：四个策略页面和回撤收益分析页分别使用独立的行情准备、覆盖查询与执行接口，便于按页面进行权限管理。

## 技术栈

| 层级 | 技术 |
| --- | --- |
| 前端 | Vue 3、TypeScript、Vben Admin、Ant Design Vue、Vite |
| 后端 | Python 3.9、Django 4.2、Django REST Framework、SimpleJWT |
| 数据 | SQLite（默认）、MySQL（可选）、PostgreSQL（Umami）、Pandas、PyArrow、Parquet、PyTDX |
| 缓存 | Redis（Docker Compose 默认启用，本地开发可选） |
| 部署 | Docker Compose、Gunicorn、Nginx |
| 质量保障 | Django TestCase、Vitest、Ruff、Oxlint、TypeScript 类型检查 |

## 快速开始

### 使用 Docker Compose

需要预先安装 Docker Engine 和 Docker Compose v2。

```bash
cp .env.example .env

# 编辑 .env，替换 Django、Umami、PostgreSQL 的全部示例密钥和密码

# 首次启动先构建镜像，再创建数据库表
docker compose build
docker compose run --rm -e RUN_MIGRATIONS=1 backend true

# 先启动 Umami 并执行一次幂等初始化，再启动完整服务
docker compose up -d analytics-db analytics
docker compose --profile bootstrap run --rm analytics-init
docker compose up -d
```

启动完成后访问：

- Web：<http://localhost:40000>
- 后端健康检查：<http://localhost:40001/health>
- 后端就绪检查：<http://localhost:40001/ready>
- 全站访问统计后台：<http://localhost:40002>

首次打开 Web 页面时，如果数据库中还没有用户，系统会自动进入首管理员创建向导。普通用户注册后默认为待审批状态，需要管理员在“系统管理 → 用户管理”中批准。

查看日志或停止服务：

```bash
docker compose logs -f
docker compose down
```

> `backend/data/`、`backend/logs/` 和 Compose 的 `umami_postgres_data` 卷保存业务与统计数据。升级或重建服务前，请先备份需要保留的数据库、行情快照、访问统计和日志。

## 本地开发

### 环境要求

- Python `>=3.9,<3.10`
- uv
- Node.js `^20.19.0 || ^22.18.0 || ^24.0.0`
- pnpm `>=10`（仓库锁定为 `10.33.0`）
- Redis（可选；未配置时后端使用进程内缓存）

先准备根目录环境变量：

```bash
cp .env.example .env
```

启动后端：

```bash
cd backend
uv sync --dev
uv run python manage.py migrate
uv run python manage.py runserver 0.0.0.0:40001
```

在另一个终端启动前端：

```bash
cd frontend
corepack enable
pnpm install --frozen-lockfile
pnpm dev:antd
```

也可以通过管理命令创建首管理员：

```bash
cd backend
uv run python manage.py bootstrap_super_admin \
  --username admin \
  --password '<符合密码策略的密码>'
```

## 工作原理

```mermaid
flowchart LR
    A[六位沪深证券代码] --> B[首次提取或增量更新]
    B --> C[不可变 Parquet 行情快照]
    C --> D{页面专属策略接口}
    D --> E[动态双向委托网格]
    D --> F[跌幅加仓]
    D --> G[持仓亏损加仓]
    D --> H[回撤买入]
    D --> I[回撤收益分析]
    E --> J[指标、权益曲线与成交]
    F --> J
    G --> J
    H --> J
    I --> K[每日回撤、候选买点与达标交易日]
    J --> L[可选：公开只读快照]
```

行情任务只在成功完成下载、校验和聚合后发布新快照；增量任务失败时，最后一次成功快照仍可继续查询。策略服务只读取已经发布的数据，不会在回测请求中临时拼接不完整行情。

四个策略采用统一的资金周转口径：

```text
资金周转值 = Σ(各批买入成交额 × 对应持有自然日) ÷ 回测总自然日
资金收益率 = (期末资产 - 初始资金) ÷ 资金周转值
```

买入日和卖出日均计入持有时间；部分卖出按 FIFO 对应原买入批次；期末仍持有的批次计至回测结束日。全程没有买入时，两项指标均返回零。

## 行情与回测口径

- 行情为未复权数据，默认维护最近五个日历年的滚动窗口。
- 免费分钟源只提供可严格核验的分钟收盘与成交量；系统根据相邻分钟收盘重建 `1m` OHLC，再按统一规则聚合更大周期。
- 单次 K 线查询最多返回 `2000` 根；超限时接口返回实际数量和建议周期，不静默截断。
- 网格策略使用固定的 K 线内价格路径模拟成交，无法还原历史逐笔成交顺序。
- 三类加仓策略主要在收盘生成信号、下一交易日开盘成交，避免使用未来数据回填。
- 三类加仓策略的固定数量与固定金额必须二选一；固定金额不包含另计的佣金。
- 回撤收益分析不模拟仓位，以候选日收盘为分析基准，从下一交易日起统计首次达到目标收盘收益所需的交易日。
- 佣金、印花税和滑点都会影响清仓判断、期末资产和收益指标。
- 成交明细最多返回前 `2000` 条，但汇总统计仍包含全部成交。

这些约束会影响回测结果。使用任何策略结论前，请先确认数据口径和执行假设是否适合你的研究场景。

## API 概览

| 模块 | 路径前缀 |
| --- | --- |
| 账号、注册与登录 | `/api/auth/` |
| 用户与权限管理 | `/api/system/users/`、`/api/permissions/` |
| K 线提取与查询 | `/api/kline/` |
| 动态双向委托网格 | `/api/grid-backtests/` |
| 跌幅加仓 | `/api/dip-buy-backtests/` |
| 持仓亏损加仓 | `/api/position-loss-backtests/` |
| 回撤买入 | `/api/drawdown-buy-backtests/` |
| 回撤收益分析 | `/api/drawdown-analyses/` |
| 当前用户交易费用 | `/api/trading-fees/me/` |
| 公开回测快照 | `/api/public/backtest-shares/` |

每个策略命名空间都包含自己的行情准备、状态、覆盖、执行和分享路径。完整接口与实现说明见 [后端文档](./backend/README.md)。

## 项目结构

```text
.
├── backend/
│   ├── apps/accounts/           本地账号与注册审批
│   ├── apps/permissions/        RBAC 权限与授权规则
│   ├── apps/metadata/           动态菜单与元数据
│   ├── apps/market_data/        行情下载、快照、聚合与查询
│   ├── apps/grid_backtest/      动态双向委托网格回测
│   ├── apps/dip_buy_backtest/   三类分档加仓回测
│   ├── apps/backtest_shares/    公开回测快照
│   ├── apps/trading_fees/       用户级交易费用
│   └── data/                    SQLite 与行情数据目录
├── frontend/
│   └── apps/web-antd/           Vue 3 Web 应用
├── .env.example                 本地配置模板
└── docker-compose.yml           全栈容器编排
```

- [后端开发文档](./backend/README.md)
- [前端开发文档](./frontend/README.md)

## 配置说明

复制 [.env.example](./.env.example) 后按环境调整。常用配置如下：

| 变量 | 默认值 | 说明 |
| --- | --- | --- |
| `APP_ENV` | `dev` | 设置为 `prod` 时启用生产配置校验 |
| `DJANGO_SECRET_KEY` | 示例占位值 | 生产环境必须替换为随机且唯一的值 |
| `FRONTEND_PORT` | `40000` | 前端宿主机端口 |
| `BACKEND_PORT` | `40001` | 后端宿主机端口 |
| `ANALYTICS_PORT` | `40002` | Umami 后台端口，仅绑定宿主机回环地址 |
| `UMAMI_DATABASE_PASSWORD` | 示例占位值 | Umami 专属 PostgreSQL 密码，生产环境必须替换 |
| `UMAMI_APP_SECRET` | 示例占位值 | Umami 认证令牌密钥，生产环境必须替换 |
| `UMAMI_ADMIN_USERNAME` | `admin` | Umami 管理员用户名 |
| `UMAMI_ADMIN_PASSWORD` | 示例占位值 | 初始化器设置并复核的管理员密码，至少 12 位 |
| `UMAMI_WEBSITE_ID` | 示例 UUID | 全站统计站点 ID，不是密钥，每套部署可单独生成 |
| `UMAMI_WEBSITE_NAME` | `Backtest 全站` | Umami 中显示的统计站点名称 |
| `UMAMI_WEBSITE_DOMAIN` | `localhost` | Umami 站点域名，不含协议和端口 |
| `DATABASE_ENGINE` | `sqlite` | 可选 `sqlite` 或 `mysql` |
| `SQLITE_NAME` | `backend/data/grid_backtest.sqlite3` | SQLite 数据库路径 |
| `SQLITE_TIMEOUT_SECONDS` | `20` | SQLite 写锁等待秒数，最小为 `1` |
| `WEB_CONCURRENCY` | `1` | Docker 中的 Gunicorn worker；SQLite 保持 `1` |
| `DOCKER_ALLOWED_HOSTS` | `localhost,127.0.0.1` | Docker 中允许访问的主机名 |
| `REDIS_URL` | 空 | 本地开发可选的 Redis 连接地址 |
| `MARKET_DATA_DIR` | `backend/data/market_data` | 行情快照目录 |
| `MARKET_DATA_DOWNLOAD_WORKERS` | `4` | 单个证券并行下载连接数，范围 `1～8` |
| `MARKET_DATA_STALE_MINUTES` | `15` | 中断任务的重试判定分钟数，最小为 `5` |

使用 MySQL 时还需配置 `MYSQL_DATABASE`、`MYSQL_USER`、`MYSQL_PASSWORD`、`MYSQL_HOST` 和 `MYSQL_PORT`。Docker 访问宿主机 MySQL 时使用 `host.docker.internal`，同一 Compose 网络内使用数据库服务名，不要使用指向后端容器自身的 `127.0.0.1`。完整部署、更新和回滚步骤见 [Docker Compose 部署说明](./DEPLOYMENT.md)。

## 本地验证

后端：

```bash
cd backend
uv lock --check
uv run ruff check apps config
uv run python manage.py check
uv run python manage.py makemigrations --check --dry-run
uv run python manage.py migrate --check
uv run python manage.py test apps config
```

前端：

```bash
cd frontend
pnpm --filter @vben/web-antd typecheck
pnpm exec vitest run --dom apps/web-antd/src
pnpm --filter @vben/web-antd build
```

Docker Compose 配置：

```bash
docker compose -p grid-backtest config --quiet
```

所有成功的前端页面导航都会记录到 Umami；普通页面只发送不含查询参数和 hash 的路由路径，分享页固定使用 `/backtest/share`，不会发送 URL 中的分享 UUID。统计脚本和服务均按失败开放设计；统计容器暂时不可用时，主站页面和业务接口仍可正常使用。查看统计、远程访问、备份和恢复方法见 [Docker Compose 部署说明](./DEPLOYMENT.md)。

## 升级现有部署

升级前请备份数据库、`backend/data/market_data/` 和需要保留的公开快照。更新代码后至少执行：

```bash
cd backend
uv sync --dev
uv run python manage.py migrate
uv run python manage.py sync_builtin_permissions
```

数据库迁移、破坏性字段变更和回滚注意事项见 [后端文档](./backend/README.md)。不要让旧代码与新迁移后的数据库交叉运行。

## 参与贡献

欢迎通过 Issue 和 Pull Request 改进项目。建议流程：

1. 先描述问题、使用场景或策略规则，明确期望输入与输出。
2. 从独立分支提交改动，优先复用现有模块和页面专属接口模式。
3. 为正常流程、边界条件和错误恢复补充自动测试。
4. 运行本 README 中的本地验证命令。
5. 在 Pull Request 中说明变更范围、验证结果、兼容性影响和回滚方式。

项目文档和必要代码注释使用简体中文。前端改动需同时验证亮色与暗色模式，并保持不同业务页面使用各自独立的接口路径。

## 已知限制

- 目前只识别六位沪深证券代码，不覆盖所有市场与品种规则。
- 行情数据质量与免费数据源可用性相关，分钟 OHLC 不是交易所原始逐笔结果。
- 回测引擎基于 K 线和确定性成交假设，不模拟盘口深度、停牌、涨跌停队列或真实撮合延迟。
- 项目没有接入券商交易、实时行情或投资组合级风险管理。
- 公开快照链接可匿名访问，请只分享适合公开的信息。

## 许可证

仓库根目录目前尚未提供项目级 `LICENSE`，因此不能默认将整个项目视为已按某种开源许可证授权。[`frontend/LICENSE`](./frontend/LICENSE) 仅说明其对应前端上游代码的 MIT 许可。


## 免责声明

本项目仅用于软件开发、教学和历史数据研究。任何回测表现都不代表未来收益，项目作者和贡献者不对基于本项目作出的交易或投资决策承担责任。
