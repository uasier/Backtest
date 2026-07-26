import type { BacktestShareCreated } from './backtest-share';
import type {
  AddSizingRequest,
  DipBuyBacktestResult,
  DownAddSizingDefaults,
} from './dip-buy-backtest';
import type {
  BacktestKlineSnapshot,
  KlineCoverage,
  MarketDataExtraction,
} from './kline';
import type { TradingFeeValues } from './trading-fees';

import { requestClient } from '#/api/request';

export interface PositionLossBacktestDefaults
  extends DownAddSizingDefaults, TradingFeeValues {
  initial_cash: number;
  position_loss_threshold: number;
  strategy_type: 'position_loss';
  take_profit_threshold: number;
}

export interface PositionLossBacktestCoverage {
  coverage: KlineCoverage;
  defaults: PositionLossBacktestDefaults;
  exchange: string;
  kline: BacktestKlineSnapshot;
  latest_close: number;
  name: string;
  suggested_end: string;
  suggested_start: string;
  symbol: string;
  trading_fee_source: 'system' | 'user';
}

export interface PositionLossBacktestRequestBase {
  end: string;
  initial_cash: number;
  position_loss_threshold: number;
  start: string;
  symbol: string;
  take_profit_threshold: number;
}

export type PositionLossBacktestRequest = AddSizingRequest &
  PositionLossBacktestRequestBase;

export type PositionLossBacktestResult = DipBuyBacktestResult;

function symbolPath(symbol: string) {
  return encodeURIComponent(symbol.trim());
}

export function getPositionLossBacktestCoverageApi(symbol: string) {
  return requestClient.get<PositionLossBacktestCoverage>(
    `/position-loss-backtests/coverage/${symbolPath(symbol)}/`,
  );
}

export function getPositionLossBacktestMarketDataStatusApi(symbol: string) {
  return requestClient.get<MarketDataExtraction>(
    `/position-loss-backtests/market-data/status/${symbolPath(symbol)}/`,
  );
}

export function preparePositionLossBacktestMarketDataApi(symbol: string) {
  return requestClient.post<MarketDataExtraction>(
    '/position-loss-backtests/market-data/prepare/',
    { symbol: symbol.trim() },
  );
}

export function runPositionLossBacktestApi(
  payload: PositionLossBacktestRequest,
) {
  return requestClient.post<PositionLossBacktestResult>(
    '/position-loss-backtests/run/',
    {
      ...payload,
      symbol: payload.symbol.trim(),
    },
  );
}

export function createPositionLossBacktestShareApi(
  payload: PositionLossBacktestRequest,
) {
  return requestClient.post<BacktestShareCreated>(
    '/position-loss-backtests/shares/',
    {
      ...payload,
      symbol: payload.symbol.trim(),
    },
  );
}
