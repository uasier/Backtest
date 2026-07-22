import type { SeriesMarker, UTCTimestamp } from 'lightweight-charts';

export interface EquityTradeMarkerInput {
  side: 'buy' | 'sell';
  time: number;
}

export function equityMinimumBarSpacing(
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

export function equityTradeMarkers(
  trades: EquityTradeMarkerInput[],
  availableTimes: ReadonlySet<number>,
): SeriesMarker<UTCTimestamp>[] {
  return trades
    .map((trade, index) => ({ index, trade }))
    .filter(({ trade }) => availableTimes.has(trade.time))
    .toSorted((left, right) =>
      left.trade.time === right.trade.time
        ? left.index - right.index
        : left.trade.time - right.trade.time,
    )
    .map(({ index, trade }) => {
      const buy = trade.side === 'buy';
      return {
        color: buy ? '#16a34a' : '#dc2626',
        id: `trade-${trade.time}-${index}`,
        position: buy ? 'belowBar' : 'aboveBar',
        shape: buy ? 'arrowUp' : 'arrowDown',
        size: 1.2,
        text: buy ? 'B' : 'S',
        time: trade.time as UTCTimestamp,
      };
    });
}
