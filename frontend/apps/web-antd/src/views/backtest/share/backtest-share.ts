import type {
  BacktestShareStrategy,
  PublicBacktestShare,
} from '#/api/backtest-share';

import { KLINE_INTERVAL_LABELS } from '../../market/kline/interval';

export const STRATEGY_TITLES: Record<BacktestShareStrategy, string> = {
  daily_drop: '跌幅加仓自动交易回测',
  drawdown: '回撤买入自动交易回测',
  grid: '固定价格网格回测',
  position_loss: '持仓亏损加仓自动交易回测',
};

export interface BacktestShareField {
  /** 公开页展示的中文字段名称。 */
  label: string;
  /** 按金额、比例或数量口径格式化后的字段值。 */
  value: string;
}

export function formatMoney(value: number) {
  return new Intl.NumberFormat('zh-CN', {
    maximumFractionDigits: 2,
    minimumFractionDigits: 2,
  }).format(value);
}

export function formatPercent(value: number, digits = 2) {
  return `${(value * 100).toFixed(digits)}%`;
}

export function strategyParameterFields(
  share: PublicBacktestShare,
): BacktestShareField[] {
  const parameters = share.parameters;
  const common = [
    { label: '证券代码', value: parameters.symbol },
    { label: '开始日期', value: parameters.start },
    { label: '结束日期', value: parameters.end },
    {
      label: '初始资金',
      value: `¥${formatMoney(parameters.initial_cash)}`,
    },
  ];

  if (share.strategy === 'grid') {
    return [
      ...common,
      {
        label: 'K 线周期',
        value:
          share.parameters.interval === 'auto'
            ? '自动选择'
            : KLINE_INTERVAL_LABELS[share.parameters.interval],
      },
      {
        label: '网格下界',
        value: formatMoney(share.parameters.lower_price),
      },
      {
        label: '网格上界',
        value: formatMoney(share.parameters.upper_price),
      },
      { label: '网格数量', value: String(share.parameters.grid_count) },
      {
        label: '每格数量',
        value: `${share.parameters.quantity_per_grid} 股/份`,
      },
    ];
  }

  let threshold: BacktestShareField;
  if (share.strategy === 'daily_drop') {
    threshold = {
      label: '当日下跌阈值',
      value: formatPercent(share.parameters.drop_threshold),
    };
  } else if (share.strategy === 'drawdown') {
    threshold = {
      label: '回撤买入档位',
      value: formatPercent(share.parameters.drawdown_threshold),
    };
  } else {
    threshold = {
      label: '持仓净亏损分档',
      value: formatPercent(share.parameters.position_loss_threshold),
    };
  }
  const amountPerAdd =
    'amount_per_add' in share.parameters
      ? share.parameters.amount_per_add
      : undefined;
  const addSizing =
    typeof amountPerAdd === 'number'
      ? {
          label:
            share.strategy === 'position_loss'
              ? '基础建仓/加仓金额'
              : '每次加仓金额',
          value: `¥${formatMoney(amountPerAdd)}`,
        }
      : {
          label:
            share.strategy === 'position_loss'
              ? '基础建仓/加仓数量'
              : '每次加仓数量',
          value: `${share.parameters.quantity_per_add} 股/份`,
        };
  return [
    ...common,
    threshold,
    {
      label:
        share.strategy === 'drawdown'
          ? '累计净收益清仓阈值'
          : '整体浮盈清仓阈值',
      value: formatPercent(share.parameters.take_profit_threshold),
    },
    addSizing,
  ];
}

export function strategyExecutionFields(
  share: PublicBacktestShare,
): BacktestShareField[] {
  const metrics = share.result.metrics;
  const common = [
    {
      label: '期末现金',
      value: `¥${formatMoney(metrics.ending_cash)}`,
    },
    {
      label: '期末持仓',
      value: `${metrics.ending_position} 股/份`,
    },
    {
      label: '已实现盈亏',
      value: `¥${formatMoney(metrics.realized_pnl)}`,
    },
    {
      label: '未实现盈亏',
      value: `¥${formatMoney(metrics.unrealized_pnl)}`,
    },
    {
      label: '成交笔数',
      value: `${metrics.transaction_count} 笔`,
    },
  ];

  if (share.strategy === 'grid') {
    const gridMetrics = share.result.metrics;
    return [
      ...common,
      { label: '网格成交', value: `${gridMetrics.grid_trade_count} 笔` },
      { label: '买入次数', value: `${gridMetrics.buy_count} 次` },
      { label: '卖出次数', value: `${gridMetrics.sell_count} 次` },
      {
        label: '跳过订单',
        value: `${gridMetrics.skipped_order_count} 笔`,
      },
    ];
  }

  const addMetrics = share.result.metrics;
  const strategyFields = [
    ...common,
    { label: '加仓信号', value: `${addMetrics.add_signal_count} 次` },
    { label: '执行加仓', value: `${addMetrics.executed_add_count} 次` },
    { label: '清仓次数', value: `${addMetrics.liquidation_count} 次` },
    { label: '完成周期', value: `${addMetrics.completed_cycle_count} 轮` },
    { label: '最大持仓', value: `${addMetrics.max_position} 股/份` },
    {
      label: '现金不足跳过',
      value: `${addMetrics.skipped_add_count} 次`,
    },
  ];
  if (share.strategy === 'drawdown') {
    strategyFields.push(
      {
        label: '当前价格回撤',
        value: formatPercent(addMetrics.current_price_drawdown),
      },
      {
        label: '本轮回撤高点',
        value: `¥${formatMoney(addMetrics.drawdown_reference_price)}`,
      },
    );
  }
  return strategyFields;
}
