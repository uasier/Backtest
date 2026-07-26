import { readFileSync } from 'node:fs';
import { dirname, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

import { describe, expect, it } from 'vitest';

const currentDir = dirname(fileURLToPath(import.meta.url));

function readSource(relativePath: string) {
  return readFileSync(resolve(currentDir, relativePath), 'utf8');
}

describe('持仓亏损加仓独立页面契约', () => {
  it('使用独立菜单、权限、接口和固定策略模式', () => {
    const api = readSource('../../../api/position-loss-backtest.ts');
    const klineCard = readSource('../components/backtest-kline-card.vue');
    const page = readSource('index.vue');
    const sharedPage = readSource('../dip-buy/index.vue');
    const routes = readSource('../../../router/routes/modules/backtest.ts');

    expect(api).toContain('/position-loss-backtests/coverage/');
    expect(api).toContain('/position-loss-backtests/market-data/prepare/');
    expect(api).toContain('/position-loss-backtests/market-data/status/');
    expect(api).toContain('/position-loss-backtests/run/');
    expect(api).not.toContain('/dip-buy-backtests/');
    expect(api).not.toContain('/grid-backtests/');
    expect(page).toContain('strategy-type="position_loss"');
    expect(routes).toContain("name: 'PositionLossBacktest'");
    expect(routes).toContain("path: '/backtest/position-loss'");
    expect(routes).toContain("permissionCode: 'backtest:position-loss:view'");
    expect(sharedPage).toContain('持仓净亏损分档（%）');
    expect(sharedPage).toContain('基础建仓/每次加仓金额（元）');
    expect(sharedPage).toContain('固定金额与固定数量互斥');
    expect(sharedPage).toContain('amount_per_add');
    expect(sharedPage).toContain('资金周转值');
    expect(sharedPage).toContain('资金收益率');
    expect(sharedPage).toContain('各批买入成交额×持有自然日÷回测总自然日');
    expect(sharedPage).toContain('总收益金额÷资金周转值');
    expect(sharedPage).not.toContain('平均资金利用率');
    expect(sharedPage).not.toContain('利用资金收益率');
    expect(sharedPage).toContain('资金周转口径');
    expect(sharedPage).toContain('position_loss_threshold');
    expect(sharedPage).toContain("'backtest:position-loss:run'");
    expect(sharedPage).toContain('preparePositionLossBacktestMarketDataApi');
    expect(sharedPage).toContain('getPositionLossBacktestMarketDataStatusApi');
    expect(sharedPage).toContain('<BacktestKlineCard');
    expect(klineCard).toContain('最近五年日线');
    expect(klineCard).toContain('不能选择数据为空的日期');
    expect(sharedPage).toContain('默认回测近五年');
    expect(sharedPage).toContain("trade.reason === 'initial_position'");
    expect(sharedPage).toContain("trade.reason === 'position_loss_add'");
    expect(sharedPage).toContain(':is-dark="isDark"');
    expect(sharedPage).toContain(':trades="result.trades"');
  });
});
