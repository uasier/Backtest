"""跌幅加仓回测页面与接口权限。"""

DIP_BUY_BACKTEST_PERMISSIONS = [
    {
        "code": "backtest:dip-buy:view",
        "name": "跌幅加仓回测查看",
        "method": "GET",
        "page_path": "/backtest/dip-buy",
        "path": "/api/dip-buy-backtests/coverage/{symbol}/",
        "route": "DipBuyBacktest",
        "type": "menu",
        "order": 120,
    },
    {
        "code": "backtest:dip-buy:run",
        "name": "执行跌幅加仓回测",
        "component_key": "backtest.dip-buy-run-button",
        "method": "POST",
        "page_path": "/backtest/dip-buy",
        "parent": "backtest:dip-buy:view",
        "path": "/api/dip-buy-backtests/run/",
        "route": "DipBuyBacktest",
        "type": "button",
        "ui_action_key": "run-dip-buy-backtest",
        "order": 121,
    },
]
