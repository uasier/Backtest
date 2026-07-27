import { readFileSync } from 'node:fs';
import { dirname, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

import { describe, expect, it } from 'vitest';

const currentDir = dirname(fileURLToPath(import.meta.url));

function readSource(relativePath: string) {
  return readFileSync(resolve(currentDir, relativePath), 'utf8');
}

describe('网格回测页面契约', () => {
  it('自动准备行情并完整展示 K 线、参数、净值、明细和亮暗主题', () => {
    const api = readSource('../../../api/grid-backtest.ts');
    const chart = readSource('../components/equity-chart.vue');
    const klineCard = readSource('../components/backtest-kline-card.vue');
    const marketDataStatus = readSource('../components/market-data-status.vue');
    const page = readSource('index.vue');

    expect(api).toContain('/grid-backtests/market-data/prepare/');
    expect(api).toContain('/grid-backtests/market-data/status/');
    expect(api).toContain('/grid-backtests/coverage/');
    expect(api).toContain('/grid-backtests/run/');
    expect(api).not.toContain('/kline/');
    expect(chart).toContain('LineSeries');
    expect(chart).toContain('props.isDark');
    expect(chart).toContain('subscribeCrosshairMove(handleCrosshairMove)');
    expect(chart).toContain('unsubscribeCrosshairMove(handleCrosshairMove)');
    expect(chart).toContain('createSeriesMarkers(strategySeries)');
    expect(chart).toContain('fixLeftEdge: true');
    expect(chart).toContain('fixRightEdge: true');
    expect(chart).toContain('minBarSpacing: equityMinimumBarSpacing');
    expect(chart).toContain('持仓数量');
    expect(chart).toContain('持仓市值');
    expect(chart).toContain('当前持仓盈亏');
    expect(chart).toContain('现金');
    expect(chart).toContain('买入持有市值');
    expect(api).toContain('position_value: number;');
    expect(api).toContain('position_pnl_ratio: number;');
    expect(api).toContain('cash: number;');
    expect(api).toContain('capital_turnover_value: number;');
    // 分母过小时资金收益率不可解释，类型必须允许 null，页面据此展示占位。
    expect(api).toContain('capital_return: null | number;');
    expect(api).toContain('average_exposure: number;');
    expect(page).toContain('平均持仓敞口');
    expect(page).toContain('该比率不可解释');
    expect(api).not.toContain('capital_utilization: number;');
    expect(api).not.toContain('utilized_capital_return: number;');
    expect(api).toContain('open_orders: GridBacktestOpenOrders;');
    expect(api).not.toContain('grid_count');
    expect(api).not.toContain('quantity_per_grid');
    expect(api).not.toContain('grid_levels');
    expect(page).toContain('prepareBacktestMarketData');
    expect(page).toContain('prepareGridBacktestMarketDataApi');
    expect(page).toContain('导入/更新并加载');
    expect(page).toContain('<MarketDataStatus');
    expect(page).toContain('<BacktestKlineCard');
    expect(klineCard).toContain('KlineChart');
    expect(klineCard).toContain(':is-dark="isDark"');
    expect(klineCard).toContain('最近五年日线');
    expect(klineCard).toContain('不能选择数据为空的日期');
    expect(page).toContain('默认加载近五年');
    expect(marketDataStatus).toContain('<Progress');
    expect(marketDataStatus).toContain('增量更新失败，已加载原有数据');
    expect(page).toContain('佣金率（%）');
    expect(page).toContain('卖出印花税率（%）');
    expect(page).toContain('单边滑点（%）');
    expect(page).toContain('执行时后端按当前账号重新读取');
    expect(page).toContain('本次实际采用');
    expect(page).toContain('data.trading_fees');
    expect(page).toContain('onActivated(refreshTradingFees)');
    expect(page.match(/\sdisabled\s/g)).toHaveLength(4);
    expect(page).toContain('权益与买入持有');
    expect(page).toContain('资金周转值');
    expect(page).toContain('资金收益率');
    expect(page).toContain('各批买入成交额×持有自然日÷回测总自然日');
    expect(page).toContain('总收益金额÷资金周转值');
    expect(page).not.toContain('平均资金利用率');
    expect(page).not.toContain('利用资金收益率');
    expect(page).toContain('资金周转口径');
    expect(page).toContain(':trades="result.trades"');
    expect(page).toContain('成交明细');
    expect(page).toContain('回测假设与数据限制');
    expect(page).toContain(':is-dark="isDark"');
    // 四步操作指引：步骤条、首笔委托预览、运行按钮禁用原因与期末挂单展示。
    expect(page).toContain('<Steps');
    expect(page).toContain(':current="currentStep"');
    expect(page).toContain('导入行情');
    expect(page).toContain('第 2 步 · 策略参数设置');
    expect(page).toContain('第 3 步 · 开始网格回测');
    expect(page).toContain('首笔双向委托预览');
    expect(page).toContain('runDisabledReason');
    expect(page).toContain('期末买入挂单');
    expect(page).toContain('期末卖出挂单');
    expect(page).toContain('result.open_orders.buy');
  });
});
