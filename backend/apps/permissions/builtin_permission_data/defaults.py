"""内置角色默认授权数据。"""

from .roles import ROLE_ADMIN, ROLE_MEMBER, ROLE_SUPER_ADMIN

REMOVED_BUILTIN_PERMISSION_CODES = set()
REMOVED_BUILTIN_ROLE_CODES = {"timesheet_approver", "ops_viewer"}

DEFAULT_ROLE_PERMISSIONS = {
    ROLE_MEMBER: [
        "account:trading-fee:view",
        "account:trading-fee:update",
        "backtest:dip-buy:view",
        "backtest:dip-buy:run",
        "backtest:drawdown-analysis:view",
        "backtest:drawdown-analysis:run",
        "backtest:drawdown-buy:view",
        "backtest:drawdown-buy:run",
        "backtest:grid:view",
        "backtest:grid:run",
        "backtest:position-loss:view",
        "backtest:position-loss:run",
        "market:kline:view",
        "market:kline:extract",
    ],
    ROLE_ADMIN: [
        "account:trading-fee:view",
        "account:trading-fee:update",
        "backtest:dip-buy:view",
        "backtest:dip-buy:run",
        "backtest:drawdown-analysis:view",
        "backtest:drawdown-analysis:run",
        "backtest:drawdown-buy:view",
        "backtest:drawdown-buy:run",
        "backtest:grid:view",
        "backtest:grid:run",
        "backtest:position-loss:view",
        "backtest:position-loss:run",
        "market:kline:view",
        "market:kline:extract",
        "system:admin",
        "system:user:list",
        "system:user:create",
        "system:user:update",
        "system:user:status",
        "system:user:password:reset",
        "system:user:approval",
        "system:user-role:list",
        "system:user-role:write",
        "system:permission:manage",
        "system:role:list",
        "system:role:create",
        "system:role:update",
        "system:role:delete",
        "system:role:permission:write",
        "system:permission:list",
        "system:permission:sync",
        "system:permission-matrix:read",
        "system:permission-matrix:write",
    ],
}

ROLE_PRIORITY = [ROLE_SUPER_ADMIN, ROLE_ADMIN, ROLE_MEMBER]
