"""用户交易费用设置页面与接口权限。"""

TRADING_FEE_PERMISSIONS = [
    {
        "code": "account:trading-fee:view",
        "name": "交易费用设置查看",
        "method": "GET",
        "page_path": "/settings/trading-fees",
        "path": "/api/trading-fees/me/",
        "route": "TradingFeeSettings",
        "type": "menu",
        "order": 130,
    },
    {
        "code": "account:trading-fee:update",
        "name": "更新自己的交易费用",
        "component_key": "account.trading-fee-save-button",
        "method": "PUT",
        "page_path": "/settings/trading-fees",
        "parent": "account:trading-fee:view",
        "path": "/api/trading-fees/me/",
        "route": "TradingFeeSettings",
        "type": "button",
        "ui_action_key": "save-my-trading-fees",
        "order": 131,
    },
]
