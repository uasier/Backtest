import type { MarketDataExtraction } from '#/api';

export interface BacktestMarketDataApi {
  prepare: (symbol: string) => Promise<MarketDataExtraction>;
  status: (symbol: string) => Promise<MarketDataExtraction>;
}

export interface BacktestMarketDataPreparationOptions {
  cancelled?: () => boolean;
  onStatus?: (extraction: MarketDataExtraction) => void;
  pause?: () => Promise<void>;
}

export interface BacktestMarketDataPreparationResult {
  degraded: boolean;
  extraction: MarketDataExtraction;
}

export class MarketDataPreparationCancelledError extends Error {
  constructor() {
    super('行情准备流程已取消');
    this.name = 'MarketDataPreparationCancelledError';
  }
}

function defaultPause() {
  return new Promise<void>((resolve) => globalThis.setTimeout(resolve, 1500));
}

function ensureActive(cancelled?: () => boolean) {
  if (cancelled?.()) throw new MarketDataPreparationCancelledError();
}

function extractionActive(extraction: MarketDataExtraction) {
  return extraction.status === 'queued' || extraction.status === 'running';
}

export async function prepareBacktestMarketData(
  api: BacktestMarketDataApi,
  symbol: string,
  options: BacktestMarketDataPreparationOptions = {},
): Promise<BacktestMarketDataPreparationResult> {
  const pause = options.pause || defaultPause;
  ensureActive(options.cancelled);
  let extraction = await api.prepare(symbol);
  ensureActive(options.cancelled);
  options.onStatus?.(extraction);

  while (extractionActive(extraction)) {
    await pause();
    ensureActive(options.cancelled);
    extraction = await api.status(symbol);
    ensureActive(options.cancelled);
    options.onStatus?.(extraction);
  }

  if (extraction.status === 'succeeded') {
    return { degraded: false, extraction };
  }
  if (extraction.available_coverage) {
    return { degraded: true, extraction };
  }
  throw new Error(extraction.error || extraction.message || '行情提取失败');
}
