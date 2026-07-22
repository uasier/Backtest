import { requestClient } from '#/api/request';

export type KlineInterval = '1d' | '1m' | '5m' | '15m' | '30m' | '60m';

export interface KlineBar {
  close: number;
  high: number;
  low: number;
  open: number;
  time: number;
  volume: number;
}

export interface KlineRangeResult {
  bars: KlineBar[];
  count: number;
  end: string;
  exchange: string;
  interval: KlineInterval;
  max_bars: number;
  name: string;
  ohlc_method: string;
  start: string;
  symbol: string;
}

export interface BacktestKlineSnapshot {
  bars: KlineBar[];
  interval: '1d';
}

export interface KlineCoverage {
  actual_end_date: string;
  actual_start_date: string;
  adjustment: string;
  requested_end_date: string;
  requested_start_date: string;
  timezone: string;
}

export interface KlineUpdateMetadata {
  base_actual_end_date?: string;
  base_snapshot?: string;
  checked_through_date?: string;
  downloaded_end_date?: string;
  downloaded_row_count: number;
  downloaded_start_date?: string;
  mode: 'full' | 'incremental' | 'no_change';
  removed_row_count: number;
  reused_row_count: number;
}

export interface KlineDatasetMetadata {
  bar_counts: Record<KlineInterval, number>;
  coverage: KlineCoverage;
  exchange: string;
  generated_at: string;
  instrument: {
    code: string;
    decimal_point: number;
    exchange: string;
    name: string;
    qualified_symbol: string;
  };
  name: string;
  ohlc: {
    aggregation: string;
    description: string;
    method: string;
  };
  symbol: string;
  update?: KlineUpdateMetadata;
}

export interface MarketDataExtraction {
  actual_end?: null | string;
  actual_start?: null | string;
  available_coverage?: KlineCoverage | null;
  completed_days: number;
  created_at: string;
  error: string;
  exchange: string;
  finished_at?: null | string;
  id: number;
  instrument_name: string;
  message: string;
  progress_percent: number;
  requested_end: string;
  requested_start: string;
  started_at?: null | string;
  status: 'failed' | 'queued' | 'running' | 'succeeded';
  symbol: string;
  total_days: number;
  updated_at: string;
}

export interface KlineQuery {
  end: string;
  interval: 'auto' | KlineInterval;
  start: string;
}

function symbolPath(symbol: string) {
  return encodeURIComponent(symbol.trim());
}

export function startKlineExtractionApi(symbol: string) {
  return requestClient.post<MarketDataExtraction>('/kline/extractions/', {
    symbol: symbol.trim(),
  });
}

export function getKlineExtractionStatusApi(symbol: string) {
  return requestClient.get<MarketDataExtraction>(
    `/kline/extractions/${symbolPath(symbol)}/`,
  );
}

export function getKlineCoverageApi(symbol: string) {
  return requestClient.get<KlineDatasetMetadata>(
    `/kline/${symbolPath(symbol)}/coverage/`,
  );
}

export function getKlineBarsApi(symbol: string, query: KlineQuery) {
  return requestClient.get<KlineRangeResult>(`/kline/${symbolPath(symbol)}/`, {
    params: query,
  });
}
