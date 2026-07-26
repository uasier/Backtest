<script setup lang="ts">
import type {
  IChartApi,
  IPriceLine,
  ISeriesApi,
  ISeriesMarkersPluginApi,
  LineData,
  MouseEventParams,
  Time,
  UTCTimestamp,
} from 'lightweight-charts';

import type {
  DrawdownAnalysisBuyPoint,
  DrawdownAnalysisDailyPoint,
} from '#/api';

import { computed, onMounted, onUnmounted, ref, watch } from 'vue';

import {
  ColorType,
  createChart,
  createSeriesMarkers,
  HistogramSeries,
  LineSeries,
  LineStyle,
} from 'lightweight-charts';

import { equityTooltipLeft } from '../components/equity-tooltip';
import {
  analysisMinimumBarSpacing,
  drawdownBuyMarkers,
  targetTradingDayBars,
} from './drawdown-analysis-chart-utils';

const props = defineProps<{
  buyPoints: DrawdownAnalysisBuyPoint[];
  dailyPoints: DrawdownAnalysisDailyPoint[];
  drawdownThreshold: number;
  isDark: boolean;
  targetReturn: number;
}>();

const drawdownContainer = ref<HTMLDivElement>();
const targetDaysContainer = ref<HTMLDivElement>();
const hoveredDailyPoint = ref<DrawdownAnalysisDailyPoint | null>(null);
const hoveredBuyPoint = ref<DrawdownAnalysisBuyPoint | null>(null);
const drawdownTooltipLeft = ref(12);
const targetTooltipLeft = ref(12);

let currentDrawdownSeries: ISeriesApi<'Line'> | null = null;
let drawdownChart: IChartApi | null = null;
let drawdownMarkers: ISeriesMarkersPluginApi<Time> | null = null;
let maximumDrawdownSeries: ISeriesApi<'Line'> | null = null;
let thresholdLine: IPriceLine | null = null;
let targetDaysChart: IChartApi | null = null;
let targetDaysSeries: ISeriesApi<'Histogram'> | null = null;
let dailyPointByTime = new Map<number, DrawdownAnalysisDailyPoint>();
let buyPointByTime = new Map<number, DrawdownAnalysisBuyPoint>();

const drawdownTooltipStyle = computed(() => ({
  left: `${drawdownTooltipLeft.value}px`,
  top: '12px',
}));
const targetTooltipStyle = computed(() => ({
  left: `${targetTooltipLeft.value}px`,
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
  return formatDate(value);
}

function formatDate(timestamp: number) {
  return new Intl.DateTimeFormat('zh-CN', {
    day: '2-digit',
    month: '2-digit',
    timeZone: 'Asia/Shanghai',
    year: 'numeric',
  }).format(new Date(timestamp * 1000));
}

function formatMoney(value: number) {
  return new Intl.NumberFormat('zh-CN', {
    maximumFractionDigits: 4,
    minimumFractionDigits: 2,
  }).format(value);
}

function formatPercent(value: number) {
  return `${(value * 100).toFixed(2)}%`;
}

function createAnalysisChart(element: HTMLDivElement) {
  const colors = themeColors();
  return createChart(element, {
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
}

function applyTheme() {
  const colors = themeColors();
  for (const chart of [drawdownChart, targetDaysChart]) {
    chart?.applyOptions({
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
}

function updateDrawdownMinimumBarSpacing(width: number) {
  drawdownChart?.timeScale().applyOptions({
    minBarSpacing: analysisMinimumBarSpacing(width, props.dailyPoints.length),
  });
}

function updateTargetMinimumBarSpacing(width: number) {
  targetDaysChart?.timeScale().applyOptions({
    minBarSpacing: analysisMinimumBarSpacing(width, props.buyPoints.length),
  });
}

function updateData() {
  if (
    !drawdownChart ||
    !currentDrawdownSeries ||
    !maximumDrawdownSeries ||
    !drawdownMarkers ||
    !targetDaysChart ||
    !targetDaysSeries
  ) {
    return;
  }
  hoveredDailyPoint.value = null;
  hoveredBuyPoint.value = null;
  dailyPointByTime = new Map(
    props.dailyPoints.map((point) => [point.time, point]),
  );
  buyPointByTime = new Map(props.buyPoints.map((point) => [point.time, point]));
  const currentDrawdown: LineData<UTCTimestamp>[] = props.dailyPoints.map(
    (point) => ({
      time: point.time as UTCTimestamp,
      value: point.current_drawdown * 100,
    }),
  );
  const maximumDrawdown: LineData<UTCTimestamp>[] = props.dailyPoints.map(
    (point) => ({
      time: point.time as UTCTimestamp,
      value: point.max_drawdown_to_date * 100,
    }),
  );
  currentDrawdownSeries.setData(currentDrawdown);
  maximumDrawdownSeries.setData(maximumDrawdown);
  drawdownMarkers.setMarkers(
    drawdownBuyMarkers(props.buyPoints, new Set(dailyPointByTime.keys())),
  );
  thresholdLine?.applyOptions({
    price: props.drawdownThreshold * 100,
    title: `买点阈值 ${(props.drawdownThreshold * 100).toFixed(2)}%`,
  });
  targetDaysSeries.setData(targetTradingDayBars(props.buyPoints));

  updateDrawdownMinimumBarSpacing(drawdownChart.timeScale().width());
  updateTargetMinimumBarSpacing(targetDaysChart.timeScale().width());
  drawdownChart.timeScale().fitContent();
  targetDaysChart.timeScale().fitContent();
}

function pointWithinContainer(
  param: MouseEventParams<Time>,
  element: HTMLDivElement | undefined,
) {
  if (!param.point || !element) return false;
  return (
    param.point.x >= 0 &&
    param.point.x <= element.clientWidth &&
    param.point.y >= 0 &&
    param.point.y <= element.clientHeight
  );
}

function handleDrawdownCrosshair(param: MouseEventParams<Time>) {
  const element = drawdownContainer.value;
  if (
    !currentDrawdownSeries ||
    !pointWithinContainer(param, element) ||
    !param.point
  ) {
    hoveredDailyPoint.value = null;
    return;
  }
  const seriesPoint = param.seriesData.get(currentDrawdownSeries);
  if (!seriesPoint || typeof seriesPoint.time !== 'number') {
    hoveredDailyPoint.value = null;
    return;
  }
  const point = dailyPointByTime.get(seriesPoint.time);
  if (!point) {
    hoveredDailyPoint.value = null;
    return;
  }
  drawdownTooltipLeft.value = equityTooltipLeft(
    param.point.x,
    element?.clientWidth ?? 0,
  );
  hoveredDailyPoint.value = point;
}

function handleTargetCrosshair(param: MouseEventParams<Time>) {
  const element = targetDaysContainer.value;
  if (
    !targetDaysSeries ||
    !pointWithinContainer(param, element) ||
    !param.point
  ) {
    hoveredBuyPoint.value = null;
    return;
  }
  const seriesPoint = param.seriesData.get(targetDaysSeries);
  if (!seriesPoint || typeof seriesPoint.time !== 'number') {
    hoveredBuyPoint.value = null;
    return;
  }
  const point = buyPointByTime.get(seriesPoint.time);
  if (!point) {
    hoveredBuyPoint.value = null;
    return;
  }
  targetTooltipLeft.value = equityTooltipLeft(
    param.point.x,
    element?.clientWidth ?? 0,
  );
  hoveredBuyPoint.value = point;
}

onMounted(() => {
  if (!drawdownContainer.value || !targetDaysContainer.value) return;
  drawdownChart = createAnalysisChart(drawdownContainer.value);
  currentDrawdownSeries = drawdownChart.addSeries(LineSeries, {
    color: '#dc2626',
    lineWidth: 2,
    priceFormat: {
      formatter: (value: number) => `${value.toFixed(2)}%`,
      minMove: 0.01,
      type: 'custom',
    },
    priceLineVisible: false,
    title: '当日回撤',
  });
  maximumDrawdownSeries = drawdownChart.addSeries(LineSeries, {
    color: '#7c3aed',
    lineWidth: 2,
    priceFormat: {
      formatter: (value: number) => `${value.toFixed(2)}%`,
      minMove: 0.01,
      type: 'custom',
    },
    priceLineVisible: false,
    title: '截至当日最大回撤',
  });
  thresholdLine = currentDrawdownSeries.createPriceLine({
    axisLabelVisible: true,
    color: '#ea580c',
    lineStyle: LineStyle.Dashed,
    lineWidth: 2,
    price: props.drawdownThreshold * 100,
    title: `买点阈值 ${(props.drawdownThreshold * 100).toFixed(2)}%`,
  });
  drawdownMarkers = createSeriesMarkers(currentDrawdownSeries);
  drawdownChart.subscribeCrosshairMove(handleDrawdownCrosshair);
  drawdownChart
    .timeScale()
    .subscribeSizeChange(updateDrawdownMinimumBarSpacing);

  targetDaysChart = createAnalysisChart(targetDaysContainer.value);
  targetDaysSeries = targetDaysChart.addSeries(HistogramSeries, {
    base: 0,
    priceFormat: {
      formatter: (value: number) => `${Math.round(value)} 日`,
      minMove: 1,
      type: 'custom',
    },
    priceLineVisible: false,
    title: '目标收益交易日',
  });
  targetDaysSeries.priceScale().applyOptions({
    scaleMargins: { bottom: 0.03, top: 0.12 },
  });
  targetDaysChart.subscribeCrosshairMove(handleTargetCrosshair);
  targetDaysChart
    .timeScale()
    .subscribeSizeChange(updateTargetMinimumBarSpacing);
  updateData();
});

watch(
  [
    () => props.buyPoints,
    () => props.dailyPoints,
    () => props.drawdownThreshold,
  ],
  updateData,
);
watch(() => props.isDark, applyTheme);

onUnmounted(() => {
  drawdownChart?.unsubscribeCrosshairMove(handleDrawdownCrosshair);
  drawdownChart
    ?.timeScale()
    .unsubscribeSizeChange(updateDrawdownMinimumBarSpacing);
  targetDaysChart?.unsubscribeCrosshairMove(handleTargetCrosshair);
  targetDaysChart
    ?.timeScale()
    .unsubscribeSizeChange(updateTargetMinimumBarSpacing);
  drawdownMarkers?.detach();
  drawdownChart?.remove();
  targetDaysChart?.remove();
  currentDrawdownSeries = null;
  drawdownChart = null;
  drawdownMarkers = null;
  maximumDrawdownSeries = null;
  thresholdLine = null;
  targetDaysChart = null;
  targetDaysSeries = null;
  dailyPointByTime.clear();
  buyPointByTime.clear();
});
</script>

<template>
  <div class="space-y-6">
    <section class="chart-section">
      <div
        class="mb-3 flex flex-col gap-2 md:flex-row md:items-center md:justify-between"
      >
        <div>
          <h3 class="m-0 text-base font-semibold text-foreground">
            逐日回撤趋势与候选买点
          </h3>
          <p class="mb-0 mt-1 text-xs text-muted-foreground">
            橙色虚线是指定回撤阈值，圆点表示达到阈值的候选买点。
          </p>
        </div>
        <div class="flex flex-wrap gap-x-4 gap-y-1 text-xs">
          <span class="legend-item">
            <i class="legend-dot bg-red-600"></i>当日回撤
          </span>
          <span class="legend-item">
            <i class="legend-dot bg-violet-600"></i>截至当日最大回撤
          </span>
          <span class="legend-item">
            <i class="legend-dot bg-orange-600"></i>阈值/买点
          </span>
        </div>
      </div>
      <div class="relative h-[380px] w-full">
        <div ref="drawdownContainer" class="h-full w-full"></div>
        <div
          v-if="hoveredDailyPoint"
          class="chart-tooltip"
          :class="
            isDark
              ? 'border-slate-700 bg-slate-900/95 text-slate-200'
              : 'border-slate-200 bg-white/95 text-slate-700'
          "
          :style="drawdownTooltipStyle"
        >
          <div
            class="mb-2 border-b pb-2 font-medium"
            :class="isDark ? 'border-slate-700' : 'border-slate-200'"
          >
            {{ formatDate(hoveredDailyPoint.time) }}
          </div>
          <div class="space-y-1.5">
            <div class="tooltip-row">
              <span>收盘价</span>
              <strong>{{ formatMoney(hoveredDailyPoint.close) }}</strong>
            </div>
            <div class="tooltip-row">
              <span>当日回撤</span>
              <strong class="text-red-500">
                {{ formatPercent(hoveredDailyPoint.current_drawdown) }}
              </strong>
            </div>
            <div class="tooltip-row">
              <span>截至当日最大回撤</span>
              <strong class="text-violet-500">
                {{ formatPercent(hoveredDailyPoint.max_drawdown_to_date) }}
              </strong>
            </div>
            <div class="tooltip-row">
              <span>候选买点</span>
              <strong
                :class="
                  hoveredDailyPoint.is_buy_point
                    ? 'text-orange-500'
                    : 'text-muted-foreground'
                "
              >
                {{ hoveredDailyPoint.is_buy_point ? '已触发' : '未触发' }}
              </strong>
            </div>
          </div>
        </div>
      </div>
    </section>

    <section class="chart-section">
      <div
        class="mb-3 flex flex-col gap-2 md:flex-row md:items-center md:justify-between"
      >
        <div>
          <h3 class="m-0 text-base font-semibold text-foreground">
            目标收益达标交易日
          </h3>
          <p class="mb-0 mt-1 text-xs text-muted-foreground">
            指定收益
            {{
              formatPercent(targetReturn)
            }}；绿色为已达标所需交易日，橙色为尚未达标的已观察交易日。
          </p>
        </div>
        <div class="flex flex-wrap gap-x-4 gap-y-1 text-xs">
          <span class="legend-item">
            <i class="legend-dot bg-green-600"></i>已达标
          </span>
          <span class="legend-item">
            <i class="legend-dot bg-amber-600"></i>尚未达标
          </span>
        </div>
      </div>
      <div class="relative h-[380px] w-full">
        <div ref="targetDaysContainer" class="h-full w-full"></div>
        <div
          v-if="buyPoints.length === 0"
          class="pointer-events-none absolute inset-0 flex items-center justify-center text-sm text-muted-foreground"
        >
          当前区间没有候选买点
        </div>
        <div
          v-if="hoveredBuyPoint"
          class="chart-tooltip"
          :class="
            isDark
              ? 'border-slate-700 bg-slate-900/95 text-slate-200'
              : 'border-slate-200 bg-white/95 text-slate-700'
          "
          :style="targetTooltipStyle"
        >
          <div
            class="mb-2 border-b pb-2 font-medium"
            :class="isDark ? 'border-slate-700' : 'border-slate-200'"
          >
            候选买点 {{ formatDate(hoveredBuyPoint.time) }}
          </div>
          <div class="space-y-1.5">
            <div class="tooltip-row">
              <span>触发回撤</span>
              <strong>{{ formatPercent(hoveredBuyPoint.drawdown) }}</strong>
            </div>
            <div class="tooltip-row">
              <span>买点 / 目标价</span>
              <strong>
                {{ formatMoney(hoveredBuyPoint.buy_price) }} /
                {{ formatMoney(hoveredBuyPoint.target_price) }}
              </strong>
            </div>
            <div class="tooltip-row">
              <span>结果</span>
              <strong
                :class="
                  hoveredBuyPoint.target_reached
                    ? 'text-green-500'
                    : 'text-amber-500'
                "
              >
                {{
                  hoveredBuyPoint.target_reached
                    ? `${hoveredBuyPoint.trading_days_to_target} 个交易日`
                    : `未达标，已观察 ${hoveredBuyPoint.observed_trading_days} 日`
                }}
              </strong>
            </div>
            <div v-if="hoveredBuyPoint.target_time" class="tooltip-row">
              <span>首次达标日期</span>
              <strong>{{ formatDate(hoveredBuyPoint.target_time) }}</strong>
            </div>
          </div>
        </div>
      </div>
    </section>
  </div>
</template>

<style scoped>
.chart-section {
  padding: 1rem;
  background: hsl(var(--card));
  border: 1px solid hsl(var(--border));
  border-radius: 0.75rem;
}

.legend-item {
  display: inline-flex;
  align-items: center;
  gap: 0.375rem;
  color: hsl(var(--muted-foreground));
}

.legend-dot {
  width: 0.5rem;
  height: 0.5rem;
  border-radius: 9999px;
}

.chart-tooltip {
  position: absolute;
  z-index: 10;
  width: 280px;
  max-width: calc(100% - 24px);
  padding: 0.75rem;
  font-size: 0.75rem;
  pointer-events: none;
  border-width: 1px;
  border-radius: 0.5rem;
  box-shadow: 0 10px 24px rgb(15 23 42 / 18%);
  backdrop-filter: blur(8px);
}

.tooltip-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 0.75rem;
}

:global(.dark) .chart-tooltip {
  box-shadow: 0 12px 28px rgb(0 0 0 / 36%);
}
</style>
