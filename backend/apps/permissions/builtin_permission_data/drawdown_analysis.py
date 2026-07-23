"""回撤收益分析页面与接口权限。"""

DRAWDOWN_ANALYSIS_PERMISSIONS = [
    {
        "code": "backtest:drawdown-analysis:view",
        "name": "回撤收益分析查看",
        "method": "GET",
        "page_path": "/backtest/drawdown-analysis",
        "path": "/api/drawdown-analyses/coverage/{symbol}/",
        "route": "DrawdownAnalysis",
        "type": "menu",
        "order": 150,
    },
    {
        "code": "backtest:drawdown-analysis:run",
        "name": "执行回撤收益分析",
        "component_key": "backtest.drawdown-analysis-run-button",
        "method": "POST",
        "page_path": "/backtest/drawdown-analysis",
        "parent": "backtest:drawdown-analysis:view",
        "path": "/api/drawdown-analyses/run/",
        "route": "DrawdownAnalysis",
        "type": "button",
        "ui_action_key": "run-drawdown-analysis",
        "order": 151,
    },
]
