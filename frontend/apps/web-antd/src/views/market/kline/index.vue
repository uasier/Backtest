<script setup lang="ts">
import type {
  KlineBar,
  KlineDatasetMetadata,
  KlineInterval,
  MarketDataExtraction,
} from '#/api';

import { computed, onUnmounted, ref } from 'vue';

import { useAccess } from '@vben/access';
import { Page } from '@vben/common-ui';
import { usePreferences } from '@vben/preferences';

import {
  Alert,
  Button,
  Card,
  Empty,
  Input,
  message,
  Progress,
  Skeleton,
  Space,
  Statistic,
  Tag,
} from 'ant-design-vue';
import dayjs from 'dayjs';

import {
  getKlineBarsApi,
  getKlineCoverageApi,
  getKlineExtractionStatusApi,
  startKlineExtractionApi,
} from '#/api';
import { getErrorMessage } from '#/utils/error';

import {
  clampDateRange,
  KLINE_INTERVAL_LABELS,
  selectKlineInterval,
  shanghaiDateFromTimestamp,
} from './interval';
import KlineChart from './kline-chart.vue';

defineOptions({ name: 'KlineMarket' });

type RangePreset = '1d' | '1m' | '1y' | '5y';

const { hasAccessByCodes } = useAccess();
const { isDark } = usePreferences();
const canExtract = computed(() => hasAccessByCodes(['market:kline:extract']));
const symbolInput = ref('');
const activeSymbol = ref('');
const bars = ref<KlineBar[]>([]);
const coverage = ref<KlineDatasetMetadata | null>(null);
const extraction = ref<MarketDataExtraction | null>(null);
const loadingChart = ref(false);
const loadingExisting = ref(false);
const startingExtraction = ref(false);
const currentInterval = ref<KlineInterval>('1d');
const currentRange = ref({ end: '', start: '' });
let pollTimer: number | undefined;
let rangeTimer: number | undefined;
let requestSequence = 0;
// 轮询链的代次；切换证券或卸载组件时自增以作废在途的旧链，避免卸载后继续轮询
// 或旧证券的迟到响应覆盖新证券的界面。
let pollSequence = 0;
const POLL_INTERVAL_MS = 1500;
const POLL_RETRY_MS = 3000;
const POLL_MAX_RETRIES = 5;

const symbolValid = computed(() => /^\d{6}$/.test(symbolInput.value.trim()));
const chartTitle = computed(() => {
  if (!coverage.value) return 'K 线图';
  return `${coverage.value.name || activeSymbol.value} · ${activeSymbol.value}.${coverage.value.exchange}`;
});
const extractionActive = computed(() =>
  ['queued', 'running'].includes(extraction.value?.status || ''),
);
const statusDisplay = computed(() => {
  if (!extraction.value) return { color: 'default', label: '尚未提取' };
  if (extraction.value.status === 'succeeded')
    return { color: 'green', label: '提取/更新完成' };
  if (extraction.value.status === 'failed')
    return { color: 'error', label: '提取失败' };
  if (extraction.value.status === 'running')
    return { color: 'processing', label: '提取中' };
  return { color: 'gold', label: '排队中' };
});
const viewStartTimestamp = computed(() =>
  currentRange.value.start
    ? Date.parse(`${currentRange.value.start}T00:00:00+08:00`) / 1000
    : undefined,
);
const viewEndTimestamp = computed(() =>
  currentRange.value.end
    ? Date.parse(`${currentRange.value.end}T23:59:59+08:00`) / 1000
    : undefined,
);

function normalizedSymbol() {
  const symbol = symbolInput.value.trim();
  if (!/^\d{6}$/.test(symbol)) {
    message.warning('请输入六位沪深证券代码，例如 600519 或 510300');
    return '';
  }
  return symbol;
}

function clearPollTimer() {
  if (pollTimer) window.clearTimeout(pollTimer);
  pollTimer = undefined;
  // 作废任何已在 await 中挂起的旧轮询链。
  pollSequence += 1;
}

async function loadBars(start: string, end: string, interval?: KlineInterval) {
  if (!activeSymbol.value || !coverage.value) return;
  const safeRange = clampDateRange(
    start,
    end,
    coverage.value.coverage.actual_start_date,
    coverage.value.coverage.actual_end_date,
  );
  const resolvedInterval =
    interval || selectKlineInterval(safeRange.start, safeRange.end);
  const sequence = ++requestSequence;
  loadingChart.value = true;
  try {
    const response = await getKlineBarsApi(activeSymbol.value, {
      ...safeRange,
      interval: resolvedInterval,
    });
    if (sequence !== requestSequence) return;
    bars.value = response.bars;
    currentInterval.value = response.interval;
    currentRange.value = safeRange;
  } catch (error) {
    if (sequence === requestSequence) {
      message.error(getErrorMessage(error, 'K 线数据加载失败'));
    }
  } finally {
    if (sequence === requestSequence) loadingChart.value = false;
  }
}

async function applyPreset(preset: RangePreset) {
  if (!coverage.value) return;
  const coverageStart = coverage.value.coverage.actual_start_date;
  const end = coverage.value.coverage.actual_end_date;
  let start = coverageStart;
  if (preset === '1d') start = end;
  if (preset === '1m')
    start = dayjs(end).subtract(1, 'month').format('YYYY-MM-DD');
  if (preset === '1y')
    start = dayjs(end).subtract(1, 'year').add(1, 'day').format('YYYY-MM-DD');
  const safeRange = clampDateRange(start, end, coverageStart, end);
  await loadBars(safeRange.start, safeRange.end);
}

async function loadCoverage() {
  coverage.value = await getKlineCoverageApi(activeSymbol.value);
  await applyPreset('5y');
}

function startPolling() {
  clearPollTimer();
  void pollExtraction(pollSequence, activeSymbol.value, 0);
}

async function pollExtraction(
  sequence: number,
  symbol: string,
  retries: number,
) {
  if (sequence !== pollSequence) return;
  try {
    const status = await getKlineExtractionStatusApi(symbol);
    // 挂起期间发生切换或卸载时丢弃迟到响应，不污染新证券的界面。
    if (sequence !== pollSequence || symbol !== activeSymbol.value) return;
    extraction.value = status;
    if (extractionActive.value) {
      pollTimer = window.setTimeout(
        () => pollExtraction(sequence, symbol, 0),
        POLL_INTERVAL_MS,
      );
      return;
    }
    if (status.status === 'succeeded') {
      message.success(status.message || '行情数据已更新');
      await loadCoverage();
      return;
    }
    if (status.available_coverage) {
      await loadCoverage();
    }
  } catch (error) {
    if (sequence !== pollSequence || symbol !== activeSymbol.value) return;
    // 瞬时网络错误时按退避继续轮询，避免进度停留在“提取中”无法恢复；
    // 连续多次失败才放弃并提示。
    if (retries < POLL_MAX_RETRIES) {
      pollTimer = window.setTimeout(
        () => pollExtraction(sequence, symbol, retries + 1),
        POLL_RETRY_MS,
      );
      return;
    }
    message.error(getErrorMessage(error, '提取状态查询失败，请稍后重试'));
  }
}

async function startExtraction() {
  const symbol = normalizedSymbol();
  if (!symbol) return;
  activeSymbol.value = symbol;
  startingExtraction.value = true;
  try {
    extraction.value = await startKlineExtractionApi(symbol);
    if (extractionActive.value) {
      message.success(extraction.value.message || '行情提取/更新任务已启动');
      startPolling();
    } else {
      message.success(extraction.value.message || '数据已是最新');
      await loadCoverage();
    }
  } catch (error) {
    message.error(getErrorMessage(error, '行情提取/更新启动失败'));
  } finally {
    startingExtraction.value = false;
  }
}

async function openExistingData() {
  const symbol = normalizedSymbol();
  if (!symbol) return;
  activeSymbol.value = symbol;
  loadingExisting.value = true;
  try {
    extraction.value = await getKlineExtractionStatusApi(symbol);
    if (extractionActive.value) {
      startPolling();
      return;
    }
    await loadCoverage();
  } catch (error) {
    message.error(
      getErrorMessage(error, '没有找到可用数据，请先提取近五年行情'),
    );
  } finally {
    loadingExisting.value = false;
  }
}

function handleVisibleRangeChange(range: { end: number; start: number }) {
  if (!coverage.value || loadingChart.value) return;
  if (rangeTimer) window.clearTimeout(rangeTimer);
  rangeTimer = window.setTimeout(() => {
    if (!coverage.value) return;
    const next = clampDateRange(
      shanghaiDateFromTimestamp(range.start),
      shanghaiDateFromTimestamp(range.end),
      coverage.value.coverage.actual_start_date,
      coverage.value.coverage.actual_end_date,
    );
    const interval = selectKlineInterval(next.start, next.end);
    if (
      next.start === currentRange.value.start &&
      next.end === currentRange.value.end &&
      interval === currentInterval.value
    ) {
      return;
    }
    void loadBars(next.start, next.end, interval);
  }, 250);
}

onUnmounted(() => {
  clearPollTimer();
  if (rangeTimer) window.clearTimeout(rangeTimer);
});
</script>

<template>
  <Page auto-content-height>
    <div class="flex flex-col gap-4 pb-4">
      <Card class="kline-panel overflow-hidden" :bordered="false">
        <div
          class="flex flex-col gap-5 lg:flex-row lg:items-center lg:justify-between"
        >
          <div>
            <div class="mb-2 flex items-center gap-2">
              <div class="kline-icon">
                <span class="text-xl">K</span>
              </div>
              <h1 class="m-0 text-2xl font-bold text-foreground">
                沪深五年 K 线
              </h1>
            </div>
          </div>
          <div class="flex w-full max-w-2xl flex-col gap-2 sm:flex-row">
            <Input
              v-model:value="symbolInput"
              :maxlength="6"
              allow-clear
              class="min-w-48 flex-1"
              placeholder="例如 600519、000001、510300"
              @keyup.enter="openExistingData"
            />
            <Space wrap>
              <Button
                :disabled="!symbolValid"
                :loading="loadingExisting"
                @click="openExistingData"
              >
                查看已有
              </Button>
              <Button
                v-if="canExtract"
                type="primary"
                :disabled="!symbolValid"
                :loading="startingExtraction"
                @click="startExtraction"
              >
                提取/增量更新
              </Button>
            </Space>
          </div>
        </div>
      </Card>

      <Card v-if="extraction" class="kline-panel" :bordered="false">
        <div
          class="flex flex-col gap-3 md:flex-row md:items-center md:justify-between"
        >
          <div class="flex flex-wrap items-center gap-3">
            <Tag :color="statusDisplay.color">{{ statusDisplay.label }}</Tag>
            <span class="font-medium text-foreground">
              {{ extraction.instrument_name || extraction.symbol }}
            </span>
            <span class="text-sm text-muted-foreground">{{
              extraction.message
            }}</span>
          </div>
          <span class="text-xs text-muted-foreground">
            {{ extraction.completed_days }}/{{
              extraction.total_days || '待识别'
            }}
            个交易日
          </span>
        </div>
        <Progress
          v-if="extractionActive"
          class="mt-3"
          :percent="extraction.progress_percent"
          status="active"
        />
        <Alert
          v-if="extraction.status === 'failed'"
          class="mt-3"
          show-icon
          type="error"
          :message="extraction.error || '提取失败，可重新发起任务'"
        />
      </Card>

      <template v-if="coverage">
        <div class="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
          <Card class="kline-panel" :bordered="false">
            <Statistic
              title="当前周期"
              :value="KLINE_INTERVAL_LABELS[currentInterval]"
            />
          </Card>
          <Card class="kline-panel" :bordered="false">
            <Statistic title="当前 K 线数" :value="bars.length" suffix="根" />
          </Card>
          <Card class="kline-panel" :bordered="false">
            <Statistic
              title="数据起点"
              :value="coverage.coverage.actual_start_date"
            />
          </Card>
          <Card class="kline-panel" :bordered="false">
            <Statistic
              title="数据终点"
              :value="coverage.coverage.actual_end_date"
            />
          </Card>
        </div>

        <Card class="kline-panel" :bordered="false">
          <div
            class="mb-4 flex flex-col gap-3 md:flex-row md:items-center md:justify-between"
          >
            <div>
              <h2 class="m-0 text-lg font-semibold text-foreground">
                {{ chartTitle }}
              </h2>
              <p class="mb-0 mt-1 text-xs text-muted-foreground">
                {{ currentRange.start }} 至 {{ currentRange.end }} ·
                {{ KLINE_INTERVAL_LABELS[currentInterval] }} ·
                {{ bars.length }} 根
              </p>
            </div>
            <Space wrap>
              <Button size="small" @click="applyPreset('1d')">一天</Button>
              <Button size="small" @click="applyPreset('1m')">一个月</Button>
              <Button size="small" @click="applyPreset('1y')">一年</Button>
              <Button
                size="small"
                type="primary"
                ghost
                @click="applyPreset('5y')"
              >
                五年
              </Button>
            </Space>
          </div>
          <Skeleton
            v-if="loadingChart && bars.length === 0"
            active
            :paragraph="{ rows: 10 }"
          />
          <KlineChart
            v-else
            :bars
            :is-dark="isDark"
            :view-end="viewEndTimestamp"
            :view-start="viewStartTimestamp"
            @visible-range-change="handleVisibleRangeChange"
          />
          <div
            class="mt-3 flex flex-wrap items-center justify-between gap-2 text-xs text-muted-foreground"
          >
            <span>
              绿涨红跌；成交量单位为股/份。时间轴不能选择数据为空的日期。
            </span>
            <span>单次接口最多返回 2000 根 K 线。</span>
            <a
              class="text-primary hover:underline"
              href="https://www.tradingview.com/"
              rel="noopener noreferrer"
              target="_blank"
            >
              图表由 TradingView Lightweight Charts™ 提供
            </a>
          </div>
        </Card>

        <Alert
          show-icon
          type="warning"
          message="分钟 OHLC 数据口径"
          :description="coverage.ohlc.description"
        />
      </template>

      <Card v-else-if="!extraction" class="kline-panel" :bordered="false">
        <Empty description="输入证券代码，查看已有数据或提取最近五年行情" />
      </Card>
    </div>
  </Page>
</template>

<style scoped>
.kline-panel {
  color: hsl(var(--foreground));
  background: hsl(var(--card));
  border: 1px solid hsl(var(--border));
  box-shadow: 0 8px 30px hsl(var(--foreground) / 4%);
}

.kline-icon {
  display: flex;
  align-items: center;
  justify-content: center;
  width: 42px;
  height: 42px;
  color: #fff;
  background: linear-gradient(145deg, #16a34a, #2563eb);
  border-radius: 12px;
  box-shadow: 0 8px 22px rgb(37 99 235 / 22%);
}

:global(.dark) .kline-panel {
  box-shadow: 0 12px 36px rgb(0 0 0 / 24%);
}
</style>
