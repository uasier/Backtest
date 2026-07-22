<script setup lang="ts">
import type {
  IChartApi,
  ISeriesApi,
  ISeriesMarkersPluginApi,
  LineData,
  MouseEventParams,
  Time,
  UTCTimestamp,
} from 'lightweight-charts';

import { computed, onMounted, onUnmounted, ref, watch } from 'vue';

import type { EquityTradeMarkerInput } from './equity-chart-utils';

import {
  ColorType,
  createChart,
  createSeriesMarkers,
  LineSeries,
} from 'lightweight-charts';

import {
  equityMinimumBarSpacing,
  equityTradeMarkers,
} from './equity-chart-utils';
import { equityTooltipLeft } from './equity-tooltip';

interface EquityPoint {
  benchmark_value: number;
  cash: number;
  position: number;
  position_pnl_ratio: number;
  position_value: number;
  strategy_value: number;
  time: number;
}

const props = withDefaults(
  defineProps<{
    isDark: boolean;
    points: EquityPoint[];
    strategyTitle?: string;
    trades?: EquityTradeMarkerInput[];
  }>(),
  { strategyTitle: '回测策略', trades: () => [] },
);

const container = ref<HTMLDivElement>();
const hoveredPoint = ref<EquityPoint | null>(null);
const tooltipLeft = ref(12);
let benchmarkSeries: ISeriesApi<'Line'> | null = null;
let chart: IChartApi | null = null;
let pointByTime = new Map<number, EquityPoint>();
let seriesMarkers: ISeriesMarkersPluginApi<Time> | null = null;
let strategySeries: ISeriesApi<'Line'> | null = null;

const tooltipStyle = computed(() => ({
  left: `${tooltipLeft.value}px`,
  top: '12px',
}));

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
    month: '2-digit',
    timeZone: 'Asia/Shanghai',
    year: 'numeric',
  }).format(new Date(value * 1000));
}

function formatTooltipTime(value: number) {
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

function formatMoney(value: number) {
  return new Intl.NumberFormat('zh-CN', {
    currency: 'CNY',
    maximumFractionDigits: 2,
    minimumFractionDigits: 2,
    style: 'currency',
  }).format(value);
}

function formatPosition(value: number) {
  return new Intl.NumberFormat('zh-CN', {
    maximumFractionDigits: 0,
  }).format(value);
}

function formatPercent(value: number) {
  const sign = value > 0 ? '+' : '';
  return `${sign}${(value * 100).toFixed(2)}%`;
}

function positionPnlClass(value: number) {
  if (value > 0) return props.isDark ? 'text-emerald-400' : 'text-emerald-600';
  if (value < 0) return props.isDark ? 'text-rose-400' : 'text-rose-600';
  return props.isDark ? 'text-slate-300' : 'text-slate-600';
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

function updateData() {
  if (!chart || !strategySeries || !benchmarkSeries || !seriesMarkers) return;
  hoveredPoint.value = null;
  pointByTime = new Map(props.points.map((point) => [point.time, point]));
  const strategy: LineData<UTCTimestamp>[] = props.points.map((point) => ({
    time: point.time as UTCTimestamp,
    value: point.strategy_value,
  }));
  const benchmark: LineData<UTCTimestamp>[] = props.points.map((point) => ({
    time: point.time as UTCTimestamp,
    value: point.benchmark_value,
  }));
  strategySeries.setData(strategy);
  benchmarkSeries.setData(benchmark);
  seriesMarkers.setMarkers(
    equityTradeMarkers(props.trades, new Set(pointByTime.keys())),
  );
  updateMinimumBarSpacing(chart.timeScale().width());
  chart.timeScale().fitContent();
}

function updateMinimumBarSpacing(width: number) {
  chart?.timeScale().applyOptions({
    minBarSpacing: equityMinimumBarSpacing(width, props.points.length),
  });
}

function handleCrosshairMove(param: MouseEventParams<Time>) {
  const chartContainer = container.value;
  if (!chartContainer || !strategySeries || !param.point) {
    hoveredPoint.value = null;
    return;
  }
  const { x, y } = param.point;
  if (
    x < 0 ||
    x > chartContainer.clientWidth ||
    y < 0 ||
    y > chartContainer.clientHeight
  ) {
    hoveredPoint.value = null;
    return;
  }
  const seriesPoint = param.seriesData.get(strategySeries);
  if (!seriesPoint || typeof seriesPoint.time !== 'number') {
    hoveredPoint.value = null;
    return;
  }
  const point = pointByTime.get(seriesPoint.time);
  if (!point) {
    hoveredPoint.value = null;
    return;
  }
  tooltipLeft.value = equityTooltipLeft(x, chartContainer.clientWidth);
  hoveredPoint.value = point;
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
  strategySeries = chart.addSeries(LineSeries, {
    color: '#2563eb',
    lineWidth: 2,
    priceLineVisible: false,
    title: props.strategyTitle,
  });
  benchmarkSeries = chart.addSeries(LineSeries, {
    color: '#94a3b8',
    lineWidth: 2,
    priceLineVisible: false,
    title: '买入持有',
  });
  seriesMarkers = createSeriesMarkers(strategySeries);
  chart.subscribeCrosshairMove(handleCrosshairMove);
  chart.timeScale().subscribeSizeChange(updateMinimumBarSpacing);
  updateData();
});

watch([() => props.points, () => props.trades], updateData);
watch(() => props.isDark, applyTheme);

onUnmounted(() => {
  chart?.unsubscribeCrosshairMove(handleCrosshairMove);
  chart?.timeScale().unsubscribeSizeChange(updateMinimumBarSpacing);
  seriesMarkers?.detach();
  chart?.remove();
  chart = null;
  strategySeries = null;
  benchmarkSeries = null;
  seriesMarkers = null;
  pointByTime.clear();
});
</script>

<template>
  <div class="relative h-[420px] w-full">
    <div ref="container" class="h-full w-full"></div>
    <div
      v-if="hoveredPoint"
      class="pointer-events-none absolute z-10 w-[260px] max-w-[calc(100%-24px)] rounded-lg border p-3 text-xs shadow-lg backdrop-blur"
      :class="
        isDark
          ? 'border-slate-700 bg-slate-900/95 text-slate-200'
          : 'border-slate-200 bg-white/95 text-slate-700'
      "
      :style="tooltipStyle"
    >
      <div
        class="mb-2 border-b pb-2 font-medium"
        :class="isDark ? 'border-slate-700' : 'border-slate-200'"
      >
        {{ formatTooltipTime(hoveredPoint.time) }}
      </div>
      <div class="space-y-1.5">
        <div class="flex items-center justify-between gap-3">
          <span class="flex items-center gap-1.5">
            <span class="h-2 w-2 rounded-full bg-blue-600"></span>
            {{ strategyTitle }}权益
          </span>
          <span class="font-semibold tabular-nums">
            {{ formatMoney(hoveredPoint.strategy_value) }}
          </span>
        </div>
        <div class="flex items-center justify-between gap-3">
          <span>持仓数量</span>
          <span class="tabular-nums">
            {{ formatPosition(hoveredPoint.position) }} 股/份
          </span>
        </div>
        <div class="flex items-center justify-between gap-3">
          <span>持仓市值</span>
          <span class="tabular-nums">
            {{ formatMoney(hoveredPoint.position_value) }}
          </span>
        </div>
        <div class="flex items-center justify-between gap-3">
          <span>当前持仓盈亏比例</span>
          <span
            class="font-semibold tabular-nums"
            :class="positionPnlClass(hoveredPoint.position_pnl_ratio)"
          >
            {{ formatPercent(hoveredPoint.position_pnl_ratio) }}
          </span>
        </div>
        <div class="flex items-center justify-between gap-3">
          <span>现金</span>
          <span class="tabular-nums">
            {{ formatMoney(hoveredPoint.cash) }}
          </span>
        </div>
        <div class="flex items-center justify-between gap-3">
          <span class="flex items-center gap-1.5">
            <span class="h-2 w-2 rounded-full bg-slate-400"></span>
            买入持有市值
          </span>
          <span class="font-semibold tabular-nums">
            {{ formatMoney(hoveredPoint.benchmark_value) }}
          </span>
        </div>
      </div>
    </div>
  </div>
</template>
