# 网格回测后端

Django 4.2 + DRF 后端，提供本地账号密码认证、SimpleJWT、RBAC、用户级交易费用、沪深行情提取、Parquet K 线查询、固定价格网格、三类分档加仓、回撤收益交易日分析、动态菜单、缓存与结构化日志。

## 目录职责

```text
backend/
├── config/            Django 设置与根路由
├── apps/accounts/     本地用户、密码、JWT、用户管理
├── apps/permissions/  角色、权限点、角色授权、用户直授
├── apps/metadata/     菜单、权限码与兼容接口
├── apps/market_data/  五年行情任务、下载校验、多周期聚合与范围查询
├── apps/grid_backtest/ 只读快照适配与动态双向委托网格回测引擎
├── apps/dip_buy_backtest/ 只读日线适配与三类分档加仓回测引擎
├── apps/drawdown_analysis/ 逐日回撤与目标收益交易日分析
├── apps/trading_fees/  用户级交易费用、默认值与当前用户接口
├── apps/common/       日志、异常、缓存与 trace
├── data/              默认 SQLite 与 market_data 行情快照
└── manage.py
```

## 启动

```bash
cd backend
uv sync --dev
uv run python manage.py migrate
uv run python manage.py runserver 0.0.0.0:40001
```

默认数据库为 `data/grid_backtest.sqlite3`。根目录 `.env` 中的相对 `SQLITE_NAME` 始终按项目根目录解析，不受执行命令时所在目录影响。

## 主要接口

| 模块 | 接口 |
| --- | --- |
| 初始化状态与首管理员 | `/api/auth/setup-status/`、`/api/auth/bootstrap-admin/` |
| 普通注册 | `/api/auth/register/`（注册后待管理员审批） |
| 账号密码与 JWT | `/api/auth/login/`、`/api/auth/refresh/`、`/api/auth/logout/` |
| 当前用户与改密 | `/api/auth/me/`、`/api/auth/change-password/` |
| 本地用户管理与审批 | `/api/system/users/*`、`/api/system/users/{id}/approval/` |
| 权限管理 | `/api/permissions/*` |
| 五年行情提取与状态 | `/api/kline/extractions/`、`/api/kline/extractions/{symbol}/` |
| K 线覆盖与范围查询 | `/api/kline/{symbol}/coverage/`、`/api/kline/{symbol}/` |
| 网格回测 | `/api/grid-backtests/market-data/*`、`/api/grid-backtests/coverage/{symbol}/`、`/api/grid-backtests/run/` |
| 跌幅加仓回测 | `/api/dip-buy-backtests/market-data/*`、`/api/dip-buy-backtests/coverage/{symbol}/`、`/api/dip-buy-backtests/run/` |
| 持仓亏损加仓回测 | `/api/position-loss-backtests/market-data/*`、`/api/position-loss-backtests/coverage/{symbol}/`、`/api/position-loss-backtests/run/` |
| 回撤买入回测 | `/api/drawdown-buy-backtests/market-data/*`、`/api/drawdown-buy-backtests/coverage/{symbol}/`、`/api/drawdown-buy-backtests/run/` |
| 回撤收益分析 | `/api/drawdown-analyses/market-data/*`、`/api/drawdown-analyses/coverage/{symbol}/`、`/api/drawdown-analyses/run/` |
| 公开回测快照 | 四个策略各自的 `/shares/` 创建路径、`/api/public/backtest-shares/{token}/` 匿名读取路径 |
| 当前用户交易费用 | `GET/PUT /api/trading-fees/me/` |
| 菜单与权限码 | `/api/menu/all`、`/api/auth/access-codes/` |

## 行情数据口径

行情应用复用 `hs300-etf-minute-data` 的证券识别、公共节点切换、完整 240 分钟网格和日 K 对账。下载在后台线程执行，同代码通过数据库条件唯一约束只允许一个活动任务；进度超过配置阈值未更新时，下次提取会把旧任务标记为失败并重新创建。

首次提取使用完整五年区间。已有成功快照时，任务只请求 `actual_end + 1` 到新目标日，再读取旧 `raw.parquet`、追加新数据、重跑完整性闸门并裁剪到新的滚动五年区间。时间重叠或任一交易日不足 240 条时任务失败，旧快照不受影响。无新交易日时直接复用旧快照。

成功任务生成不可变目录，包含 `raw.parquet`、`1m.parquet`、`5m.parquet`、`15m.parquet`、`30m.parquet`、`60m.parquet`、`1d.parquet`、`metadata.json` 和 `quality.json`。只有任务状态写为 `succeeded` 后查询才会使用该目录，因此下载或聚合失败不会暴露半成品。

分钟源没有可严格核验的原始开高低。1 分钟 K 线按分钟收盘路径重建；5 分钟及以上周期按上午/下午交易时段独立分桶，避免 60 分钟线跨午休，并使用以下统一聚合规则：

- `open`：第一条 `open`
- `high`：区间最高 `high`
- `low`：区间最低 `low`
- `close`：最后一条 `close`
- `volume`：区间 `volume` 之和（股/份）

查询使用 pyarrow 的 Parquet 时间过滤，单次最多返回 2000 根；超限返回 `400`、实际数量与建议周期，不做静默截断。

## 用户交易费用实现

`apps.trading_fees.TradingFeeConfig` 与本地用户一对一关联，保存佣金率、最低佣金、卖出印花税率和单边滑点。比例字段统一存小数比率，最低佣金存元；接口仅使用 `request.user`，不接受用户 ID。GET 在没有配置行时直接返回统一系统默认值和 `is_customized=false`，不会产生读请求写入；PUT 使用同一行幂等更新。

配置页专属权限为 `account:trading-fee:view/update`。网格、跌幅加仓、持仓亏损加仓与回撤买入的 coverage 和 run 视图都把当前用户传给各自服务：coverage 覆盖响应 `defaults`，run 以 Decimal 再次读取数据库并作为计算的权威费用，不接收客户端费用覆盖。执行结果返回 `trading_fees` 和 `trading_fee_source`，可核对实际采用值。因此回测页面无需调用配置页 API，四个回测页面分别使用独立业务接口。

## 网格回测实现

网格页面的 `market-data/prepare` 与 `market-data/status` 是页面专属路径，内部复用 `market_data` 的异步首次提取、增量更新和状态查询视图，权限码固定为 `backtest:grid:view`。`apps.grid_backtest.services` 仍只选择最近成功快照并读取预生成 Parquet；coverage 将同一次查询得到的最近五年日线作为 `kline` 返回，不增加 Parquet I/O。`engine.py` 是不访问数据库的纯计算模块：以首根收盘价为基准挂一买一卖双向委托，任一笔成交后以成交价为新基准重挂；委托间距支持固定价差（price）与固定涨跌幅（percent），单笔规模支持固定股数（quantity）与固定金额（amount，按委托价折算并向下取整到一手，不足一手跳过）；初始持仓按首根收盘价确认成本，现金/持仓约束、FIFO 成本、费用/滑点、净值与最大回撤均在一次同步计算中完成，响应额外返回期末仍在挂着的双向委托 `open_orders`。每个权益点额外返回扣除预计卖出滑点、佣金和印花税后的持仓净盈亏比例。引擎将每笔买卖交给共享资金周转跟踪器，按买入成交额和 FIFO 持有自然日返回资金周转值与资金收益率；原持仓成本队列继续只用于持仓盈亏计算。输入继续沿用单次最多 2000 根 K 线的资源边界，成交详情也最多返回 2000 条，超出部分保留统计并明确标记截断。

同根 K 线的路径固定为阳线“开低高收”、阴线“开高低收”，并从上一收盘处理跳空；这是可重复的模拟约定，不是对历史逐笔成交顺序的推断。行情未复权、分钟 OHLC 重建和费用参数均随响应返回警告。

## 跌幅加仓回测实现

跌幅加仓、持仓亏损和回撤买入页面分别提供独立的 `market-data/prepare`、`market-data/status`、coverage 与 run 路径，准备/状态视图复用 `market_data` 实现但覆盖为各自 `backtest:*:view` 权限码。`apps.dip_buy_backtest.services` 只读取最近成功快照的 `1d.parquet`，coverage 复用同一次查询结果返回最近五年 `kline` 与策略默认值；策略引擎不新增结果表。

纯计算引擎支持三个由独立接口固定选择的模式：“跌幅加仓”按当日收盘相对前收跌幅生成信号；“持仓亏损加仓”首日开盘建仓，再按整体净持仓亏损的连续档位生成信号；“回撤买入”维护本轮最高收盘价，并在累计回撤依次达到一个或多个配置档位时逐次生成买入信号，创出新高或清仓后重置档位。三个模式都以“预计净清仓额相对持仓总成本的收益率”生成全量清仓信号。预计净清仓额包含卖出滑点、佣金和印花税，买入成本包含佣金。除首日建仓外，信号统一在下一交易日开盘成交；清仓优先，清仓后允许开启新周期，现金不足的后续加仓会被跳过。区间末信号不回填成交，并通过 `pending_signal`、统计和警告明确返回。

三类策略的请求必须在 `quantity_per_add` 与 `amount_per_add` 中二选一。数量模式继续要求 100 的正整数倍；金额模式按下一交易日含滑点买入价计算 `floor(amount / price / 100) × 100`，保证实际数量为整手。固定金额只约束证券成交额，佣金在预算之外另计；金额不足一手时普通加仓记为未执行，持仓亏损策略首次建仓则返回明确错误。结果和公开分享都会返回或展示实际选择的加仓方式。

算法单次线性扫描日线，时间复杂度为 `O(n+t)`，净值曲线空间复杂度为 `O(n)`，资金批次空间复杂度为 `O(t)`，其中 `t` 为成交数；日线和成交详情均限制为最多 2000 条。返回值包含净值、持仓、每个权益点的净持仓盈亏比例、回撤买入的基准价与当前价格回撤、费用、已实现/未实现盈亏、信号/成交/清仓周期统计和成交明细。三个模式继续用含买入费的 `position_cost` 计算持仓净盈亏，同时通过 `apps.common.backtest_metrics` 按逐笔成交计算资金周转值和资金收益率。

网格及三个分档加仓策略的资金周转公式固定为：`capital_turnover_value = sum(buy_notional × inclusive_holding_days) / inclusive_backtest_days`、`capital_return = (final_value - initial_cash) / capital_turnover_value`。买入成交额不含佣金，买卖日均计入，同日买卖计一天，部分卖出按 FIFO 归属，期末未卖批次计至回测结束日。没有买入时两项指标均返回零。该跟踪只在既有成交路径上进行，不增加数据库读取或接口调用。

## 回撤收益分析实现

`apps.drawdown_analysis` 使用独立的行情准备、状态、coverage 与 run 路径以及 `backtest:drawdown-analysis:view/run` 权限，不共享其他页面的业务接口。分析固定读取日线：正向扫描维护运行最高收盘价，逐日返回当前回撤和截至当日最大回撤；当前回撤达到阈值的每一天都是独立候选买点。

每个候选买点以当日收盘价为分析基准，从下一交易日起查找首次收盘达到目标收益的日期。引擎使用区间最大值树完成首次命中查询，总时间复杂度为 `O(n log n)`、空间复杂度为 `O(n)`，避免逐点向后扫描的 `O(n²)`。未达标点返回空目标日期、空达标交易日和区间内已观察交易日；摘要返回候选数、达标率以及平均、中位、最短和最长达标交易日。该页面不模拟实际成交、资金、仓位或费用，未复权影响随响应明确提示。

## 公开回测快照实现

`apps.backtest_shares.BacktestShare` 以 UUID 公开令牌标识一份不可变快照，JSONField 分别保存经策略 Serializer 清洗后的参数和后端权威结果。所有模型字段都有中文 `verbose_name`；创建人仅用于内部归属，删除账号时置空，不写入公开响应。资金周转指标对应快照协议版本 `2`；版本 1 的旧快照保持不变，公开页面会要求分享者重新生成链接。

四个页面分别使用 `/api/grid-backtests/shares/`、`/api/dip-buy-backtests/shares/`、`/api/position-loss-backtests/shares/` 和 `/api/drawdown-buy-backtests/shares/`，创建视图继承同一基类，但各自绑定专属 Serializer、`execute_*` 服务和 run 权限码。服务端不接受客户端传入的结果，而是按参数重新执行回测后一次保存，保证参数、费用和表现同源。

`GET /api/public/backtest-shares/{token}/` 显式使用 `AllowAny` 且禁用该视图的身份解析，使无登录状态或浏览器残留无效令牌时均可只读访问。公开响应仅包含分享令牌、策略、参数、结果、协议版本和创建时间。权益点和成交明细继续受原回测的 2000 条上限约束，不引入无界存储或新依赖。

## 管理命令

```bash
uv run python manage.py bootstrap_super_admin --username admin --password '<强密码>'
uv run python manage.py set_super_admin --username '<本地用户名>'
uv run python manage.py sync_builtin_permissions
uv run python manage.py sanitize_legacy_passwords
uv run python manage.py cleanup_abnormal_response_logs
```

## 账号初始化与注册审批

空用户表时，`setup-status` 返回 `requires_admin_setup=true`，前端会自动打开首管理员向导；此阶段普通注册接口会拒绝请求。首管理员创建后，普通注册固定创建 `member` 角色和 `pending` 审批状态，不能自行指定角色。管理员使用独立的 `system:user:approval` 权限批准或拒绝申请。

账号启停和注册审批是两个独立状态：只有 `is_active=true` 且 `approval_status=approved` 的账号可以登录、刷新令牌或使用已有访问令牌。后台直接创建的用户默认为已批准。

## 验证

```bash
uv run python manage.py check
uv run python manage.py makemigrations --check --dry-run
uv run python manage.py migrate --check
uv run python manage.py test apps config
uv run ruff check apps config
python3 -m compileall -q apps config
```

旧账号目录数据库无法直接套用本次重建后的初始迁移；请从空 SQLite 创建账号与授权。`accounts.0002` 会把已有本地账号默认迁移为已批准；`accounts.0003` 会永久删除用户表中的 `adb_port` 列。`trading_fees.0001` 只新增用户费用表，回退时会删除已保存费用；`backtest_shares.0001` 只新增回测快照表，回退时会删除已分享参数和结果；`backtest_shares.0002` 只扩展策略类型；`backtest_shares.0003` 只把新快照的默认协议版本改为 2，不改写旧快照。回退前应导出需保留的数据和版本 2 快照，完整回滚时必须同时恢复旧代码和旧数据库备份。
