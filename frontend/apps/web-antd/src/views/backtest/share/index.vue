<script setup lang="ts">
import type { PublicBacktestShare, TradingFeeValues } from '#/api';

import { computed, ref, watch } from 'vue';
import { useRoute } from 'vue-router';

import { ExternalLink, Github } from '@vben/icons';
import { usePreferences } from '@vben/preferences';

import { Alert, Card, Empty, Spin, Table, Tag } from 'ant-design-vue';

import { getPublicBacktestShareApi } from '#/api';
import { getErrorMessage } from '#/utils/error';

import { KLINE_INTERVAL_LABELS } from '../../market/kline/interval';
import EquityChart from '../components/equity-chart.vue';
import {
  formatMoney,
  formatPercent,
  STRATEGY_TITLES,
  strategyExecutionFields,
  strategyParameterFields,
} from './backtest-share';

defineOptions({ name: 'PublicBacktestShare' });

const PROJECT_REPOSITORY_URL = 'https://github.com/uasier/Backtest';

const route = useRoute();
const { isDark } = usePreferences();
const loading = ref(false);
const loadError = ref('');
const share = ref<null | PublicBacktestShare>(null);
// 在多个分享链接间快速切换时，作废慢返的旧请求，防止其覆盖新 token 的结果。
let loadSequence = 0;

const token = computed(() => String(route.params.token ?? '').trim());
const strategyTitle = computed(() =>
  share.value ? STRATEGY_TITLES[share.value.strategy] : '公开回测快照',
);
const parameterFields = computed(() =>
  share.value ? strategyParameterFields(share.value) : [],
);
const executionFields = computed(() =>
  share.value ? strategyExecutionFields(share.value) : [],
);

const performanceFields = computed(() => {
  const metrics = share.value?.result.metrics;
  if (!metrics) return [];
  return [
    {
      label: '总收益率',
      tone: returnTone(metrics.total_return),
      value: formatSignedPercent(metrics.total_return),
    },
    {
      label: '年化收益率',
      tone: returnTone(metrics.annualized_return),
      value: formatSignedPercent(metrics.annualized_return),
    },
    {
      label: '买入持有收益率',
      tone: returnTone(metrics.benchmark_return),
      value: formatSignedPercent(metrics.benchmark_return),
    },
    {
      label: '超额收益率',
      tone: returnTone(metrics.excess_return),
      value: formatSignedPercent(metrics.excess_return),
    },
    {
      label: '最大回撤',
      tone: 'negative',
      value: formatPercent(metrics.max_drawdown),
    },
    {
      label: '资金周转值',
      tone: 'neutral',
      value: `¥${formatMoney(metrics.capital_turnover_value)}`,
    },
    {
      label: '资金收益率',
      tone: metrics.capital_return === null ? 'neutral' : returnTone(metrics.capital_return),
      value:
        metrics.capital_return === null
          ? '—（动用资金过少，不可解释）'
          : formatSignedPercent(metrics.capital_return),
    },
    {
      label: '平均持仓敞口',
      tone: 'neutral',
      value:
        metrics.average_exposure === undefined
          ? '—'
          : formatPercent(metrics.average_exposure, 1),
    },
    {
      label: '期末资产',
      tone: 'neutral',
      value: `¥${formatMoney(metrics.final_value)}`,
    },
    {
      label: '总交易费用',
      tone: 'neutral',
      value: `¥${formatMoney(metrics.total_fees)}`,
    },
  ];
});

const feeFields = computed(() => {
  const fees = share.value?.result.trading_fees;
  if (!fees) return [];
  return tradingFeeFields(fees);
});

const tradeColumns = computed(() => {
  const columns = [
    { key: 'time', title: '成交时间', width: 170 },
    { key: 'side', title: '方向', width: 80 },
    { key: 'reason', title: '原因', width: 130 },
  ];
  if (share.value?.strategy === 'grid') {
    columns.push({ key: 'grid_level', title: '委托触发价', width: 110 });
  } else {
    columns.unshift({ key: 'signal_time', title: '信号时间', width: 170 });
    columns.push({ key: 'signal_rate', title: '触发比例', width: 110 });
  }
  return [
    ...columns,
    { key: 'execution_price', title: '成交价', width: 110 },
    { key: 'quantity', title: '数量', width: 100 },
    { key: 'notional', title: '成交额', width: 130 },
    { key: 'total_fee', title: '费用', width: 100 },
    { key: 'realized_pnl', title: '已实现盈亏', width: 140 },
    { key: 'position_after', title: '成交后持仓', width: 120 },
    { key: 'cash_after', title: '成交后现金', width: 140 },
  ];
});

function formatSignedPercent(value: number) {
  return `${value > 0 ? '+' : ''}${formatPercent(value)}`;
}

function returnTone(value: number) {
  if (value > 0) return 'positive';
  if (value < 0) return 'negative';
  return 'neutral';
}

function toneClass(tone: string) {
  if (tone === 'positive') return 'text-emerald-600 dark:text-emerald-400';
  if (tone === 'negative') return 'text-rose-600 dark:text-rose-400';
  return 'text-foreground';
}

function tradingFeeFields(fees: TradingFeeValues) {
  return [
    { label: '佣金率', value: formatPercent(fees.commission_rate, 4) },
    { label: '最低佣金', value: `¥${formatMoney(fees.min_commission)}` },
    {
      label: '卖出印花税率',
      value: formatPercent(fees.stamp_duty_rate, 4),
    },
    { label: '单边滑点', value: formatPercent(fees.slippage_rate, 4) },
  ];
}

function formatTime(timestamp: number) {
  return new Intl.DateTimeFormat('zh-CN', {
    day: '2-digit',
    hour: '2-digit',
    hour12: false,
    minute: '2-digit',
    month: '2-digit',
    timeZone: 'Asia/Shanghai',
    year: 'numeric',
  }).format(new Date(timestamp * 1000));
}

function formatCreatedAt(value: string) {
  return new Intl.DateTimeFormat('zh-CN', {
    dateStyle: 'medium',
    timeStyle: 'short',
    timeZone: 'Asia/Shanghai',
  }).format(new Date(value));
}

function tradeReason(reason: string) {
  const labels: Record<string, string> = {
    daily_drop_add: '跌幅加仓',
    drawdown_add: '回撤档位买入',
    grid_buy: '触发买入委托',
    grid_sell: '触发卖出委托',
    initial_position: '初始建仓',
    position_loss_add: '持仓亏损加仓',
    take_profit_liquidation: '浮盈清仓',
  };
  return labels[reason] ?? reason;
}

function tradeNumber(record: Record<string, unknown>, key: unknown) {
  return formatMoney(Number(record[String(key)] ?? 0));
}

function tradeRowKey(record: Record<string, unknown>, index?: number) {
  return `${record.time}-${record.side}-${index ?? 0}`;
}

async function loadShare(currentToken: string) {
  const sequence = ++loadSequence;
  share.value = null;
  loadError.value = '';
  if (
    !/^[0-9a-f]{8}-[0-9a-f]{4}-[1-5][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/i.test(
      currentToken,
    )
  ) {
    loadError.value = '分享链接不完整或格式不正确，请联系分享者重新生成。';
    return;
  }
  loading.value = true;
  try {
    const loadedShare = await getPublicBacktestShareApi(currentToken);
    if (sequence !== loadSequence) return;
    if (loadedShare.schema_version !== 2) {
      loadError.value = '该分享使用旧版资金指标，请联系分享者重新生成。';
      return;
    }
    share.value = loadedShare;
  } catch (error) {
    if (sequence !== loadSequence) return;
    const fallback = '无法读取该回测快照，链接可能不存在。';
    const extracted = getErrorMessage(error, fallback);
    loadError.value =
      /Network Error|Request failed with status code|timeout/i.test(extracted)
        ? fallback
        : extracted;
  } finally {
    if (sequence === loadSequence) loading.value = false;
  }
}

watch(token, loadShare, { immediate: true });
</script>

<template>
  <div class="min-h-screen bg-background px-4 py-8 text-foreground sm:px-6">
    <main class="mx-auto flex w-full max-w-7xl flex-col gap-5">
      <header class="flex flex-wrap items-center justify-between gap-3">
        <div>
          <div class="mb-2 flex items-center gap-2">
            <Tag color="blue">公开回测快照</Tag>
            <Tag color="green">无需登录</Tag>
          </div>
          <h1 class="m-0 text-2xl font-bold">{{ strategyTitle }}</h1>
          <p v-if="share" class="mb-0 mt-2 text-sm text-muted-foreground">
            {{ share.result.name || share.result.symbol }} ·
            {{ share.result.start }} 至 {{ share.result.end }} · 生成于
            {{ formatCreatedAt(share.created_at) }}
          </p>
        </div>
        <a
          :href="PROJECT_REPOSITORY_URL"
          aria-label="在 GitHub 查看 Backtest 项目（在新窗口打开）"
          class="group flex w-full items-center gap-3 rounded-xl border border-border bg-card px-4 py-3 text-foreground shadow-sm transition-colors hover:border-primary/50 hover:bg-muted/50 focus-visible:outline-hidden focus-visible:ring-2 focus-visible:ring-ring sm:w-auto"
          rel="noopener noreferrer"
          target="_blank"
        >
          <span
            class="flex size-9 shrink-0 items-center justify-center rounded-lg bg-foreground text-background"
          >
            <Github aria-hidden="true" class="size-5" />
          </span>
          <span class="min-w-0">
            <span class="block text-xs text-muted-foreground">项目地址</span>
            <span class="block truncate text-sm font-medium">
              github.com/uasier/Backtest
            </span>
          </span>
          <ExternalLink
            aria-hidden="true"
            class="size-4 shrink-0 text-muted-foreground transition-colors group-hover:text-primary"
          />
        </a>
      </header>

      <div v-if="loading" class="flex min-h-80 items-center justify-center">
        <Spin size="large" tip="正在读取回测表现……" />
      </div>

      <Alert
        v-else-if="loadError"
        show-icon
        type="error"
        message="无法打开回测分享"
        :description="loadError"
      />

      <template v-else-if="share">
        <Card :bordered="false" title="策略表现">
          <div class="grid grid-cols-2 gap-3 md:grid-cols-3 xl:grid-cols-5">
            <div
              v-for="field in performanceFields"
              :key="field.label"
              class="rounded-lg border border-border bg-muted/30 p-4"
            >
              <div class="text-xs text-muted-foreground">
                {{ field.label }}
              </div>
              <div
                class="mt-1 text-xl font-semibold tabular-nums"
                :class="toneClass(field.tone)"
              >
                {{ field.value }}
              </div>
            </div>
          </div>
          <p class="mb-0 mt-3 text-xs text-muted-foreground">
            资金周转口径：资金周转值＝各批买入成交额×持有自然日÷回测总自然日；买入日和卖出日均计入，期末持仓计至回测结束日。资金收益率＝总收益金额÷资金周转值。
          </p>
        </Card>

        <Card :bordered="false">
          <div
            class="mb-4 flex flex-col gap-2 md:flex-row md:items-center md:justify-between"
          >
            <div>
              <h2 class="m-0 text-lg font-semibold">策略权益与买入持有</h2>
              <p class="mb-0 mt-1 text-xs text-muted-foreground">
                {{ share.result.start }} 至 {{ share.result.end }} ·
                {{ KLINE_INTERVAL_LABELS[share.result.interval] }} ·
                {{ share.result.bar_count }} 根 K 线
              </p>
            </div>
            <div class="flex flex-wrap gap-2">
              <Tag color="blue">{{ STRATEGY_TITLES[share.strategy] }}</Tag>
              <Tag>买入持有</Tag>
            </div>
          </div>
          <EquityChart
            :is-dark="isDark"
            :points="share.result.equity_curve"
            :strategy-title="STRATEGY_TITLES[share.strategy]"
            :trades="share.result.trades"
          />
          <div class="mt-3 text-xs text-muted-foreground">
            悬停可查看当时的策略权益、持仓、持仓盈亏比例、现金与买入持有市值；B/S
            分别标记买入和卖出。Canvas 图表由 TradingView Lightweight Charts™
            提供。
          </div>
        </Card>

        <Card :bordered="false" title="回测方案">
          <div class="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
            <div
              v-for="field in parameterFields"
              :key="field.label"
              class="rounded-lg border border-border bg-muted/30 p-4"
            >
              <div class="text-xs text-muted-foreground">{{ field.label }}</div>
              <div class="mt-1 font-semibold">{{ field.value }}</div>
            </div>
          </div>
        </Card>

        <Card :bordered="false" title="资金与执行摘要">
          <div class="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
            <div
              v-for="field in executionFields"
              :key="field.label"
              class="rounded-lg border border-border bg-muted/30 p-4"
            >
              <div class="text-xs text-muted-foreground">{{ field.label }}</div>
              <div class="mt-1 font-semibold">{{ field.value }}</div>
            </div>
          </div>
        </Card>

        <Card :bordered="false" title="交易费用与执行假设">
          <div class="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
            <div
              v-for="field in feeFields"
              :key="field.label"
              class="rounded-lg border border-border bg-muted/30 p-4"
            >
              <div class="text-xs text-muted-foreground">{{ field.label }}</div>
              <div class="mt-1 font-semibold">{{ field.value }}</div>
            </div>
          </div>
          <div class="mt-4 rounded-lg border border-border bg-muted/20 p-4">
            <div class="text-xs text-muted-foreground">执行假设</div>
            <div class="mt-1 text-sm">
              {{ share.result.execution_assumption }}
            </div>
          </div>
        </Card>

        <Card :bordered="false" title="成交明细">
          <Empty
            v-if="share.result.trades.length === 0"
            description="本次回测没有成交"
          />
          <Table
            v-else
            :columns="tradeColumns"
            :data-source="share.result.trades"
            :pagination="{ pageSize: 20, showSizeChanger: true }"
            :row-key="tradeRowKey"
            :scroll="{ x: 1450 }"
            size="small"
          >
            <template #bodyCell="{ column, record }">
              <template
                v-if="['signal_time', 'time'].includes(String(column.key))"
              >
                {{ formatTime(record[String(column.key)]) }}
              </template>
              <template v-else-if="column.key === 'side'">
                <Tag :color="record.side === 'buy' ? 'green' : 'red'">
                  {{ record.side === 'buy' ? '买入' : '卖出' }}
                </Tag>
              </template>
              <template v-else-if="column.key === 'reason'">
                {{ tradeReason(record.reason) }}
              </template>
              <template v-else-if="column.key === 'signal_rate'">
                {{ formatPercent(record.signal_rate) }}
              </template>
              <template
                v-else-if="
                  ['quantity', 'position_after'].includes(String(column.key))
                "
              >
                {{ record[String(column.key)] }}
              </template>
              <template
                v-else-if="
                  [
                    'grid_level',
                    'execution_price',
                    'notional',
                    'total_fee',
                    'realized_pnl',
                    'cash_after',
                  ].includes(String(column.key))
                "
              >
                {{ tradeNumber(record, column.key) }}
              </template>
            </template>
          </Table>
          <Alert
            v-if="share.result.trades_truncated"
            class="mt-4"
            show-icon
            type="warning"
            message="成交明细已截断"
            description="快照仅保留前 2000 条成交明细，页面上方统计指标仍包含全部成交。"
          />
        </Card>

        <Card
          v-if="share.result.warnings.length > 0"
          :bordered="false"
          title="回测提示"
        >
          <div class="flex flex-col gap-2">
            <Alert
              v-for="warning in share.result.warnings"
              :key="warning"
              show-icon
              type="warning"
              :message="warning"
            />
          </div>
        </Card>
      </template>
    </main>
  </div>
</template>
