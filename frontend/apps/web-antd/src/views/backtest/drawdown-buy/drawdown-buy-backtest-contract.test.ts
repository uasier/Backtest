import { readFileSync } from 'node:fs';
import { dirname, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

import { describe, expect, it } from 'vitest';

const currentDir = dirname(fileURLToPath(import.meta.url));

function readSource(relativePath: string) {
  return readFileSync(resolve(currentDir, relativePath), 'utf8');
}

describe('回撤买入独立页面契约', () => {
  it('使用独立菜单、权限、接口和固定回撤策略', () => {
    const api = readSource('../../../api/drawdown-buy-backtest.ts');
    const klineCard = readSource('../components/backtest-kline-card.vue');
    const page = readSource('index.vue');
    const sharedPage = readSource('../dip-buy/index.vue');
    const routes = readSource('../../../router/routes/modules/backtest.ts');

    expect(api).toContain('/drawdown-buy-backtests/coverage/');
    expect(api).toContain('/drawdown-buy-backtests/market-data/prepare/');
    expect(api).toContain('/drawdown-buy-backtests/market-data/status/');
    expect(api).toContain('/drawdown-buy-backtests/run/');
    expect(api).toContain('/drawdown-buy-backtests/shares/');
    expect(api).not.toContain('/dip-buy-backtests/');
    expect(api).not.toContain('/position-loss-backtests/');
    expect(page).toContain('strategy-type="drawdown"');
    expect(routes).toContain("name: 'DrawdownBuyBacktest'");
    expect(routes).toContain("path: '/backtest/drawdown-buy'");
    expect(routes).toContain("permissionCode: 'backtest:drawdown-buy:view'");
    expect(sharedPage).toContain('回撤买入档位（%）');
    expect(sharedPage).toContain('每次加仓金额（元）');
    expect(sharedPage).toContain('固定金额与固定数量互斥');
    expect(sharedPage).toContain('amount_per_add');
    expect(sharedPage).toContain('累计净收益清仓阈值（%）');
    expect(sharedPage).toContain('本轮最高收盘价');
    expect(sharedPage).toContain('drawdown_threshold');
    expect(sharedPage).toContain("'backtest:drawdown-buy:run'");
    expect(sharedPage).toContain('prepareDrawdownBuyBacktestMarketDataApi');
    expect(sharedPage).toContain('getDrawdownBuyBacktestMarketDataStatusApi');
    expect(sharedPage).toContain('runDrawdownBuyBacktestApi');
    expect(sharedPage).toContain('createDrawdownBuyBacktestShareApi');
    expect(sharedPage).toContain('当前价格回撤');
    expect(sharedPage).toContain('本轮回撤高点');
    expect(sharedPage).toContain('资金周转值');
    expect(sharedPage).toContain('资金收益率');
    expect(sharedPage).toContain('各批买入成交额×持有自然日÷回测总自然日');
    expect(sharedPage).toContain('总收益金额÷资金周转值');
    expect(sharedPage).not.toContain('平均资金利用率');
    expect(sharedPage).not.toContain('利用资金收益率');
    expect(sharedPage).toContain('<BacktestKlineCard');
    expect(klineCard).toContain('最近五年日线');
    expect(klineCard).toContain('不能选择数据为空的日期');
    expect(sharedPage).toContain('默认回测近五年');
    expect(sharedPage).toContain("trade.reason === 'drawdown_add'");
    expect(sharedPage).toContain(':is-dark="isDark"');
    expect(sharedPage).toContain(':trades="result.trades"');
  });
});
