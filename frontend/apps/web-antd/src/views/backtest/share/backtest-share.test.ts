import type { PublicBacktestShare } from '#/api';

import { describe, expect, it } from 'vitest';

import {
  formatMoney,
  formatPercent,
  STRATEGY_TITLES,
  strategyExecutionFields,
  strategyParameterFields,
} from './backtest-share';

function shareFixture(
  strategy: PublicBacktestShare['strategy'],
): PublicBacktestShare {
  const commonParameters = {
    end: '2026-07-20',
    initial_cash: 100_000,
    start: '2025-07-21',
    symbol: '600519',
  };
  let parameters;
  switch (strategy) {
    case 'daily_drop': {
      parameters = {
        ...commonParameters,
        drop_threshold: 0.03,
        quantity_per_add: 100,
        take_profit_threshold: 0.05,
      };
      break;
    }
    case 'drawdown': {
      parameters = {
        ...commonParameters,
        drawdown_threshold: 0.02,
        quantity_per_add: 100,
        take_profit_threshold: 0.05,
      };
      break;
    }
    case 'grid': {
      parameters = {
        ...commonParameters,
        grid_count: 10,
        interval: '1d',
        lower_price: 80,
        quantity_per_grid: 100,
        upper_price: 120,
      };
      break;
    }
    case 'position_loss': {
      parameters = {
        ...commonParameters,
        position_loss_threshold: 0.02,
        quantity_per_add: 200,
        take_profit_threshold: 0.06,
      };
      break;
    }
  }
  const metrics = {
    add_signal_count: 2,
    buy_count: 3,
    capital_return: 0.2,
    capital_turnover_value: 25_000,
    completed_cycle_count: 1,
    current_price_drawdown: 0.04,
    drawdown_reference_price: 125,
    ending_cash: 70_000,
    ending_position: 300,
    executed_add_count: 2,
    grid_trade_count: 4,
    liquidation_count: 1,
    max_position: 500,
    realized_pnl: 4000,
    sell_count: 2,
    skipped_add_count: 0,
    skipped_order_count: 1,
    transaction_count: 5,
    unrealized_pnl: 1000,
  };

  return {
    created_at: '2026-07-22T06:00:00Z',
    parameters,
    result: { metrics },
    schema_version: 2,
    strategy,
    token: '00000000-0000-4000-8000-000000000001',
  } as unknown as PublicBacktestShare;
}

describe('公开回测快照展示映射', () => {
  it('完整区分四种策略的参数', () => {
    const grid = strategyParameterFields(shareFixture('grid'));
    const dip = strategyParameterFields(shareFixture('daily_drop'));
    const loss = strategyParameterFields(shareFixture('position_loss'));
    const drawdown = strategyParameterFields(shareFixture('drawdown'));

    expect(grid).toEqual(
      expect.arrayContaining([
        { label: 'K 线周期', value: '日线' },
        { label: '网格数量', value: '10' },
        { label: '每格数量', value: '100 股/份' },
      ]),
    );
    expect(dip).toContainEqual({ label: '当日下跌阈值', value: '3.00%' });
    expect(loss).toContainEqual({
      label: '持仓净亏损分档',
      value: '2.00%',
    });
    expect(loss).toContainEqual({
      label: '基础建仓/加仓数量',
      value: '200 股/份',
    });
    expect(drawdown).toContainEqual({
      label: '回撤买入档位',
      value: '2.00%',
    });
    expect(drawdown).toContainEqual({
      label: '累计净收益清仓阈值',
      value: '5.00%',
    });
  });

  it('固定金额分享与固定数量互斥展示', () => {
    const amountShare = shareFixture('daily_drop');
    const amountParameters = amountShare.parameters as {
      amount_per_add?: number;
      quantity_per_add?: number;
    };
    delete amountParameters.quantity_per_add;
    amountParameters.amount_per_add = 20_000;

    const fields = strategyParameterFields(amountShare);

    expect(fields).toContainEqual({
      label: '每次加仓金额',
      value: '¥20,000.00',
    });
    expect(fields.some((field) => field.label === '每次加仓数量')).toBe(false);
  });

  it('执行摘要不再展示旧资金指标并保留策略特有统计', () => {
    const grid = strategyExecutionFields(shareFixture('grid'));
    const dip = strategyExecutionFields(shareFixture('daily_drop'));
    const drawdown = strategyExecutionFields(shareFixture('drawdown'));

    expect(grid.some((field) => field.label === '最大资金支出')).toBe(false);
    expect(grid.some((field) => field.label === '平均占用资金')).toBe(false);
    expect(grid).toContainEqual({ label: '网格成交', value: '4 笔' });
    // 旧版快照没有 open_orders，不应出现期末挂单字段。
    expect(grid.some((field) => field.label === '期末买入挂单')).toBe(false);
    expect(dip).toContainEqual({ label: '执行加仓', value: '2 次' });
    expect(dip).toContainEqual({ label: '完成周期', value: '1 轮' });
    expect(drawdown).toContainEqual({
      label: '当前价格回撤',
      value: '4.00%',
    });
    expect(drawdown).toContainEqual({
      label: '本轮回撤高点',
      value: '¥125.00',
    });
  });

  it('新版网格快照展示期末挂单，越界方向明确提示未挂单', () => {
    const share = shareFixture('grid');
    (share.result as { open_orders?: unknown }).open_orders = {
      buy: 4.7,
      sell: null,
    };

    const fields = strategyExecutionFields(share);

    expect(fields).toContainEqual({
      label: '期末买入挂单',
      value: '¥4.70',
    });
    expect(fields).toContainEqual({
      label: '期末卖出挂单',
      value: '越出边界，未挂单',
    });
  });

  it('提供稳定的中文标题与金额比例格式', () => {
    expect(STRATEGY_TITLES.position_loss).toContain('持仓亏损');
    expect(STRATEGY_TITLES.drawdown).toContain('回撤买入');
    expect(formatMoney(12_345.6)).toBe('12,345.60');
    expect(formatPercent(0.0234)).toBe('2.34%');
    expect(formatPercent(0.0003, 4)).toBe('0.0300%');
  });
});
