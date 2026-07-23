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

export interface DrawdownBuyBacktestDefaults
  extends DownAddSizingDefaults, TradingFeeValues {
  /** 默认的累计回撤买入档位比例。 */
  drawdown_threshold: number;
  /** 默认回测初始现金。 */
  initial_cash: number;
  /** 回撤档位买入策略的固定标识。 */
  strategy_type: 'drawdown';
  /** 默认的整体持仓净收益清仓比例。 */
  take_profit_threshold: number;
}

export interface DrawdownBuyBacktestCoverage {
  /** 已有行情数据的真实日期覆盖范围。 */
  coverage: KlineCoverage;
  /** 回撤策略参数和当前账号交易费用默认值。 */
  defaults: DrawdownBuyBacktestDefaults;
  /** 证券所属交易所。 */
  exchange: string;
  /** 页面直接展示的最近五年日线快照。 */
  kline: BacktestKlineSnapshot;
  /** 已有行情的最近收盘价。 */
  latest_close: number;
  /** 证券中文名称。 */
  name: string;
  /** 建议回测结束日期。 */
  suggested_end: string;
  /** 建议回测开始日期。 */
  suggested_start: string;
  /** 归一化后的六位证券代码。 */
  symbol: string;
  /** 本次默认费用来自当前用户还是系统。 */
  trading_fee_source: 'system' | 'user';
}

export interface DrawdownBuyBacktestRequestBase {
  /** 每次累计回撤买入档位，例如 0.02 表示 2%。 */
  drawdown_threshold: number;
  /** 回测结束日期，格式 YYYY-MM-DD。 */
  end: string;
  /** 回测初始现金。 */
  initial_cash: number;
  /** 回测开始日期，格式 YYYY-MM-DD。 */
  start: string;
  /** 六位沪深证券代码。 */
  symbol: string;
  /** 整体持仓预计净收益清仓比例。 */
  take_profit_threshold: number;
}

export type DrawdownBuyBacktestRequest = AddSizingRequest &
  DrawdownBuyBacktestRequestBase;

/** 回撤策略复用下跌档位引擎的完整结果结构。 */
export type DrawdownBuyBacktestResult = DipBuyBacktestResult;

function symbolPath(symbol: string) {
  return encodeURIComponent(symbol.trim());
}

export function getDrawdownBuyBacktestCoverageApi(symbol: string) {
  return requestClient.get<DrawdownBuyBacktestCoverage>(
    `/drawdown-buy-backtests/coverage/${symbolPath(symbol)}/`,
  );
}

export function getDrawdownBuyBacktestMarketDataStatusApi(symbol: string) {
  return requestClient.get<MarketDataExtraction>(
    `/drawdown-buy-backtests/market-data/status/${symbolPath(symbol)}/`,
  );
}

export function prepareDrawdownBuyBacktestMarketDataApi(symbol: string) {
  return requestClient.post<MarketDataExtraction>(
    '/drawdown-buy-backtests/market-data/prepare/',
    { symbol: symbol.trim() },
  );
}

export function runDrawdownBuyBacktestApi(payload: DrawdownBuyBacktestRequest) {
  return requestClient.post<DrawdownBuyBacktestResult>(
    '/drawdown-buy-backtests/run/',
    {
      ...payload,
      symbol: payload.symbol.trim(),
    },
  );
}

export function createDrawdownBuyBacktestShareApi(
  payload: DrawdownBuyBacktestRequest,
) {
  return requestClient.post<BacktestShareCreated>(
    '/drawdown-buy-backtests/shares/',
    {
      ...payload,
      symbol: payload.symbol.trim(),
    },
  );
}
