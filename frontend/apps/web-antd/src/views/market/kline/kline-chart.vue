<script setup lang="ts">
import type {
  CandlestickData,
  HistogramData,
  IChartApi,
  ISeriesApi,
  LogicalRange,
  Time,
  UTCTimestamp,
} from 'lightweight-charts';

import type { KlineBar } from '#/api';

import { onMounted, onUnmounted, ref, watch } from 'vue';

import {
  CandlestickSeries,
  ColorType,
  createChart,
  HistogramSeries,
} from 'lightweight-charts';

import {
  clampTimestampRangeToData,
  klineMinimumBarSpacing,
  logicalRangeToTimestampRange,
} from './interval';

const props = withDefaults(
  defineProps<{
    bars: KlineBar[];
    isDark: boolean;
    viewEnd?: number;
    viewStart?: number;
  }>(),
  {
    viewEnd: undefined,
    viewStart: undefined,
  },
);

const emit = defineEmits<{
  visibleRangeChange: [range: { end: number; start: number }];
}>();

const container = ref<HTMLDivElement>();
let candleSeries: ISeriesApi<'Candlestick'> | null = null;
let chart: IChartApi | null = null;
let rangeTimer: number | undefined;
let suppressRangeEventsUntil = 0;
let volumeSeries: ISeriesApi<'Histogram'> | null = null;

function themeColors() {
  return props.isDark
    ? {
        background: '#111827',
        grid: 'rgba(148, 163, 184, 0.10)',
        text: '#cbd5e1',
      }
    : {
        background: '#ffffff',
        grid: 'rgba(100, 116, 139, 0.12)',
        text: '#475569',
      };
}

function formatShanghaiTime(value: Time) {
  if (typeof value !== 'number') return String(value);
  return new Intl.DateTimeFormat('zh-CN', {
    day: '2-digit',
    hour: '2-digit',
    hour12: false,
    minute: '2-digit',
    month: '2-digit',
    timeZone: 'Asia/Shanghai',
    year: 'numeric',
  }).format(new Date(value * 1000));
}

function applyTheme() {
  if (!chart) return;
  const colors = themeColors();
  chart.applyOptions({
    grid: {
      horzLines: { color: colors.grid },
      vertLines: { color: colors.grid },
    },
    layout: {
      background: { color: colors.background, type: ColorType.Solid },
      textColor: colors.text,
    },
  });
}

function logicalRangeToTimestamps(range: LogicalRange) {
  return logicalRangeToTimestampRange(
    props.bars.map((bar) => bar.time),
    Number(range.from),
    Number(range.to),
  );
}

function handleLogicalRange(range: LogicalRange | null) {
  if (!range || Date.now() < suppressRangeEventsUntil) return;
  if (rangeTimer) window.clearTimeout(rangeTimer);
  rangeTimer = window.setTimeout(() => {
    const timestamps = logicalRangeToTimestamps(range);
    if (timestamps && timestamps.end > timestamps.start) {
      emit('visibleRangeChange', timestamps);
    }
  }, 350);
}

function updateMinimumBarSpacing(width: number) {
  chart?.timeScale().applyOptions({
    minBarSpacing: klineMinimumBarSpacing(width, props.bars.length),
  });
}

function updateData() {
  if (!chart || !candleSeries || !volumeSeries) return;
  suppressRangeEventsUntil = Date.now() + 650;
  const candles: CandlestickData<UTCTimestamp>[] = props.bars.map((bar) => ({
    close: bar.close,
    high: bar.high,
    low: bar.low,
    open: bar.open,
    time: bar.time as UTCTimestamp,
  }));
  const volumes: HistogramData<UTCTimestamp>[] = props.bars.map((bar) => ({
    color:
      bar.close >= bar.open
        ? 'rgba(22, 163, 74, 0.42)'
        : 'rgba(220, 38, 38, 0.42)',
    time: bar.time as UTCTimestamp,
    value: bar.volume,
  }));
  candleSeries.setData(candles);
  volumeSeries.setData(volumes);
  if (props.bars.length === 0) return;
  updateMinimumBarSpacing(chart.timeScale().width());
  const visibleRange = clampTimestampRangeToData(
    props.bars.map((bar) => bar.time),
    props.viewStart,
    props.viewEnd,
  );
  if (visibleRange) {
    chart.timeScale().setVisibleRange({
      from: visibleRange.start as UTCTimestamp,
      to: visibleRange.end as UTCTimestamp,
    });
  } else {
    chart.timeScale().fitContent();
  }
}

onMounted(() => {
  if (!container.value) return;
  const colors = themeColors();
  chart = createChart(container.value, {
    autoSize: true,
    crosshair: { mode: 0 },
    grid: {
      horzLines: { color: colors.grid },
      vertLines: { color: colors.grid },
    },
    layout: {
      background: { color: colors.background, type: ColorType.Solid },
      textColor: colors.text,
    },
    localization: { timeFormatter: formatShanghaiTime },
    rightPriceScale: { borderVisible: false },
    timeScale: {
      borderVisible: false,
      fixLeftEdge: true,
      fixRightEdge: true,
      rightOffset: 0,
      timeVisible: true,
    },
  });
  candleSeries = chart.addSeries(CandlestickSeries, {
    borderVisible: false,
    downColor: '#ef4444',
    priceLineVisible: true,
    upColor: '#10b981',
    wickDownColor: '#ef4444',
    wickUpColor: '#10b981',
  });
  volumeSeries = chart.addSeries(HistogramSeries, {
    lastValueVisible: false,
    priceFormat: { type: 'volume' },
    priceLineVisible: false,
    priceScaleId: '',
  });
  volumeSeries.priceScale().applyOptions({
    scaleMargins: { bottom: 0, top: 0.82 },
  });
  chart.timeScale().subscribeVisibleLogicalRangeChange(handleLogicalRange);
  chart.timeScale().subscribeSizeChange(updateMinimumBarSpacing);
  updateData();
});

watch(() => props.bars, updateData);
watch(() => [props.viewStart, props.viewEnd], updateData);
watch(() => props.isDark, applyTheme);

onUnmounted(() => {
  if (rangeTimer) window.clearTimeout(rangeTimer);
  chart?.timeScale().unsubscribeVisibleLogicalRangeChange(handleLogicalRange);
  chart?.timeScale().unsubscribeSizeChange(updateMinimumBarSpacing);
  chart?.remove();
  chart = null;
  candleSeries = null;
  volumeSeries = null;
});
</script>

<template>
  <div ref="container" class="h-[560px] w-full"></div>
</template>
