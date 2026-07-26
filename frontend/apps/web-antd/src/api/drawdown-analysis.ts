import type {
  BacktestKlineSnapshot,
  KlineCoverage,
  MarketDataExtraction,
} from './kline';

import { requestClient } from '#/api/request';

export interface DrawdownAnalysisDefaults {
  /** 默认候选买点回撤阈值。 */
  drawdown_threshold: number;
  /** 默认目标收益率。 */
  target_return: number;
}

export interface DrawdownAnalysisCoverage {
  coverage: KlineCoverage;
  defaults: DrawdownAnalysisDefaults;
  exchange: string;
  kline: BacktestKlineSnapshot;
  latest_close: number;
  name: string;
  suggested_end: string;
  suggested_start: string;
  symbol: string;
}

export interface DrawdownAnalysisRequest {
  /** 候选买点的当前回撤阈值。 */
  drawdown_threshold: number;
  /** 分析结束日期，格式 YYYY-MM-DD。 */
  end: string;
  /** 分析开始日期，格式 YYYY-MM-DD。 */
  start: string;
  /** 六位沪深证券代码。 */
  symbol: string;
  /** 从候选买点收盘价计算的目标收益率。 */
  target_return: number;
}

export interface DrawdownAnalysisDailyPoint {
  close: number;
  current_drawdown: number;
  is_buy_point: boolean;
  max_drawdown_to_date: number;
  peak_close: number;
  peak_time: number;
  time: number;
}

export interface DrawdownAnalysisBuyPoint {
  buy_price: number;
  drawdown: number;
  observed_trading_days: number;
  peak_close: number;
  peak_time: number;
  target_close: null | number;
  target_price: number;
  target_reached: boolean;
  target_time: null | number;
  time: number;
  trading_days_to_target: null | number;
}

export interface DrawdownAnalysisMetrics {
  average_trading_days: null | number;
  buy_point_count: number;
  max_drawdown: number;
  max_drawdown_time: number;
  max_trading_days: null | number;
  median_trading_days: null | number;
  min_trading_days: null | number;
  target_reached_count: number;
  target_reached_rate: number;
  target_unreached_count: number;
}

export interface DrawdownAnalysisResult {
  analysis_assumption: string;
  bar_count: number;
  buy_points: DrawdownAnalysisBuyPoint[];
  daily_points: DrawdownAnalysisDailyPoint[];
  data_adjustment: string;
  drawdown_threshold: number;
  end: string;
  exchange: string;
  interval: '1d';
  max_bars: number;
  metrics: DrawdownAnalysisMetrics;
  name: string;
  start: string;
  symbol: string;
  target_return: number;
  warnings: string[];
}

function symbolPath(symbol: string) {
  return encodeURIComponent(symbol.trim());
}

export function getDrawdownAnalysisCoverageApi(symbol: string) {
  return requestClient.get<DrawdownAnalysisCoverage>(
    `/drawdown-analyses/coverage/${symbolPath(symbol)}/`,
  );
}

export function getDrawdownAnalysisMarketDataStatusApi(symbol: string) {
  return requestClient.get<MarketDataExtraction>(
    `/drawdown-analyses/market-data/status/${symbolPath(symbol)}/`,
  );
}

export function prepareDrawdownAnalysisMarketDataApi(symbol: string) {
  return requestClient.post<MarketDataExtraction>(
    '/drawdown-analyses/market-data/prepare/',
    { symbol: symbol.trim() },
  );
}

export function runDrawdownAnalysisApi(payload: DrawdownAnalysisRequest) {
  return requestClient.post<DrawdownAnalysisResult>('/drawdown-analyses/run/', {
    ...payload,
    symbol: payload.symbol.trim(),
  });
}
