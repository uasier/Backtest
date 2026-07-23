import type {
  HistogramData,
  SeriesMarker,
  UTCTimestamp,
} from 'lightweight-charts';

import type { DrawdownAnalysisBuyPoint } from '#/api';

export const TARGET_REACHED_COLOR = '#16a34a';
export const TARGET_UNREACHED_COLOR = '#d97706';

export function analysisMinimumBarSpacing(
  timeScaleWidth: number,
  pointCount: number,
  absoluteMinimum = 0.5,
) {
  if (
    !Number.isFinite(timeScaleWidth) ||
    timeScaleWidth <= 0 ||
    !Number.isInteger(pointCount) ||
    pointCount <= 0
  ) {
    return absoluteMinimum;
  }
  return Math.max(absoluteMinimum, timeScaleWidth / pointCount);
}

export function drawdownBuyMarkers(
  points: DrawdownAnalysisBuyPoint[],
  availableTimes: ReadonlySet<number>,
): SeriesMarker<UTCTimestamp>[] {
  return points
    .filter((point) => availableTimes.has(point.time))
    .toSorted((left, right) => left.time - right.time)
    .map((point, index) => ({
      color: '#ea580c',
      id: `drawdown-buy-${point.time}-${index}`,
      position: 'atPriceMiddle',
      price: point.drawdown * 100,
      shape: 'circle',
      size: 0.8,
      time: point.time as UTCTimestamp,
    }));
}

export function targetTradingDayBars(
  points: DrawdownAnalysisBuyPoint[],
): HistogramData<UTCTimestamp>[] {
  return points
    .toSorted((left, right) => left.time - right.time)
    .map((point) => ({
      color: point.target_reached
        ? TARGET_REACHED_COLOR
        : TARGET_UNREACHED_COLOR,
      time: point.time as UTCTimestamp,
      value: point.target_reached
        ? (point.trading_days_to_target ?? 0)
        : point.observed_trading_days,
    }));
}
