import type { BacktestShareCreated } from './backtest-share';
import type {
  BacktestKlineSnapshot,
  KlineCoverage,
  KlineInterval,
  MarketDataExtraction,
} from './kline';
import type { TradingFeeValues } from './trading-fees';

import { requestClient } from '#/api/request';

export interface GridBacktestDefaults extends TradingFeeValues {
  amount_per_trade: number;
  grid_mode: 'percent' | 'price';
  initial_cash: number;
  initial_position: number;
  lower_price: number;
  percent_step: number;
  price_step: number;
  quantity_per_trade: number;
  trade_mode: 'amount' | 'quantity';
  upper_price: number;
}

export interface GridBacktestCoverage {
  coverage: KlineCoverage;
  defaults: GridBacktestDefaults;
  /** 建议参数的口径说明，含前瞻信息提示。 */
  defaults_note: string;
  exchange: string;
  kline: BacktestKlineSnapshot;
  latest_close: number;
  name: string;
  ohlc: {
    description?: string;
    method?: string;
  };
  suggested_end: string;
  suggested_start: string;
  symbol: string;
  trading_fee_source: 'system' | 'user';
}

export interface GridBacktestRequest {
  amount_per_trade?: number;
  end: string;
  grid_mode: 'percent' | 'price';
  initial_cash: number;
  initial_position: number;
  interval?: 'auto' | KlineInterval;
  lower_price: number;
  percent_step?: number;
  price_step?: number;
  quantity_per_trade?: number;
  start: string;
  symbol: string;
  trade_mode: 'amount' | 'quantity';
  upper_price: number;
}

export interface GridBacktestMetrics {
  annualized_return: number;
  benchmark_return: number;
  /** 总收益金额除以资金周转值；实际动用资金过少、分母不足以支撑有意义比率时为 null。 */
  capital_return: null | number;
  /** 逐根 K 线持仓市值占总权益的平均比例。 */
  average_exposure: number;
  /** 空仓 K 线占全部 K 线的比例。 */
  flat_bar_ratio: number;
  /** 各批买入成交额乘持有自然日后汇总，再除以回测总自然日。 */
  capital_turnover_value: number;
  buy_count: number;
  ending_cash: number;
  ending_position: number;
  excess_return: number;
  final_value: number;
  first_price: number;
  grid_trade_count: number;
  initial_cash: number;
  initial_position: number;
  last_price: number;
  max_drawdown: number;
  realized_pnl: number;
  sell_count: number;
  skipped_order_count: number;
  total_fees: number;
  total_return: number;
  transaction_count: number;
  turnover: number;
  unrealized_pnl: number;
}

export interface GridBacktestEquityPoint {
  benchmark_value: number;
  cash: number;
  close: number;
  position: number;
  position_pnl_ratio: number;
  position_value: number;
  strategy_value: number;
  time: number;
}

export interface GridBacktestTrade {
  cash_after: number;
  commission: number;
  execution_price: number;
  grid_level: number;
  notional: number;
  position_after: number;
  quantity: number;
  realized_pnl: number;
  reason: 'grid_buy' | 'grid_sell';
  side: 'buy' | 'sell';
  stamp_duty: number;
  time: number;
  total_fee: number;
}

/** 回测结束时仍在挂着的双向委托价；越出网格边界的方向为 null。 */
export interface GridBacktestOpenOrders {
  buy: null | number;
  sell: null | number;
}

export interface GridBacktestResult {
  bar_count: number;
  data_adjustment: string;
  end: string;
  equity_curve: GridBacktestEquityPoint[];
  exchange: string;
  execution_assumption: string;
  interval: KlineInterval;
  max_bars: number;
  metrics: GridBacktestMetrics;
  name: string;
  open_orders: GridBacktestOpenOrders;
  start: string;
  symbol: string;
  trades: GridBacktestTrade[];
  trades_truncated: boolean;
  trading_fees: TradingFeeValues;
  trading_fee_source: 'system' | 'user';
  warnings: string[];
}

function symbolPath(symbol: string) {
  return encodeURIComponent(symbol.trim());
}

export function getGridBacktestCoverageApi(symbol: string) {
  return requestClient.get<GridBacktestCoverage>(
    `/grid-backtests/coverage/${symbolPath(symbol)}/`,
  );
}

export function getGridBacktestMarketDataStatusApi(symbol: string) {
  return requestClient.get<MarketDataExtraction>(
    `/grid-backtests/market-data/status/${symbolPath(symbol)}/`,
  );
}

export function prepareGridBacktestMarketDataApi(symbol: string) {
  return requestClient.post<MarketDataExtraction>(
    '/grid-backtests/market-data/prepare/',
    { symbol: symbol.trim() },
  );
}

export function runGridBacktestApi(payload: GridBacktestRequest) {
  return requestClient.post<GridBacktestResult>('/grid-backtests/run/', {
    ...payload,
    symbol: payload.symbol.trim(),
  });
}

export function createGridBacktestShareApi(payload: GridBacktestRequest) {
  return requestClient.post<BacktestShareCreated>('/grid-backtests/shares/', {
    ...payload,
    symbol: payload.symbol.trim(),
  });
}
