"""持仓亏损分档加仓回测页面与接口权限。"""

POSITION_LOSS_BACKTEST_PERMISSIONS = [
    {
        "code": "backtest:position-loss:view",
        "name": "持仓亏损加仓回测查看",
        "method": "GET",
        "page_path": "/backtest/position-loss",
        "path": "/api/position-loss-backtests/coverage/{symbol}/",
        "route": "PositionLossBacktest",
        "type": "menu",
        "order": 130,
    },
    {
        "code": "backtest:position-loss:run",
        "name": "执行持仓亏损加仓回测",
        "component_key": "backtest.position-loss-run-button",
        "method": "POST",
        "page_path": "/backtest/position-loss",
        "parent": "backtest:position-loss:view",
        "path": "/api/position-loss-backtests/run/",
        "route": "PositionLossBacktest",
        "type": "button",
        "ui_action_key": "run-position-loss-backtest",
        "order": 131,
    },
]
