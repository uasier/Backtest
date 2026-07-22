"""回撤档位买入回测页面与接口权限。"""

DRAWDOWN_BUY_BACKTEST_PERMISSIONS = [
    {
        "code": "backtest:drawdown-buy:view",
        "name": "回撤买入回测查看",
        "method": "GET",
        "page_path": "/backtest/drawdown-buy",
        "path": "/api/drawdown-buy-backtests/coverage/{symbol}/",
        "route": "DrawdownBuyBacktest",
        "type": "menu",
        "order": 140,
    },
    {
        "code": "backtest:drawdown-buy:run",
        "name": "执行回撤买入回测",
        "component_key": "backtest.drawdown-buy-run-button",
        "method": "POST",
        "page_path": "/backtest/drawdown-buy",
        "parent": "backtest:drawdown-buy:view",
        "path": "/api/drawdown-buy-backtests/run/",
        "route": "DrawdownBuyBacktest",
        "type": "button",
        "ui_action_key": "run-drawdown-buy-backtest",
        "order": 141,
    },
]
