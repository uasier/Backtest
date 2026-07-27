import type { BacktestShareCreated } from './backtest-share';
import type {
  BacktestKlineSnapshot,
  KlineCoverage,
  MarketDataExtraction,
} from './kline';
import type { TradingFeeValues } from './trading-fees';

import { requestClient } from '#/api/request';

export type DipBuyStrategyType = 'daily_drop' | 'drawdown' | 'position_loss';

export type AddSizingMode = 'amount' | 'quantity';

export type AddSizingRequest =
  | {
      /** 每次加仓的证券成交金额，按实际价格向下换算为整手。 */
      amount_per_add: number;
      quantity_per_add?: never;
    }
  | {
      amount_per_add?: never;
      /** 每次加仓数量，必须是 100 的倍数。 */
      quantity_per_add: number;
    };

export interface DownAddSizingDefaults {
  add_sizing_mode: AddSizingMode;
  amount_per_add: number;
  quantity_per_add: number;
}

export interface DipBuyBacktestDefaults
  extends DownAddSizingDefaults, TradingFeeValues {
  drop_threshold: number;
  initial_cash: number;
  strategy_type: 'daily_drop';
  take_profit_threshold: number;
}

export interface DipBuyBacktestCoverage {
  coverage: KlineCoverage;
  defaults: DipBuyBacktestDefaults;
  exchange: string;
  kline: BacktestKlineSnapshot;
  latest_close: number;
  name: string;
  suggested_end: string;
  suggested_start: string;
  symbol: string;
  trading_fee_source: 'system' | 'user';
}

export interface DipBuyBacktestRequestBase {
  drop_threshold: number;
  end: string;
  initial_cash: number;
  start: string;
  symbol: string;
  take_profit_threshold: number;
}

export type DipBuyBacktestRequest = AddSizingRequest &
  DipBuyBacktestRequestBase;

export interface DipBuyBacktestMetrics {
  add_signal_count: number;
  annualized_return: number;
  average_cost: number;
  benchmark_return: number;
  /** 总收益金额除以资金周转值；实际动用资金过少、分母不足以支撑有意义比率时为 null。 */
  capital_return: null | number;
  /** 逐根 K 线持仓市值占总权益的平均比例。 */
  average_exposure: number;
  /** 空仓 K 线占全部 K 线的比例。 */
  flat_bar_ratio: number;
  /** 各批买入成交额乘持有自然日后汇总，再除以回测总自然日。 */
  capital_turnover_value: number;
  completed_cycle_count: number;
  current_net_floating_return: number;
  /** 当前收盘价相对本轮最高收盘价的回撤比例。 */
  current_price_drawdown: number;
  /** 回撤策略本轮使用的最高收盘价。 */
  drawdown_reference_price: number;
  ending_cash: number;
  ending_position: number;
  excess_return: number;
  executed_add_count: number;
  final_value: number;
  first_price: number;
  initial_cash: number;
  initial_position_count: number;
  last_price: number;
  liquidation_count: number;
  max_drawdown: number;
  max_position: number;
  position_cost: number;
  realized_pnl: number;
  skipped_add_count: number;
  take_profit_signal_count: number;
  total_fees: number;
  total_return: number;
  transaction_count: number;
  turnover: number;
  unexecuted_signal_count: number;
  unrealized_pnl: number;
}

export interface DipBuyBacktestEquityPoint {
  benchmark_value: number;
  cash: number;
  close: number;
  daily_return: number;
  /** 该时点回撤周期的最高收盘价。 */
  drawdown_peak_price: number;
  net_floating_return: number;
  net_liquidation_value: number;
  position: number;
  position_pnl_ratio: number;
  position_value: number;
  /** 该时点收盘价相对回撤高水位的比例。 */
  price_drawdown: number;
  strategy_value: number;
  time: number;
}

export interface DipBuyBacktestTrade {
  cash_after: number;
  commission: number;
  execution_price: number;
  notional: number;
  position_after: number;
  position_cost_after: number;
  quantity: number;
  realized_pnl: number;
  reason:
    | 'daily_drop_add'
    | 'drawdown_add'
    | 'initial_position'
    | 'position_loss_add'
    | 'take_profit_liquidation';
  side: 'buy' | 'sell';
  signal_rate: number;
  signal_time: number;
  stamp_duty: number;
  time: number;
  total_fee: number;
}

export interface DipBuyBacktestResult {
  add_sizing_mode: AddSizingMode;
  amount_per_add: null | number;
  bar_count: number;
  data_adjustment: string;
  /** 每个累计回撤买入档位的比例。 */
  drawdown_threshold: number;
  end: string;
  equity_curve: DipBuyBacktestEquityPoint[];
  exchange: string;
  execution_assumption: string;
  interval: '1d';
  max_bars: number;
  metrics: DipBuyBacktestMetrics;
  name: string;
  pending_signal: 'add' | 'liquidate' | null;
  position_loss_threshold: number;
  quantity_per_add: null | number;
  start: string;
  strategy_type: DipBuyStrategyType;
  symbol: string;
  trades: DipBuyBacktestTrade[];
  trades_truncated: boolean;
  trading_fees: TradingFeeValues;
  trading_fee_source: 'system' | 'user';
  warnings: string[];
}

function symbolPath(symbol: string) {
  return encodeURIComponent(symbol.trim());
}

export function getDipBuyBacktestCoverageApi(symbol: string) {
  return requestClient.get<DipBuyBacktestCoverage>(
    `/dip-buy-backtests/coverage/${symbolPath(symbol)}/`,
  );
}

export function getDipBuyBacktestMarketDataStatusApi(symbol: string) {
  return requestClient.get<MarketDataExtraction>(
    `/dip-buy-backtests/market-data/status/${symbolPath(symbol)}/`,
  );
}

export function prepareDipBuyBacktestMarketDataApi(symbol: string) {
  return requestClient.post<MarketDataExtraction>(
    '/dip-buy-backtests/market-data/prepare/',
    { symbol: symbol.trim() },
  );
}

export function runDipBuyBacktestApi(payload: DipBuyBacktestRequest) {
  return requestClient.post<DipBuyBacktestResult>('/dip-buy-backtests/run/', {
    ...payload,
    symbol: payload.symbol.trim(),
  });
}

export function createDipBuyBacktestShareApi(payload: DipBuyBacktestRequest) {
  return requestClient.post<BacktestShareCreated>(
    '/dip-buy-backtests/shares/',
    {
      ...payload,
      symbol: payload.symbol.trim(),
    },
  );
}
