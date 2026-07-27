<script setup lang="ts">
import type {
  GridBacktestCoverage,
  GridBacktestDefaults,
  GridBacktestRequest,
  GridBacktestResult,
  GridBacktestTrade,
} from '#/api/grid-backtest';
import type { KlineInterval, MarketDataExtraction } from '#/api/kline';
import type { TradingFeeValues } from '#/api/trading-fees';

import { computed, onActivated, onUnmounted, reactive, ref } from 'vue';

import { useAccess } from '@vben/access';
import { Page } from '@vben/common-ui';
import { usePreferences } from '@vben/preferences';

import {
  Alert,
  Button,
  Card,
  Col,
  Divider,
  Empty,
  Form,
  FormItem,
  Input,
  InputNumber,
  Radio,
  RadioGroup,
  Row,
  Select,
  Space,
  Statistic,
  Steps,
  Table,
  Tag,
  Tooltip,
  message,
} from 'ant-design-vue';

import {
  createGridBacktestShareApi,
  getGridBacktestCoverageApi,
  getGridBacktestMarketDataStatusApi,
  prepareGridBacktestMarketDataApi,
  runGridBacktestApi,
} from '#/api/grid-backtest';
import { getErrorMessage } from '#/utils/error';
import { KLINE_INTERVAL_LABELS } from '../../market/kline/interval';
import BacktestKlineCard from '../components/backtest-kline-card.vue';
import EquityChart from '../components/equity-chart.vue';
import {
  MarketDataPreparationCancelledError,
  prepareBacktestMarketData,
} from '../components/market-data-preparation';
import MarketDataStatus from '../components/market-data-status.vue';
import BacktestShareButton from '../share/backtest-share-button.vue';

defineOptions({ name: 'GridBacktest' });

interface GridBacktestForm {
  amountPerTrade: number;
  commissionPercent: number;
  end: string;
  gridMode: 'percent' | 'price';
  initialCash: number;
  initialPosition: number;
  interval: 'auto' | KlineInterval;
  lowerPrice: number;
  minCommission: number;
  percentStep: number;
  priceStep: number;
  quantityPerTrade: number;
  slippagePercent: number;
  stampDutyPercent: number;
  start: string;
  symbol: string;
  tradeMode: 'amount' | 'quantity';
  upperPrice: number;
}

const { hasAccessByCodes } = useAccess();
const { isDark } = usePreferences();
const canRun = computed(() => hasAccessByCodes(['backtest:grid:run']));
const coverage = ref<GridBacktestCoverage | null>(null);
const extraction = ref<MarketDataExtraction | null>(null);
const loadingCoverage = ref(false);
const running = ref(false);
const result = ref<GridBacktestResult | null>(null);
const lastRunPayload = ref<GridBacktestRequest | null>(null);
const form = reactive<GridBacktestForm>({
  amountPerTrade: 10_000,
  commissionPercent: 0.03,
  end: '',
  gridMode: 'price',
  initialCash: 100_000,
  initialPosition: 0,
  interval: 'auto',
  lowerPrice: 0,
  minCommission: 5,
  percentStep: 2,
  priceStep: 1,
  quantityPerTrade: 100,
  slippagePercent: 0,
  stampDutyPercent: 0.05,
  start: '',
  symbol: '',
  tradeMode: 'quantity',
  upperPrice: 0,
});
let preparationSequence = 0;

const intervalOptions = [
  { label: '自动选择', value: 'auto' },
  ...Object.entries(KLINE_INTERVAL_LABELS).map(([value, label]) => ({
    label,
    value,
  })),
];
const tradeColumns = [
  { key: 'time', title: '时间', width: 180 },
  { key: 'side', title: '方向', width: 90 },
  { key: 'reason', title: '原因', width: 110 },
  { dataIndex: 'grid_level', key: 'grid_level', title: '委托触发价', width: 110 },
  {
    dataIndex: 'execution_price',
    key: 'execution_price',
    title: '成交价',
    width: 110,
  },
  { dataIndex: 'quantity', key: 'quantity', title: '数量', width: 100 },
  { dataIndex: 'notional', key: 'notional', title: '成交额', width: 130 },
  { dataIndex: 'total_fee', key: 'total_fee', title: '费用', width: 100 },
  { dataIndex: 'realized_pnl', key: 'realized_pnl', title: '实现盈亏', width: 120 },
  { dataIndex: 'position_after', key: 'position_after', title: '持仓后', width: 100 },
  { dataIndex: 'cash_after', key: 'cash_after', title: '现金后', width: 140 },
];

// 页面按"导入行情 → 设置参数 → 运行回测 → 查看结果"四步推进，指示条与状态联动。
const stepItems = [
  { description: '输入代码并导入或更新行情', title: '导入行情' },
  { description: '设置网格触发与交易规模', title: '设置参数' },
  { description: '校验参数并执行回测', title: '运行回测' },
  { description: '查看指标、明细并分享', title: '查看结果' },
];

const symbolCleaned = computed(() => form.symbol.trim());
const symbolValid = computed(() => /^\d{6}$/.test(symbolCleaned.value));
const coverageMatches = computed(
  () =>
    Boolean(coverage.value) && coverage.value?.symbol === symbolCleaned.value,
);
const extractionMatches = computed(
  () =>
    Boolean(extraction.value) &&
    extraction.value?.symbol === symbolCleaned.value,
);

const currentStep = computed(() => {
  if (result.value) return 3;
  if (running.value) return 2;
  if (coverageMatches.value) return 1;
  return 0;
});

// 以最近收盘价演示当前参数将挂出的首笔双向委托，帮助确认参数含义。
const orderPreview = computed(() => {
  if (!coverageMatches.value || !coverage.value) return null;
  const base = Number(coverage.value.latest_close);
  if (!(base > 0)) return null;
  const buyTarget =
    form.gridMode === 'price'
      ? base - form.priceStep
      : base * (1 - form.percentStep / 100);
  const sellTarget =
    form.gridMode === 'price'
      ? base + form.priceStep
      : base * (1 + form.percentStep / 100);
  const estimateShares = (price: number) => {
    if (form.tradeMode === 'quantity') return form.quantityPerTrade;
    if (!(price > 0)) return 0;
    return Math.floor(form.amountPerTrade / (price * 100)) * 100;
  };
  return {
    base,
    buy: buyTarget >= form.lowerPrice && buyTarget > 0 ? buyTarget : null,
    buyShares: estimateShares(buyTarget),
    sell: sellTarget <= form.upperPrice ? sellTarget : null,
    sellShares: estimateShares(sellTarget),
  };
});

const runDisabledReason = computed(() => {
  if (!coverageMatches.value) return '请先完成第 1 步：导入并加载行情';
  if (running.value) return '回测执行中，请稍候';
  return '';
});

function applyTradingFees(fees: TradingFeeValues) {
  form.commissionPercent = Number((fees.commission_rate * 100).toFixed(4));
  form.minCommission = Number(fees.min_commission.toFixed(2));
  form.stampDutyPercent = Number((fees.stamp_duty_rate * 100).toFixed(4));
  form.slippagePercent = Number((fees.slippage_rate * 100).toFixed(4));
}

function applyDefaults(def: GridBacktestDefaults) {
  form.lowerPrice = def.lower_price;
  form.upperPrice = def.upper_price;
  form.gridMode = def.grid_mode || 'price';
  form.priceStep = def.price_step || 1;
  form.percentStep = def.percent_step || 2;
  form.tradeMode = def.trade_mode || 'quantity';
  form.quantityPerTrade = def.quantity_per_trade || 100;
  form.amountPerTrade = def.amount_per_trade || 10000;
  form.initialPosition = def.initial_position || 0;
  form.initialCash = def.initial_cash;
  applyTradingFees(def);
}

async function loadCoverage() {
  if (!symbolValid.value) {
    message.warning('请输入正确的 6 位股票或 ETF 代码');
    return;
  }
  const sequence = (preparationSequence += 1);
  const targetSymbol = symbolCleaned.value;
  loadingCoverage.value = true;
  result.value = null;
  lastRunPayload.value = null;
  try {
    const prepared = await prepareBacktestMarketData(
      {
        prepare: prepareGridBacktestMarketDataApi,
        status: getGridBacktestMarketDataStatusApi,
      },
      targetSymbol,
      {
        cancelled: () => sequence !== preparationSequence,
        onStatus: (current: MarketDataExtraction) => {
          if (sequence === preparationSequence) extraction.value = current;
        },
      },
    );
    if (sequence !== preparationSequence) return;
    const data = await getGridBacktestCoverageApi(targetSymbol);
    if (sequence !== preparationSequence) return;
    coverage.value = data;
    form.start = data.suggested_start;
    form.end = data.suggested_end;
    applyDefaults(data.defaults);
    if (prepared.degraded) {
      message.warning('增量更新失败，已加载最近一次成功行情与 K 线');
    } else {
      message.success(
        data.trading_fee_source === 'user'
          ? '行情已更新并加载 K 线，已自动带入我的交易费用'
          : '行情已更新并加载 K 线，已带入系统默认交易费用',
      );
    }
  } catch (error) {
    if (error instanceof MarketDataPreparationCancelledError) return;
    coverage.value = null;
    message.error(getErrorMessage(error, '行情提取或增量更新失败'));
  } finally {
    if (sequence === preparationSequence) loadingCoverage.value = false;
  }
}

async function refreshTradingFees() {
  if (!coverageMatches.value) return;
  try {
    const data = await getGridBacktestCoverageApi(form.symbol);
    if (
      result.value &&
      tradingFeeSummary(result.value.trading_fees) !==
        tradingFeeSummary(data.defaults)
    ) {
      result.value = null;
      lastRunPayload.value = null;
    }
    applyTradingFees(data.defaults);
    if (coverage.value) {
      coverage.value.trading_fee_source = data.trading_fee_source;
    }
  } catch {
    // 后台刷新失败不阻断页面
  }
}

onActivated(refreshTradingFees);
onUnmounted(() => {
  preparationSequence += 1;
});

function validateForm() {
  if (!coverageMatches.value) return '请先加载当前证券的现有行情';
  if (!form.start || !form.end || form.start > form.end)
    return '请选择有效的回测日期范围';
  if (!(form.lowerPrice > 0 && form.upperPrice > form.lowerPrice))
    return '网格上界必须大于正数下界';
  if (form.gridMode === 'price' && !(form.priceStep > 0))
    return '价格模式下触发间距必须大于 0';
  if (form.gridMode === 'percent' && !(form.percentStep > 0))
    return '涨幅模式下触发涨跌幅必须大于 0';
  if (
    form.tradeMode === 'quantity' &&
    (form.quantityPerTrade < 100 || form.quantityPerTrade % 100 !== 0)
  )
    return '每次交易股数必须是 100 的正整数倍';
  if (form.tradeMode === 'amount' && !(form.amountPerTrade > 0))
    return '每次交易金额必须大于 0';
  if (form.initialPosition < 0 || form.initialPosition % 100 !== 0)
    return '初始持仓必须是大于等于 0 的 100 整数倍';
  if (!(form.initialCash > 0)) return '初始资金必须大于 0';
  return '';
}

function requestPayload(): GridBacktestRequest {
  return {
    amount_per_trade: form.tradeMode === 'amount' ? form.amountPerTrade : undefined,
    end: form.end,
    grid_mode: form.gridMode,
    initial_cash: form.initialCash,
    initial_position: form.initialPosition,
    interval: form.interval,
    lower_price: form.lowerPrice,
    percent_step: form.gridMode === 'percent' ? form.percentStep : undefined,
    price_step: form.gridMode === 'price' ? form.priceStep : undefined,
    quantity_per_trade: form.tradeMode === 'quantity' ? form.quantityPerTrade : undefined,
    start: form.start,
    symbol: form.symbol,
    trade_mode: form.tradeMode,
    upper_price: form.upperPrice,
  };
}

const shareDisabled = computed(() => !lastRunPayload.value || running.value);

function createShare() {
  const payload = lastRunPayload.value;
  if (!payload) return Promise.reject(new Error('请先完成一次网格回测'));
  return createGridBacktestShareApi(payload);
}

async function runBacktest() {
  const validationError = validateForm();
  if (validationError) {
    message.warning(validationError);
    return;
  }
  running.value = true;
  try {
    const payload = requestPayload();
    const data = await runGridBacktestApi(payload);
    result.value = data;
    lastRunPayload.value = payload;
    applyTradingFees(data.trading_fees);
    if (coverage.value) {
      coverage.value.trading_fee_source = data.trading_fee_source;
    }
    message.success(
      data.trading_fee_source === 'user'
        ? '网格回测完成，已应用我的交易费用'
        : '网格回测完成，已应用系统默认交易费用',
    );
  } catch (error) {
    message.error(getErrorMessage(error, '网格回测失败'));
  } finally {
    running.value = false;
  }
}

function formatMoney(value: number) {
  return new Intl.NumberFormat('zh-CN', {
    maximumFractionDigits: 2,
    minimumFractionDigits: 2,
  }).format(value);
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

function tradingFeeSummary(fees: TradingFeeValues) {
  return `佣金 ${(fees.commission_rate * 100).toFixed(4)}%，最低佣金 ¥${fees.min_commission.toFixed(2)}，卖出印花税 ${(fees.stamp_duty_rate * 100).toFixed(4)}%，单边滑点 ${(fees.slippage_rate * 100).toFixed(4)}%`;
}

function tradeReason(trade: Record<string, any>) {
  return trade.reason === 'grid_buy' ? '触发买入委托' : '触发卖出委托';
}

function formatOpenOrder(price: null | number) {
  return price === null ? '越出边界，未挂单' : `¥${formatMoney(price)}`;
}

function formatTradeNumber(trade: Record<string, any>, key: unknown) {
  return formatMoney(Number(trade[String(key)] ?? 0));
}

function returnColor(value: number) {
  if (value > 0) return '#10b981';
  if (value < 0) return '#ef4444';
  return undefined;
}

// 资金收益率可能因分母过小而不可解释，此时按中性样式展示占位。
function capitalReturnTone(value: null | number) {
  if (value === null) return 'neutral';
  if (value > 0) return 'gain';
  if (value < 0) return 'loss';
  return 'neutral';
}
</script>

<template>
  <Page auto-content-height>
    <div class="flex flex-col gap-4 pb-4">
      <Card class="backtest-panel overflow-hidden" :bordered="false">
        <div
          class="flex flex-col gap-5 lg:flex-row lg:items-center lg:justify-between"
        >
          <div>
            <div class="mb-2 flex items-center gap-3">
              <div class="fintech-header-icon">网</div>
              <h1 class="m-0 text-2xl font-bold text-foreground">动态双向委托网格回测</h1>
            </div>
            <p class="m-0 text-xs text-muted-foreground">
              一买一卖循环挂单 · 成交后重新以成交价为基准设置上下双向新委托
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
                placeholder="例如 600519、510300"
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
        :description="`可用范围 ${coverage.coverage.actual_start_date} 至 ${coverage.coverage.actual_end_date}，默认加载近五年并按日线自动回测；费用来源：${coverage.trading_fee_source === 'user' ? '我的交易费用设置' : '系统默认'}。`"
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

      <Card class="backtest-panel" :bordered="false" title="第 2 步 · 策略参数设置">
        <Form layout="vertical">
          <Divider class="param-divider" orientation="left">
            回测区间与资金
          </Divider>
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
              <FormItem label="K 线周期">
                <Select
                  v-model:value="form.interval"
                  :options="intervalOptions"
                />
              </FormItem>
            </Col>
            <Col :xs="24" :md="12" :xl="6">
              <FormItem label="初始现金（元）">
                <InputNumber
                  v-model:value="form.initialCash"
                  class="w-full"
                  :min="0.01"
                  :precision="2"
                  :step="10_000"
                />
              </FormItem>
            </Col>
            <Col :xs="24" :md="12" :xl="6">
              <FormItem
                extra="以回测区间首根收盘价确认持仓成本，可为 0"
                label="初始持仓（股）"
              >
                <InputNumber
                  v-model:value="form.initialPosition"
                  class="w-full"
                  :min="0"
                  :precision="0"
                  :step="100"
                />
              </FormItem>
            </Col>
          </Row>

          <Divider class="param-divider" orientation="left">
            网格区间与触发条件
          </Divider>
          <Alert
            v-if="coverageMatches && coverage?.defaults_note"
            class="mb-4"
            show-icon
            type="warning"
            message="建议上下界含前瞻信息"
            :description="coverage.defaults_note"
          />
          <Row :gutter="16">
            <Col :xs="24" :md="12" :xl="6">
              <FormItem
                extra="买入委托跌破下界后不再挂出"
                label="网格下界（元）"
              >
                <InputNumber
                  v-model:value="form.lowerPrice"
                  class="w-full"
                  :min="0.0001"
                  :precision="4"
                />
              </FormItem>
            </Col>
            <Col :xs="24" :md="12" :xl="6">
              <FormItem
                extra="卖出委托升破上界后不再挂出"
                label="网格上界（元）"
              >
                <InputNumber
                  v-model:value="form.upperPrice"
                  class="w-full"
                  :min="0.0001"
                  :precision="4"
                />
              </FormItem>
            </Col>
            <Col :xs="24" :md="12" :xl="6">
              <FormItem label="委托间距模式">
                <RadioGroup v-model:value="form.gridMode" button-style="solid">
                  <Radio.Button value="price">固定价差</Radio.Button>
                  <Radio.Button value="percent">固定涨跌幅</Radio.Button>
                </RadioGroup>
              </FormItem>
            </Col>
            <Col v-if="form.gridMode === 'price'" :xs="24" :md="12" :xl="6">
              <FormItem
                extra="在基准价上下各偏移该价差挂买/卖委托"
                label="触发价格间距（元）"
              >
                <InputNumber
                  v-model:value="form.priceStep"
                  class="w-full"
                  :min="0.0001"
                  :precision="4"
                  :step="0.1"
                />
              </FormItem>
            </Col>
            <Col v-else :xs="24" :md="12" :xl="6">
              <FormItem
                extra="在基准价上下各偏移该比例挂买/卖委托"
                label="触发涨跌幅（%）"
              >
                <InputNumber
                  v-model:value="form.percentStep"
                  class="w-full"
                  :min="0.01"
                  :precision="2"
                  :step="0.5"
                />
              </FormItem>
            </Col>
          </Row>

          <Divider class="param-divider" orientation="left">
            单笔交易规模
          </Divider>
          <Row :gutter="16">
            <Col :xs="24" :md="12" :xl="6">
              <FormItem label="下单方式">
                <RadioGroup v-model:value="form.tradeMode" button-style="solid">
                  <Radio.Button value="quantity">固定股数</Radio.Button>
                  <Radio.Button value="amount">固定金额</Radio.Button>
                </RadioGroup>
              </FormItem>
            </Col>
            <Col v-if="form.tradeMode === 'quantity'" :xs="24" :md="12" :xl="6">
              <FormItem
                extra="必须为 100 的整数倍"
                label="每次交易股数（股）"
              >
                <InputNumber
                  v-model:value="form.quantityPerTrade"
                  class="w-full"
                  :min="100"
                  :precision="0"
                  :step="100"
                />
              </FormItem>
            </Col>
            <Col v-else :xs="24" :md="12" :xl="6">
              <FormItem
                extra="按委托价折算股数并向下取整到一手；不足一手时跳过该笔委托"
                label="每次交易金额（元）"
              >
                <InputNumber
                  v-model:value="form.amountPerTrade"
                  class="w-full"
                  :min="1"
                  :precision="2"
                  :step="1000"
                />
              </FormItem>
            </Col>
          </Row>

          <Divider class="param-divider" orientation="left">
            交易费用（只读）
          </Divider>
          <Row :gutter="16">
            <Col :xs="24" :md="12" :xl="6">
              <FormItem label="佣金率（%）">
                <InputNumber
                  v-model:value="form.commissionPercent"
                  class="w-full"
                  disabled
                  :min="0"
                  :precision="4"
                  :step="0.01"
                />
              </FormItem>
            </Col>
            <Col :xs="24" :md="12" :xl="6">
              <FormItem label="最低佣金（元/笔）">
                <InputNumber
                  v-model:value="form.minCommission"
                  class="w-full"
                  disabled
                  :min="0"
                  :precision="2"
                />
              </FormItem>
            </Col>
            <Col :xs="24" :md="12" :xl="6">
              <FormItem label="卖出印花税率（%）">
                <InputNumber
                  v-model:value="form.stampDutyPercent"
                  class="w-full"
                  disabled
                  :min="0"
                  :precision="4"
                  :step="0.01"
                />
              </FormItem>
            </Col>
            <Col :xs="24" :md="12" :xl="6">
              <FormItem label="单边滑点（%）">
                <InputNumber
                  v-model:value="form.slippagePercent"
                  class="w-full"
                  disabled
                  :min="0"
                  :precision="4"
                  :step="0.01"
                />
              </FormItem>
            </Col>
          </Row>

          <Alert
            v-if="orderPreview"
            class="mb-4"
            show-icon
            type="info"
            message="首笔双向委托预览（以最近收盘价为基准示意）"
            :description="`基准价 ¥${formatMoney(orderPreview.base)}：买入委托 ${
              orderPreview.buy === null
                ? '低于网格下界，不挂出'
                : `≈ ¥${formatMoney(orderPreview.buy)}（${
                    orderPreview.buyShares > 0
                      ? `约 ${orderPreview.buyShares} 股`
                      : '金额不足一手，将跳过'
                  }）`
            }；卖出委托 ${
              orderPreview.sell === null
                ? '高于网格上界，不挂出'
                : `≈ ¥${formatMoney(orderPreview.sell)}（${
                    orderPreview.sellShares > 0
                      ? `约 ${orderPreview.sellShares} 股`
                      : '金额不足一手，将跳过'
                  }）`
            }。成交后将以成交价为新基准重新挂出双向委托。`"
          />

          <div class="flex flex-wrap items-center justify-between gap-3">
            <span class="text-xs text-muted-foreground">
              交易费用由“交易费用设置”统一维护，执行时后端按当前账号重新读取。
            </span>
            <Space wrap>
              <BacktestShareButton
                :create-share="createShare"
                :disabled="shareDisabled"
              />
              <Tooltip :title="runDisabledReason || undefined">
                <Button
                  v-if="canRun"
                  type="primary"
                  :disabled="!coverageMatches"
                  :loading="running"
                  @click="runBacktest"
                >
                  第 3 步 · 开始网格回测
                </Button>
              </Tooltip>
            </Space>
          </div>
        </Form>
      </Card>

      <template v-if="result">
        <Alert
          show-icon
          type="info"
          :message="`本次实际采用${result.trading_fee_source === 'user' ? '我的交易费用' : '系统默认交易费用'}`"
          :description="tradingFeeSummary(result.trading_fees)"
        />
        <div class="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-5">
          <div
            class="stat-card-wrapper"
            :class="
              result.metrics.total_return > 0
                ? 'gain'
                : result.metrics.total_return < 0
                  ? 'loss'
                  : 'neutral'
            "
          >
            <Statistic
              title="策略总收益"
              :precision="2"
              suffix="%"
              :value="result.metrics.total_return * 100"
              :value-style="{ color: returnColor(result.metrics.total_return) }"
            />
          </div>
          <div class="stat-card-wrapper neutral">
            <Statistic
              title="资金周转值"
              :precision="2"
              prefix="¥"
              :value="result.metrics.capital_turnover_value"
            />
          </div>
          <div
            class="stat-card-wrapper"
            :class="capitalReturnTone(result.metrics.capital_return)"
          >
            <Statistic
              v-if="result.metrics.capital_return !== null"
              title="资金收益率"
              :precision="2"
              suffix="%"
              :value="result.metrics.capital_return * 100"
              :value-style="{
                color: returnColor(result.metrics.capital_return),
              }"
            />
            <template v-else>
              <div class="ant-statistic-title">资金收益率</div>
              <div class="text-2xl font-semibold text-muted-foreground">—</div>
              <div class="mt-1 text-xs text-muted-foreground">
                实际动用资金过少，该比率不可解释
              </div>
            </template>
          </div>
          <div class="stat-card-wrapper neutral">
            <Statistic
              title="平均持仓敞口"
              :precision="1"
              suffix="%"
              :value="result.metrics.average_exposure * 100"
            />
            <div class="mt-1 text-xs text-muted-foreground">
              空仓 {{ (result.metrics.flat_bar_ratio * 100).toFixed(1) }}% 的 K 线
            </div>
          </div>
          <div
            class="stat-card-wrapper"
            :class="
              result.metrics.annualized_return > 0
                ? 'gain'
                : result.metrics.annualized_return < 0
                  ? 'loss'
                  : 'neutral'
            "
          >
            <Statistic
              title="年化收益"
              :precision="2"
              suffix="%"
              :value="result.metrics.annualized_return * 100"
              :value-style="{
                color: returnColor(result.metrics.annualized_return),
              }"
            />
          </div>
          <div class="stat-card-wrapper loss">
            <Statistic
              title="最大回撤"
              :precision="2"
              suffix="%"
              :value="result.metrics.max_drawdown * 100"
              :value-style="{ color: '#ef4444' }"
            />
          </div>
          <div
            class="stat-card-wrapper"
            :class="
              result.metrics.excess_return > 0
                ? 'gain'
                : result.metrics.excess_return < 0
                  ? 'loss'
                  : 'neutral'
            "
          >
            <Statistic
              title="相对买入持有"
              :precision="2"
              suffix="%"
              :value="result.metrics.excess_return * 100"
              :value-style="{
                color: returnColor(result.metrics.excess_return),
              }"
            />
          </div>
          <div class="stat-card-wrapper neutral">
            <Statistic
              title="期末资产"
              :precision="2"
              prefix="¥"
              :value="result.metrics.final_value"
            />
          </div>
          <div class="stat-card-wrapper neutral">
            <Statistic
              title="网格成交"
              suffix="笔"
              :value="result.metrics.grid_trade_count"
            />
          </div>
          <div class="stat-card-wrapper neutral">
            <Statistic
              title="总费用"
              :precision="2"
              prefix="¥"
              :value="result.metrics.total_fees"
            />
          </div>
          <div class="stat-card-wrapper neutral">
            <Statistic
              title="期末持仓"
              suffix="股/份"
              :value="result.metrics.ending_position"
            />
          </div>
        </div>
        <p class="m-0 text-xs text-muted-foreground">
          资金周转口径：资金周转值＝各批买入成交额×持有自然日÷回测总自然日；买入日和卖出日均计入，期末持仓计至回测结束日。资金收益率＝总收益金额÷资金周转值。
        </p>

        <Card class="backtest-panel" :bordered="false">
          <div
            class="mb-4 flex flex-col gap-2 md:flex-row md:items-center md:justify-between"
          >
            <div>
              <h2 class="m-0 text-lg font-semibold text-foreground">
                动态网格权益与买入持有
              </h2>
              <p class="mb-0 mt-1 text-xs text-muted-foreground">
                {{ result.start }} 至 {{ result.end }} ·
                {{ KLINE_INTERVAL_LABELS[result.interval] }} ·
                {{ result.bar_count }} 根 K 线
              </p>
            </div>
            <Space wrap>
              <Tag color="blue">动态网格策略</Tag>
              <Tag>买入持有</Tag>
              <Tag color="purple">
                {{ form.gridMode === 'price' ? `触发价差 ¥${form.priceStep}` : `触发涨跌幅 ${form.percentStep}%` }}
              </Tag>
            </Space>
          </div>
          <EquityChart
            :is-dark="isDark"
            :points="result.equity_curve"
            strategy-title="动态网格"
            :trades="result.trades"
          />
          <div class="mt-3 text-xs text-muted-foreground">
            Canvas 图表由 TradingView Lightweight Charts™ 提供。
          </div>
        </Card>

        <Card class="backtest-panel" :bordered="false" title="执行摘要">
          <div class="grid grid-cols-2 gap-4 md:grid-cols-4 xl:grid-cols-6">
            <div>
              <div class="summary-label">初始持仓</div>
              <div class="summary-value">
                {{ result.metrics.initial_position }} 股/份
              </div>
            </div>
            <div>
              <div class="summary-label">期末现金</div>
              <div class="summary-value">
                ¥{{ formatMoney(result.metrics.ending_cash) }}
              </div>
            </div>
            <div>
              <div class="summary-label">已实现盈亏</div>
              <div class="summary-value">
                ¥{{ formatMoney(result.metrics.realized_pnl) }}
              </div>
            </div>
            <div>
              <div class="summary-label">未实现盈亏</div>
              <div class="summary-value">
                ¥{{ formatMoney(result.metrics.unrealized_pnl) }}
              </div>
            </div>
            <div>
              <div class="summary-label">资金换手</div>
              <div class="summary-value">
                {{ (result.metrics.turnover * 100).toFixed(2) }}%
              </div>
            </div>
            <div>
              <div class="summary-label">跳过订单</div>
              <div class="summary-value">
                {{ result.metrics.skipped_order_count }} 笔
              </div>
            </div>
            <div>
              <div class="summary-label">期末买入挂单</div>
              <div class="summary-value">
                {{ formatOpenOrder(result.open_orders.buy) }}
              </div>
            </div>
            <div>
              <div class="summary-label">期末卖出挂单</div>
              <div class="summary-value">
                {{ formatOpenOrder(result.open_orders.sell) }}
              </div>
            </div>
          </div>
        </Card>

        <Card class="backtest-panel" :bordered="false" title="成交明细">
          <Table
            :columns="tradeColumns"
            :data-source="result.trades"
            :pagination="{ pageSize: 20, showSizeChanger: true }"
            :row-key="
              (record: GridBacktestTrade, index?: number) =>
                `${record.time}-${record.side}-${index}`
            "
            :scroll="{ x: 1350 }"
            size="small"
          >
            <template #bodyCell="{ column, record }">
              <template v-if="column.key === 'time'">
                {{ formatTime(record.time) }}
              </template>
              <template v-else-if="column.key === 'side'">
                <span
                  class="pill-tag"
                  :class="
                    record.side === 'buy' ? 'pill-tag-buy' : 'pill-tag-sell'
                  "
                >
                  {{ record.side === 'buy' ? '买入' : '卖出' }}
                </span>
              </template>
              <template v-else-if="column.key === 'reason'">
                {{ tradeReason(record) }}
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
                {{ formatTradeNumber(record, column.key) }}
              </template>
            </template>
          </Table>
        </Card>

        <Alert show-icon type="warning" message="回测假设与数据限制">
          <template #description>
            <ul class="m-0 pl-5">
              <li>{{ result.execution_assumption }}</li>
              <li v-for="warning in result.warnings" :key="warning">
                {{ warning }}
              </li>
            </ul>
          </template>
        </Alert>
      </template>

      <Card v-else class="backtest-panel" :bordered="false">
        <Empty
          description="按顶部步骤操作：第 1 步导入行情（默认加载近五年 K 线）→ 第 2 步设置参数 → 第 3 步开始回测，结果将展示在此处"
        />
      </Card>
    </div>
  </Page>
</template>

<style scoped>
.backtest-panel {
  color: hsl(var(--foreground));
  background: hsl(var(--card));
  border: 1px solid hsl(var(--border));
  box-shadow: 0 8px 30px hsl(var(--foreground) / 4%);
}

.param-divider {
  margin: 4px 0 12px;
}

.param-divider :deep(.ant-divider-inner-text) {
  font-size: 13px;
  font-weight: 600;
  color: hsl(var(--muted-foreground));
}

.summary-label {
  font-size: 12px;
  color: hsl(var(--muted-foreground));
}

.summary-value {
  margin-top: 4px;
  font-size: 15px;
  font-weight: 600;
  color: hsl(var(--foreground));
}

:global(.dark) .backtest-panel {
  box-shadow: 0 12px 36px rgb(0 0 0 / 24%);
}
</style>
