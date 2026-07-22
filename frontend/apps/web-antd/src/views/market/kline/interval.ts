import type { KlineInterval } from '#/api';

const DAY_MILLISECONDS = 24 * 60 * 60 * 1000;

export const KLINE_INTERVAL_LABELS: Record<KlineInterval, string> = {
  '1d': '日线',
  '1m': '1 分钟',
  '5m': '5 分钟',
  '15m': '15 分钟',
  '30m': '30 分钟',
  '60m': '60 分钟',
};

function dateUtcValue(value: string) {
  const [year, month, day] = value.split('-').map(Number);
  return Date.UTC(year || 0, (month || 1) - 1, day || 1);
}

export function selectKlineInterval(start: string, end: string): KlineInterval {
  const spanDays =
    Math.floor((dateUtcValue(end) - dateUtcValue(start)) / DAY_MILLISECONDS) +
    1;
  if (spanDays <= 2) return '1m';
  if (spanDays <= 14) return '5m';
  if (spanDays <= 62) return '15m';
  if (spanDays <= 186) return '30m';
  if (spanDays <= 300) return '60m';
  return '1d';
}

export function shanghaiDateFromTimestamp(timestamp: number) {
  const parts = new Intl.DateTimeFormat('zh-CN', {
    day: '2-digit',
    month: '2-digit',
    timeZone: 'Asia/Shanghai',
    year: 'numeric',
  }).formatToParts(new Date(timestamp * 1000));
  const values = Object.fromEntries(
    parts.map((part) => [part.type, part.value]),
  );
  return `${values.year}-${values.month}-${values.day}`;
}

export function clampDateRange(
  start: string,
  end: string,
  coverageStart: string,
  coverageEnd: string,
) {
  const nextStart = start < coverageStart ? coverageStart : start;
  const nextEnd = end > coverageEnd ? coverageEnd : end;
  return nextStart <= nextEnd
    ? { end: nextEnd, start: nextStart }
    : { end: coverageEnd, start: coverageStart };
}

export function clampTimestampRangeToData(
  timestamps: number[],
  requestedStart?: number,
  requestedEnd?: number,
) {
  const first = timestamps[0];
  const last = timestamps.at(-1);
  if (first === undefined || last === undefined || last <= first) return null;

  const startTarget = Number.isFinite(requestedStart)
    ? Math.max(first, requestedStart as number)
    : first;
  const endTarget = Number.isFinite(requestedEnd)
    ? Math.min(last, requestedEnd as number)
    : last;
  // 起点向后、终点向前吸附到真实 K 线，避免周末或盘前盘后成为可见边界。
  const start = timestamps.find((timestamp) => timestamp >= startTarget);
  const end = timestamps.findLast((timestamp) => timestamp <= endTarget);
  if (start === undefined || end === undefined) return null;
  return start < end ? { end, start } : null;
}

export function klineMinimumBarSpacing(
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

export function logicalRangeToTimestampRange(
  timestamps: number[],
  from: number,
  to: number,
) {
  if (timestamps.length === 0 || to <= from) return null;
  const lastIndex = timestamps.length - 1;
  const clampedFrom = Math.max(0, Math.min(lastIndex, from));
  const clampedTo = Math.max(0, Math.min(lastIndex, to));
  if (clampedTo <= clampedFrom) return null;
  const first = timestamps[0] ?? 0;

  const timestampAt = (position: number) => {
    if (position <= 0) return first;
    if (position >= lastIndex) return timestamps[lastIndex] ?? first;
    const lowerIndex = Math.floor(position);
    const upperIndex = Math.ceil(position);
    const lower = timestamps[lowerIndex] ?? first;
    const upper = timestamps[upperIndex] ?? lower;
    return lower + (upper - lower) * (position - lowerIndex);
  };

  return {
    end: Math.round(timestampAt(clampedTo)),
    start: Math.round(timestampAt(clampedFrom)),
  };
}
