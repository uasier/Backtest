<script setup lang="ts">
import type { TableColumnsType } from 'ant-design-vue';

import type {
  DrawdownAnalysisBuyPoint,
  DrawdownAnalysisCoverage,
  DrawdownAnalysisRequest,
  DrawdownAnalysisResult,
  MarketDataExtraction,
} from '#/api';

import { computed, onUnmounted, reactive, ref } from 'vue';

import { useAccess } from '@vben/access';
import { Page } from '@vben/common-ui';
import { usePreferences } from '@vben/preferences';

import {
  Alert,
  Button,
  Card,
  Col,
  Empty,
  Form,
  FormItem,
  Input,
  InputNumber,
  message,
  Row,
  Statistic,
  Steps,
  Table,
  Tag,
  Tooltip,
} from 'ant-design-vue';

import {
  getDrawdownAnalysisCoverageApi,
  getDrawdownAnalysisMarketDataStatusApi,
  prepareDrawdownAnalysisMarketDataApi,
  runDrawdownAnalysisApi,
} from '#/api';
import { getErrorMessage } from '#/utils/error';

import BacktestKlineCard from '../components/backtest-kline-card.vue';
import {
  MarketDataPreparationCancelledError,
  prepareBacktestMarketData,
} from '../components/market-data-preparation';
import MarketDataStatus from '../components/market-data-status.vue';
import DrawdownAnalysisCharts from './drawdown-analysis-charts.vue';
import {
  compareBoolean,
  compareNullableNumber,
  compareNumber,
} from './drawdown-analysis-table-sorters';

defineOptions({ name: 'DrawdownAnalysis' });

interface AnalysisForm {
  drawdownPercent: number;
  end: string;
  start: string;
  symbol: string;
  targetReturnPercent: number;
}

const { hasAccessByCodes } = useAccess();
const { isDark } = usePreferences();
const canRun = computed(() =>
  hasAccessByCodes(['backtest:drawdown-analysis:run']),
);
const coverage = ref<DrawdownAnalysisCoverage | null>(null);
const extraction = ref<MarketDataExtraction | null>(null);
const result = ref<DrawdownAnalysisResult | null>(null);
const loadingCoverage = ref(false);
const running = ref(false);
const form = reactive<AnalysisForm>({
  drawdownPercent: 10,
  end: '',
  start: '',
  symbol: '',
  targetReturnPercent: 10,
});
let preparationSequence = 0;

const dailyColumns = [
  { key: 'time', title: '交易日期', width: 130 },
  { key: 'close', title: '收盘价', width: 110 },
  { key: 'peak_close', title: '历史最高收盘', width: 130 },
  { key: 'current_drawdown', title: '当日回撤', width: 110 },
  { key: 'max_drawdown_to_date', title: '截至当日最大回撤', width: 150 },
  { key: 'is_buy_point', title: '候选买点', width: 110 },
];
const buyPointColumns: TableColumnsType<DrawdownAnalysisBuyPoint> = [
  {
    key: 'time',
    sorter: (left, right) => compareNumber(left.time, right.time),
    title: '候选日期',
    width: 130,
  },
  {
    key: 'buy_price',
    sorter: (left, right) => compareNumber(left.buy_price, right.buy_price),
    title: '买点收盘价',
    width: 120,
  },
  {
    key: 'peak_close',
    sorter: (left, right) => compareNumber(left.peak_close, right.peak_close),
    title: '历史最高收盘',
    width: 130,
  },
  {
    key: 'drawdown',
    sorter: (left, right) => compareNumber(left.drawdown, right.drawdown),
    title: '触发回撤',
    width: 110,
  },
  {
    key: 'target_price',
    sorter: (left, right) =>
      compareNumber(left.target_price, right.target_price),
    title: '目标价格',
    width: 110,
  },
  {
    key: 'target_time',
    sorter: (left, right, order) =>
      compareNullableNumber(left.target_time, right.target_time, order),
    title: '首次达标日期',
    width: 140,
  },
  {
    key: 'target_close',
    sorter: (left, right, order) =>
      compareNullableNumber(left.target_close, right.target_close, order),
    title: '达标收盘价',
    width: 120,
  },
  {
    key: 'trading_days_to_target',
    sorter: (left, right, order) =>
      compareNullableNumber(
        left.trading_days_to_target,
        right.trading_days_to_target,
        order,
      ),
    title: '所需交易日',
    width: 120,
  },
  {
    key: 'target_reached',
    sorter: (left, right) =>
      compareBoolean(left.target_reached, right.target_reached),
    title: '结果',
    width: 100,
  },
];

// 页面按"导入行情 → 设置参数 → 运行分析 → 查看结果"四步推进，指示条与状态联动。
const stepItems = [
  { description: '输入代码并导入或更新行情', title: '导入行情' },
  { description: '设置回撤阈值与目标收益', title: '设置参数' },
  { description: '校验参数并执行分析', title: '运行分析' },
  { description: '查看图表与买点明细', title: '查看结果' },
];

const symbolValid = computed(() => /^\d{6}$/.test(form.symbol.trim()));
const coverageMatches = computed(
  () => coverage.value?.symbol === form.symbol.trim(),
);
const extractionMatches = computed(
  () => extraction.value?.symbol === form.symbol.trim(),
);

const currentStep = computed(() => {
  if (result.value) return 3;
  if (running.value) return 2;
  if (coverageMatches.value) return 1;
  return 0;
});
const runDisabledReason = computed(() => {
  if (!coverageMatches.value) return '请先完成第 1 步：导入并加载行情';
  if (running.value) return '分析执行中，请稍候';
  return '';
});

function applyCoverage(data: DrawdownAnalysisCoverage) {
  form.symbol = data.symbol;
  form.start = data.suggested_start;
  form.end = data.suggested_end;
  form.drawdownPercent = data.defaults.drawdown_threshold * 100;
  form.targetReturnPercent = data.defaults.target_return * 100;
}

async function loadCoverage() {
  if (!symbolValid.value) {
    message.warning('请输入六位沪深证券代码，例如 510300 或 600519');
    return;
  }
  const symbol = form.symbol.trim();
  const sequence = ++preparationSequence;
  loadingCoverage.value = true;
  coverage.value = null;
  extraction.value = null;
  result.value = null;
  try {
    const prepared = await prepareBacktestMarketData(
      {
        prepare: prepareDrawdownAnalysisMarketDataApi,
        status: getDrawdownAnalysisMarketDataStatusApi,
      },
      symbol,
      {
        cancelled: () => sequence !== preparationSequence,
        onStatus: (current) => {
          if (sequence === preparationSequence) extraction.value = current;
        },
      },
    );
    if (sequence !== preparationSequence) return;
    const data = await getDrawdownAnalysisCoverageApi(symbol);
    if (sequence !== preparationSequence) return;
    coverage.value = data;
    applyCoverage(data);
    message.success(
      prepared.degraded
        ? '增量更新失败，已加载最近一次成功日线'
        : '行情已更新，逐日回撤分析范围已加载',
    );
  } catch (error) {
    if (error instanceof MarketDataPreparationCancelledError) return;
    message.error(getErrorMessage(error, '行情提取或加载失败'));
  } finally {
    if (sequence === preparationSequence) loadingCoverage.value = false;
  }
}

function validateForm() {
  if (!coverageMatches.value) return '请先加载当前证券的行情';
  if (!form.start || !form.end || form.start > form.end)
    return '请选择有效的分析日期范围';
  if (!(form.drawdownPercent > 0 && form.drawdownPercent < 100))
    return '回撤阈值必须大于 0% 且小于 100%';
  if (!(form.targetReturnPercent > 0 && form.targetReturnPercent <= 200))
    return '目标收益率必须大于 0% 且不超过 200%';
  return '';
}

async function runAnalysis() {
  const validationError = validateForm();
  if (validationError) {
    message.warning(validationError);
    return;
  }
  const payload: DrawdownAnalysisRequest = {
    drawdown_threshold: form.drawdownPercent / 100,
    end: form.end,
    start: form.start,
    symbol: form.symbol,
    target_return: form.targetReturnPercent / 100,
  };
  running.value = true;
  try {
    result.value = await runDrawdownAnalysisApi(payload);
    message.success('逐日回撤与目标收益交易日分析完成');
  } catch (error) {
    message.error(getErrorMessage(error, '回撤收益分析失败'));
  } finally {
    running.value = false;
  }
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

function formatDayMetric(value: null | number) {
  return value === null ? '—' : value.toFixed(1);
}

onUnmounted(() => {
  preparationSequence += 1;
});
</script>

<template>
  <Page auto-content-height>
    <div class="flex flex-col gap-4 pb-4">
      <Card class="analysis-panel overflow-hidden" :bordered="false">
        <div
          class="flex flex-col gap-5 lg:flex-row lg:items-center lg:justify-between"
        >
          <div>
            <div class="mb-2 flex items-center gap-3">
              <div class="fintech-header-icon">析</div>
              <h1 class="m-0 text-2xl font-bold text-foreground">
                回撤收益交易日分析
              </h1>
            </div>
            <p class="m-0 text-sm text-muted-foreground">
              找出每个回撤买点，并计算收盘价达到指定收益所需的交易日。
            </p>
          </div>
          <div class="w-full max-w-xl">
            <div class="mb-1 text-xs text-muted-foreground">
              第 1 步 · 输入 6 位证券代码，导入或更新行情后自动带入建议参数
            </div>
            <div class="flex gap-2">
              <Input
                v-model:value="form.symbol"
                :maxlength="6"
                allow-clear
                placeholder="例如 510300、600519"
                @keyup.enter="loadCoverage"
              />
              <Button
                :disabled="!symbolValid"
                :loading="loadingCoverage"
                type="primary"
                @click="loadCoverage"
              >
                导入/更新并加载
              </Button>
            </div>
          </div>
        </div>
        <Steps
          class="mt-5"
          :current="currentStep"
          :items="stepItems"
          size="small"
        />
      </Card>

      <MarketDataStatus v-if="extractionMatches && extraction" :extraction />

      <Alert
        v-if="coverageMatches && coverage"
        show-icon
        type="info"
        :message="`${coverage.name || coverage.symbol} · ${coverage.symbol}.${coverage.exchange} · 最近收盘 ${coverage.latest_close}`"
        :description="`可用范围 ${coverage.coverage.actual_start_date} 至 ${coverage.coverage.actual_end_date}；固定使用日线，默认分析最近五年。`"
      />

      <BacktestKlineCard
        v-if="coverageMatches && coverage"
        :coverage="coverage.coverage"
        :exchange="coverage.exchange"
        :is-dark="isDark"
        :name="coverage.name"
        :snapshot="coverage.kline"
        :symbol="coverage.symbol"
      />

      <Alert
        show-icon
        type="warning"
        message="分析口径"
        description="逐日回撤以分析起始日至当日的最高收盘价为基准；每个达到阈值的日期独立作为候选买点，从下一交易日起寻找首次收盘达到目标收益的日期。"
      />

      <Card class="analysis-panel" :bordered="false" title="第 2 步 · 分析参数设置">
        <Form layout="vertical">
          <Row :gutter="16">
            <Col :xs="24" :md="12" :xl="6">
              <FormItem label="开始日期">
                <Input v-model:value="form.start" type="date" />
              </FormItem>
            </Col>
            <Col :xs="24" :md="12" :xl="6">
              <FormItem label="结束日期">
                <Input v-model:value="form.end" type="date" />
              </FormItem>
            </Col>
            <Col :xs="24" :md="12" :xl="6">
              <FormItem
                label="回撤买点阈值（%）"
                extra="当日回撤达到或超过该值时列为候选买点"
              >
                <InputNumber
                  v-model:value="form.drawdownPercent"
                  class="w-full"
                  :max="99.9999"
                  :min="0.0001"
                  :precision="4"
                  :step="1"
                />
              </FormItem>
            </Col>
            <Col :xs="24" :md="12" :xl="6">
              <FormItem
                label="目标收益率（%）"
                extra="按候选日收盘价计算，观察后续交易日收盘"
              >
                <InputNumber
                  v-model:value="form.targetReturnPercent"
                  class="w-full"
                  :max="200"
                  :min="0.0001"
                  :precision="4"
                  :step="1"
                />
              </FormItem>
            </Col>
          </Row>
          <div class="flex justify-end">
            <Tooltip :title="runDisabledReason || undefined">
              <Button
                v-if="canRun"
                type="primary"
                :disabled="!coverageMatches"
                :loading="running"
                @click="runAnalysis"
              >
                第 3 步 · 开始分析
              </Button>
            </Tooltip>
          </div>
        </Form>
      </Card>

      <template v-if="result">
        <div class="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
          <div class="stat-card-wrapper loss">
            <Statistic
              title="区间最大回撤"
              :precision="2"
              suffix="%"
              :value="result.metrics.max_drawdown * 100"
              :value-style="{ color: '#ef4444' }"
            />
          </div>
          <div class="stat-card-wrapper neutral">
            <Statistic
              title="候选买点"
              suffix="个"
              :value="result.metrics.buy_point_count"
            />
          </div>
          <div class="stat-card-wrapper gain">
            <Statistic
              title="达到目标收益"
              suffix="个"
              :value="result.metrics.target_reached_count"
              :value-style="{ color: '#10b981' }"
            />
            <div class="mt-1 text-xs text-muted-foreground">
              达标率
              {{ formatPercent(result.metrics.target_reached_rate) }}
            </div>
          </div>
          <div class="stat-card-wrapper loss">
            <Statistic
              title="尚未达标"
              suffix="个"
              :value="result.metrics.target_unreached_count"
              :value-style="{ color: '#f59e0b' }"
            />
          </div>
          <div class="stat-card-wrapper neutral">
            <Statistic
              title="平均达标时间"
              suffix="个交易日"
              :value="formatDayMetric(result.metrics.average_trading_days)"
            />
          </div>
          <div class="stat-card-wrapper neutral">
            <Statistic
              title="中位达标时间"
              suffix="个交易日"
              :value="formatDayMetric(result.metrics.median_trading_days)"
            />
          </div>
          <div class="stat-card-wrapper gain">
            <Statistic
              title="最短达标时间"
              suffix="个交易日"
              :value="formatDayMetric(result.metrics.min_trading_days)"
            />
          </div>
          <div class="stat-card-wrapper loss">
            <Statistic
              title="最长达标时间"
              suffix="个交易日"
              :value="formatDayMetric(result.metrics.max_trading_days)"
            />
          </div>
        </div>

        <Alert
          v-for="warning in result.warnings"
          :key="warning"
          show-icon
          type="warning"
          :message="warning"
        />

        <Card class="analysis-panel" :bordered="false">
          <div class="mb-4">
            <h2 class="m-0 text-lg font-semibold text-foreground">
              回撤与目标收益图表
            </h2>
            <p class="mb-0 mt-1 text-xs text-muted-foreground">
              拖动或缩放时间轴查看密集区间，悬浮任意日期可核对回撤和目标收益交易日。
            </p>
          </div>
          <DrawdownAnalysisCharts
            :buy-points="result.buy_points"
            :daily-points="result.daily_points"
            :drawdown-threshold="result.drawdown_threshold"
            :is-dark="isDark"
            :target-return="result.target_return"
          />
          <div class="mt-3 text-xs text-muted-foreground">
            Canvas 图表由 TradingView Lightweight Charts™ 提供。
          </div>
        </Card>

        <Card class="analysis-panel" :bordered="false">
          <div class="mb-4">
            <h2 class="m-0 text-lg font-semibold text-foreground">
              回撤买点与目标收益周期
            </h2>
            <p class="mb-0 mt-1 text-xs text-muted-foreground">
              {{ result.start }} 至 {{ result.end }} · 回撤阈值
              {{ formatPercent(result.drawdown_threshold) }} · 目标收益
              {{ formatPercent(result.target_return) }}
            </p>
          </div>
          <Table
            v-if="result.buy_points.length > 0"
            :columns="buyPointColumns"
            :data-source="result.buy_points"
            :pagination="{ pageSize: 20, showSizeChanger: true }"
            row-key="time"
            :scroll="{ x: 1100 }"
            size="small"
          >
            <template #bodyCell="{ column, record }">
              <template v-if="column.key === 'time'">
                {{ formatDate(record.time) }}
              </template>
              <template v-else-if="column.key === 'target_time'">
                {{ record.target_time ? formatDate(record.target_time) : '—' }}
              </template>
              <template
                v-else-if="
                  ['buy_price', 'peak_close', 'target_price'].includes(
                    String(column.key),
                  )
                "
              >
                {{ formatMoney(record[String(column.key)]) }}
              </template>
              <template v-else-if="column.key === 'target_close'">
                {{
                  record.target_close === null
                    ? '—'
                    : formatMoney(record.target_close)
                }}
              </template>
              <template v-else-if="column.key === 'drawdown'">
                {{ formatPercent(record.drawdown) }}
              </template>
              <template v-else-if="column.key === 'trading_days_to_target'">
                {{
                  record.trading_days_to_target === null
                    ? `已观察 ${record.observed_trading_days} 日`
                    : `${record.trading_days_to_target} 日`
                }}
              </template>
              <template v-else-if="column.key === 'target_reached'">
                <Tag :color="record.target_reached ? 'green' : 'gold'">
                  {{ record.target_reached ? '已达标' : '观察中' }}
                </Tag>
              </template>
            </template>
          </Table>
          <Empty v-else description="当前区间没有达到指定回撤阈值的候选买点" />
        </Card>

        <Card class="analysis-panel" :bordered="false">
          <div class="mb-4">
            <h2 class="m-0 text-lg font-semibold text-foreground">
              每日回撤数据
            </h2>
            <p class="mb-0 mt-1 text-xs text-muted-foreground">
              “当日回撤”会在新高时归零；“截至当日最大回撤”保留区间内已出现的最大值。
            </p>
          </div>
          <Table
            :columns="dailyColumns"
            :data-source="result.daily_points"
            :pagination="{ pageSize: 20, showSizeChanger: true }"
            row-key="time"
            :scroll="{ x: 760 }"
            size="small"
          >
            <template #bodyCell="{ column, record }">
              <template v-if="column.key === 'time'">
                {{ formatDate(record.time) }}
              </template>
              <template
                v-else-if="['close', 'peak_close'].includes(String(column.key))"
              >
                {{ formatMoney(record[String(column.key)]) }}
              </template>
              <template
                v-else-if="
                  ['current_drawdown', 'max_drawdown_to_date'].includes(
                    String(column.key),
                  )
                "
              >
                {{ formatPercent(record[String(column.key)]) }}
              </template>
              <template v-else-if="column.key === 'is_buy_point'">
                <Tag :color="record.is_buy_point ? 'red' : 'default'">
                  {{ record.is_buy_point ? '回撤买点' : '未触发' }}
                </Tag>
              </template>
            </template>
          </Table>
        </Card>
      </template>

      <Card v-else class="analysis-panel" :bordered="false">
        <Empty
          description="按顶部步骤操作：第 1 步导入行情（默认加载近五年日线）→ 第 2 步设置参数 → 第 3 步开始分析，结果将展示在此处"
        />
      </Card>
    </div>
  </Page>
</template>

<style scoped>
.analysis-panel {
  color: hsl(var(--foreground));
  background: hsl(var(--card));
  border: 1px solid hsl(var(--border));
  box-shadow: 0 8px 30px hsl(var(--foreground) / 4%);
}

:global(.dark) .analysis-panel {
  box-shadow: 0 12px 36px rgb(0 0 0 / 24%);
}
</style>
