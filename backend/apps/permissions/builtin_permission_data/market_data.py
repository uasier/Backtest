"""行情 K 线页面与接口权限。"""

MARKET_DATA_PERMISSIONS = [
    {
        "code": "market:kline:view",
        "name": "K线行情查看",
        "method": "GET",
        "page_path": "/market/kline",
        "path": "/api/kline/{symbol}/",
        "route": "KlineMarket",
        "type": "menu",
        "order": 100,
    },
    {
        "code": "market:kline:extract",
        "name": "五年行情提取",
        "component_key": "market.kline-extract-button",
        "method": "POST",
        "page_path": "/market/kline",
        "parent": "market:kline:view",
        "path": "/api/kline/extractions/",
        "route": "KlineMarket",
        "type": "button",
        "ui_action_key": "extract-market-data",
        "order": 101,
    },
]
