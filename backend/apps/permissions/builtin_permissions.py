"""内置 RBAC 角色与权限码定义，作为数据库初始化的唯一来源。"""

from .builtin_permission_data.defaults import (  # noqa: F401
    DEFAULT_ROLE_PERMISSIONS,
    REMOVED_BUILTIN_PERMISSION_CODES,
    REMOVED_BUILTIN_ROLE_CODES,
    ROLE_PRIORITY,
)
from .builtin_permission_data.dip_buy_backtest import DIP_BUY_BACKTEST_PERMISSIONS
from .builtin_permission_data.drawdown_analysis import DRAWDOWN_ANALYSIS_PERMISSIONS
from .builtin_permission_data.drawdown_buy_backtest import DRAWDOWN_BUY_BACKTEST_PERMISSIONS
from .builtin_permission_data.grid_backtest import GRID_BACKTEST_PERMISSIONS
from .builtin_permission_data.market_data import MARKET_DATA_PERMISSIONS
from .builtin_permission_data.organization import ORGANIZATION_PERMISSIONS
from .builtin_permission_data.position_loss_backtest import POSITION_LOSS_BACKTEST_PERMISSIONS
from .builtin_permission_data.roles import (  # noqa: F401
    BUILTIN_ROLES,
    ROLE_ADMIN,
    ROLE_MEMBER,
    ROLE_SUPER_ADMIN,
)
from .builtin_permission_data.trading_fees import TRADING_FEE_PERMISSIONS

BUILTIN_PERMISSIONS = [
    *DIP_BUY_BACKTEST_PERMISSIONS,
    *DRAWDOWN_ANALYSIS_PERMISSIONS,
    *DRAWDOWN_BUY_BACKTEST_PERMISSIONS,
    *GRID_BACKTEST_PERMISSIONS,
    *MARKET_DATA_PERMISSIONS,
    *ORGANIZATION_PERMISSIONS,
    *POSITION_LOSS_BACKTEST_PERMISSIONS,
    *TRADING_FEE_PERMISSIONS,
]


def split_permission_code(code: str) -> tuple[str, str, str]:
    parts = code.split(":")
    module = parts[0] if parts else "system"
    resource = parts[1] if len(parts) > 1 else ""
    action = ":".join(parts[2:]) if len(parts) > 2 else ""
    return module, resource, action
