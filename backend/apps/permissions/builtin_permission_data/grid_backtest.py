"""网格回测页面与接口权限。"""

GRID_BACKTEST_PERMISSIONS = [
    {
        "code": "backtest:grid:view",
        "name": "网格回测查看",
        "method": "GET",
        "page_path": "/backtest/grid",
        "path": "/api/grid-backtests/coverage/{symbol}/",
        "route": "GridBacktest",
        "type": "menu",
        "order": 110,
    },
    {
        "code": "backtest:grid:run",
        "name": "执行网格回测",
        "component_key": "backtest.grid-run-button",
        "method": "POST",
        "page_path": "/backtest/grid",
        "parent": "backtest:grid:view",
        "path": "/api/grid-backtests/run/",
        "route": "GridBacktest",
        "type": "button",
        "ui_action_key": "run-grid-backtest",
        "order": 111,
    },
]
