<script setup lang="ts">
import type {
  AddSizingMode,
  AddSizingRequest,
  DipBuyBacktestCoverage,
  DipBuyBacktestRequest,
  DipBuyBacktestResult,
  DipBuyBacktestTrade,
  DipBuyStrategyType,
  DrawdownBuyBacktestCoverage,
  DrawdownBuyBacktestRequest,
  MarketDataExtraction,
  PositionLossBacktestCoverage,
  PositionLossBacktestRequest,
  TradingFeeValues,
} from '#/api';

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
  message,
  RadioButton,
  RadioGroup,
  Row,
  Space,
  Statistic,
  Steps,
  Table,
  Tag,
  Tooltip,
} from 'ant-design-vue';

import {
  createDipBuyBacktestShareApi,
  createDrawdownBuyBacktestShareApi,
  createPositionLossBacktestShareApi,
  getDipBuyBacktestCoverageApi,
  getDipBuyBacktestMarketDataStatusApi,
  getDrawdownBuyBacktestCoverageApi,
  getDrawdownBuyBacktestMarketDataStatusApi,
  getPositionLossBacktestCoverageApi,
  getPositionLossBacktestMarketDataStatusApi,
  prepareDipBuyBacktestMarketDataApi,
  prepareDrawdownBuyBacktestMarketDataApi,
  preparePositionLossBacktestMarketDataApi,
  runDipBuyBacktestApi,
  runDrawdownBuyBacktestApi,
  runPositionLossBacktestApi,
} from '#/api';
import { getErrorMessage } from '#/utils/error';

import BacktestKlineCard from '../components/backtest-kline-card.vue';
import EquityChart from '../components/equity-chart.vue';
import {
  MarketDataPreparationCancelledError,
  prepareBacktestMarketData,
} from '../components/market-data-preparation';
import MarketDataStatus from '../components/market-data-status.vue';
import BacktestShareButton from '../share/backtest-share-button.vue';

defineOptions({ name: 'DipBuyBacktest' });

const props = withDefaults(
  defineProps<{
    strategyType?: DipBuyStrategyType;
  }>(),
  {
    strategyType: 'daily_drop',
  },
);

interface DipBuyBacktestForm {
  addSizingMode: AddSizingMode;
  amountPerAdd: number;
  commissionPercent: number;
  dropPercent: number;
  drawdownPercent: number;
  end: string;
  initialCash: number;
  minCommission: number;
  positionLossPercent: number;
  quantityPerAdd: number;
  slippagePercent: number;
  stampDutyPercent: number;
  start: string;
  symbol: string;
  takeProfitPercent: number;
}

const { hasAccessByCodes } = useAccess();
const { isDark } = usePreferences();
const RUN_PERMISSION_CODES: Record<DipBuyStrategyType, string> = {
  daily_drop: 'backtest:dip-buy:run',
  drawdown: 'backtest:drawdown-buy:run',
  position_loss: 'backtest:position-loss:run',
};
const STRATEGY_LABELS: Record<DipBuyStrategyType, string> = {
  daily_drop: '单日跌幅加仓',
  drawdown: '回撤档位买入',
  position_loss: '持仓亏损分档加仓',
};
const PAGE_TITLES: Record<DipBuyStrategyType, string> = {
  daily_drop: '跌幅加仓自动交易回测',
  drawdown: '回撤买入自动交易回测',
  position_loss: '持仓亏损加仓自动交易回测',
};
const STRATEGY_ICONS: Record<DipBuyStrategyType, string> = {
  daily_drop: '跌',
  drawdown: '撤',
  position_loss: '亏',
};
const EXECUTION_SUMMARIES: Record<DipBuyStrategyType, string> = {
  daily_drop: '当日收盘较前一交易日达到下跌阈值时，在下一交易日开盘加仓。',
  drawdown:
    '收盘价相对本轮最高收盘价每扩大一个回撤档位，在下一交易日开盘买入。',
  position_loss:
    '首个交易日开盘建立基础持仓；整体净持仓亏损每扩大一个档位，在下一交易日开盘加仓。',
};
const canRun = computed(() =>
  hasAccessByCodes([RUN_PERMISSION_CODES[props.strategyType]]),
);
const coverage = ref<
  | DipBuyBacktestCoverage
  | DrawdownBuyBacktestCoverage
  | null
  | PositionLossBacktestCoverage
>(null);
const extraction = ref<MarketDataExtraction | null>(null);
const loadingCoverage = ref(false);
const running = ref(false);
const result = ref<DipBuyBacktestResult | null>(null);
const lastRunPayload = ref<
  | DipBuyBacktestRequest
  | DrawdownBuyBacktestRequest
  | null
  | PositionLossBacktestRequest
>(null);
const form = reactive<DipBuyBacktestForm>({
  addSizingMode: 'quantity',
  amountPerAdd: 10_000,
  commissionPercent: 0.03,
  dropPercent: 3,
  drawdownPercent: 2,
  end: '',
  initialCash: 100_000,
  minCommission: 5,
  positionLossPercent: 2,
  quantityPerAdd: 100,
  slippagePercent: 0,
  stampDutyPercent: 0.05,
  start: '',
  symbol: '',
  takeProfitPercent: 5,
});
let preparationSequence = 0;

const tradeColumns = [
  { key: 'signal_time', title: '信号日期', width: 150 },
  { key: 'time', title: '成交日期', width: 150 },
  { key: 'side', title: '方向', width: 90 },
  { key: 'reason', title: '原因', width: 120 },
  { key: 'signal_rate', title: '触发比例', width: 110 },
  {
    dataIndex: 'execution_price',
    key: 'execution_price',
    title: '成交价',
    width: 110,
  },
  { dataIndex: 'quantity', key: 'quantity', title: '数量', width: 100 },
  { dataIndex: 'notional', key: 'notional', title: '成交额', width: 130 },
  { dataIndex: 'total_fee', key: 'total_fee', title: '费用', width: 100 },
  {
    dataIndex: 'realized_pnl',
    key: 'realized_pnl',
    title: '本次已实现盈亏',
    width: 150,
  },
  {
    dataIndex: 'position_after',
    key: 'position_after',
    title: '成交后持仓',
    width: 120,
  },
  {
    dataIndex: 'cash_after',
    key: 'cash_after',
    title: '成交后现金',
    width: 140,
  },
];

// 页面按"导入行情 → 设置参数 → 运行回测 → 查看结果"四步推进，指示条与状态联动。
const stepItems = [
  { description: '输入代码并导入或更新行情', title: '导入行情' },
  { description: '设置触发条件与加仓规模', title: '设置参数' },
  { description: '校验参数并执行回测', title: '运行回测' },
  { description: '查看指标、明细并分享', title: '查看结果' },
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
  if (running.value) return '回测执行中，请稍候';
  return '';
});
const pageTitle = computed(() => PAGE_TITLES[props.strategyType]);
const strategyIcon = computed(() => STRATEGY_ICONS[props.strategyType]);
const strategyExecutionSummary = computed(
  () => EXECUTION_SUMMARIES[props.strategyType],
);

function applyCoverageDefaults(
  data:
    | DipBuyBacktestCoverage
    | DrawdownBuyBacktestCoverage
    | PositionLossBacktestCoverage,
) {
  form.start = data.suggested_start;
  form.end = data.suggested_end;
  if (data.defaults.strategy_type === 'position_loss') {
    form.positionLossPercent = data.defaults.position_loss_threshold * 100;
  } else if (data.defaults.strategy_type === 'drawdown') {
    form.drawdownPercent = data.defaults.drawdown_threshold * 100;
  } else {
    form.dropPercent = data.defaults.drop_threshold * 100;
  }
  form.takeProfitPercent = data.defaults.take_profit_threshold * 100;
  form.quantityPerAdd = data.defaults.quantity_per_add;
  form.amountPerAdd = data.defaults.amount_per_add;
  form.addSizingMode = data.defaults.add_sizing_mode;
  form.initialCash = data.defaults.initial_cash;
  applyTradingFees(data.defaults);
}

function getCoverage(symbol: string) {
  if (props.strategyType === 'position_loss') {
    return getPositionLossBacktestCoverageApi(symbol);
  }
  if (props.strategyType === 'drawdown') {
    return getDrawdownBuyBacktestCoverageApi(symbol);
  }
  return getDipBuyBacktestCoverageApi(symbol);
}

function marketDataApi() {
  if (props.strategyType === 'position_loss') {
    return {
      prepare: preparePositionLossBacktestMarketDataApi,
      status: getPositionLossBacktestMarketDataStatusApi,
    };
  }
  if (props.strategyType === 'drawdown') {
    return {
      prepare: prepareDrawdownBuyBacktestMarketDataApi,
      status: getDrawdownBuyBacktestMarketDataStatusApi,
    };
  }
  return {
    prepare: prepareDipBuyBacktestMarketDataApi,
    status: getDipBuyBacktestMarketDataStatusApi,
  };
}

function applyTradingFees(fees: TradingFeeValues) {
  form.commissionPercent = fees.commission_rate * 100;
  form.minCommission = fees.min_commission;
  form.stampDutyPercent = fees.stamp_duty_rate * 100;
  form.slippagePercent = fees.slippage_rate * 100;
}

async function loadCoverage() {
  if (!symbolValid.value) {
    message.warning('请输入六位沪深证券代码，例如 600519 或 510300');
    return;
  }
  const symbol = form.symbol.trim();
  const sequence = ++preparationSequence;
  loadingCoverage.value = true;
  coverage.value = null;
  extraction.value = null;
  result.value = null;
  lastRunPayload.value = null;
  try {
    const prepared = await prepareBacktestMarketData(marketDataApi(), symbol, {
      cancelled: () => sequence !== preparationSequence,
      onStatus: (current) => {
        if (sequence === preparationSequence) extraction.value = current;
      },
    });
    if (sequence !== preparationSequence) return;
    const data = await getCoverage(symbol);
    if (sequence !== preparationSequence) return;
    coverage.value = data;
    form.symbol = data.symbol;
    applyCoverageDefaults(data);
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
    const data = await getCoverage(form.symbol);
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
    // 后台刷新失败不阻断页面；执行接口仍会按当前账号重新读取权威费用。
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
  if (
    props.strategyType === 'daily_drop' &&
    !(form.dropPercent > 0 && form.dropPercent <= 50)
  )
    return '当日下跌阈值必须大于 0% 且不超过 50%';
  if (
    props.strategyType === 'position_loss' &&
    !(form.positionLossPercent > 0 && form.positionLossPercent <= 50)
  )
    return '持仓亏损分档必须大于 0% 且不超过 50%';
  if (
    props.strategyType === 'drawdown' &&
    !(form.drawdownPercent > 0 && form.drawdownPercent <= 50)
  )
    return '回撤买入档位必须大于 0% 且不超过 50%';
  if (!(form.takeProfitPercent > 0 && form.takeProfitPercent <= 200))
    return '整体浮盈阈值必须大于 0% 且不超过 200%';
  if (!(form.initialCash > 0)) return '初始资金必须大于 0';
  if (
    form.addSizingMode === 'quantity' &&
    (form.quantityPerAdd < 100 || form.quantityPerAdd % 100)
  )
    return '每次加仓数量必须是 100 的正整数倍';
  if (form.addSizingMode === 'amount' && !(form.amountPerAdd > 0))
    return '每次加仓金额必须大于 0';
  return '';
}

function addSizingPayload(): AddSizingRequest {
  return form.addSizingMode === 'amount'
    ? { amount_per_add: form.amountPerAdd }
    : { quantity_per_add: form.quantityPerAdd };
}

function commonRequestPayload() {
  return {
    ...addSizingPayload(),
    end: form.end,
    initial_cash: form.initialCash,
    start: form.start,
    symbol: form.symbol,
    take_profit_threshold: form.takeProfitPercent / 100,
  };
}

function requestPayload():
  | DipBuyBacktestRequest
  | DrawdownBuyBacktestRequest
  | PositionLossBacktestRequest {
  const payload = commonRequestPayload();
  if (props.strategyType === 'position_loss') {
    return {
      ...payload,
      position_loss_threshold: form.positionLossPercent / 100,
    };
  }
  if (props.strategyType === 'drawdown') {
    return {
      ...payload,
      drawdown_threshold: form.drawdownPercent / 100,
    };
  }
  return {
    ...payload,
    drop_threshold: form.dropPercent / 100,
  };
}

function executeBacktest(
  payload:
    | DipBuyBacktestRequest
    | DrawdownBuyBacktestRequest
    | PositionLossBacktestRequest,
) {
  if ('position_loss_threshold' in payload) {
    return runPositionLossBacktestApi(payload);
  }
  if ('drawdown_threshold' in payload) {
    return runDrawdownBuyBacktestApi(payload);
  }
  return runDipBuyBacktestApi(payload);
}

const shareDisabled = computed(() => !lastRunPayload.value || running.value);

function createShare() {
  const payload = lastRunPayload.value;
  if (!payload) {
    return Promise.reject(
      new Error(`请先完成一次${strategyLabel(props.strategyType)}回测`),
    );
  }
  if ('position_loss_threshold' in payload) {
    return createPositionLossBacktestShareApi(payload);
  }
  if ('drawdown_threshold' in payload) {
    return createDrawdownBuyBacktestShareApi(payload);
  }
  return createDipBuyBacktestShareApi(payload);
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
    const data = await executeBacktest(payload);
    result.value = data;
    lastRunPayload.value = payload;
    applyTradingFees(data.trading_fees);
    if (coverage.value) {
      coverage.value.trading_fee_source = data.trading_fee_source;
    }
    message.success(
      data.trading_fee_source === 'user'
        ? `${strategyLabel(props.strategyType)}回测完成，已应用我的交易费用`
        : `${strategyLabel(props.strategyType)}回测完成，已应用系统默认交易费用`,
    );
  } catch (error) {
    message.error(
      getErrorMessage(error, `${strategyLabel(props.strategyType)}回测失败`),
    );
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

function formatDate(timestamp: number) {
  return new Intl.DateTimeFormat('zh-CN', {
    day: '2-digit',
    month: '2-digit',
    timeZone: 'Asia/Shanghai',
    year: 'numeric',
  }).format(new Date(timestamp * 1000));
}

function tradingFeeSummary(fees: TradingFeeValues) {
  return `佣金 ${(fees.commission_rate * 100).toFixed(4)}%，最低佣金 ¥${fees.min_commission.toFixed(2)}，卖出印花税 ${(fees.stamp_duty_rate * 100).toFixed(4)}%，单边滑点 ${(fees.slippage_rate * 100).toFixed(4)}%`;
}

function tradeReason(trade: Record<string, any>) {
  if (trade.reason === 'initial_position') return '初始建仓';
  if (trade.reason === 'daily_drop_add') return '单日跌幅加仓';
  if (trade.reason === 'position_loss_add') return '持仓亏损加仓';
  if (trade.reason === 'drawdown_add') return '回撤档位买入';
  return '浮盈清仓';
}

function strategyLabel(strategyType: DipBuyStrategyType) {
  return STRATEGY_LABELS[strategyType];
}

function addSignalLabel(strategyType: DipBuyStrategyType) {
  const labels: Record<DipBuyStrategyType, string> = {
    daily_drop: '单日下跌信号',
    drawdown: '回撤档位信号',
    position_loss: '亏损分档信号',
  };
  return labels[strategyType];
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

function pendingSignalLabel(signal: DipBuyBacktestResult['pending_signal']) {
  if (signal === 'add') return '待加仓';
  if (signal === 'liquidate') return '待清仓';
  return '无';
}
</script>

<template>
  <Page auto-content-height>
    <div class="flex flex-col gap-4 pb-4">
      <Card class="strategy-panel overflow-hidden" :bordered="false">
        <div
          class="flex flex-col gap-5 lg:flex-row lg:items-center lg:justify-between"
        >
          <div>
            <div class="mb-2 flex items-center gap-3">
              <div class="fintech-header-icon">{{ strategyIcon }}</div>
              <h1 class="m-0 text-2xl font-bold text-foreground">
                {{ pageTitle }}
              </h1>
            </div>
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
        :description="`可用范围 ${coverage.coverage.actual_start_date} 至 ${coverage.coverage.actual_end_date}；策略固定使用日线，默认回测近五年；费用来源：${coverage.trading_fee_source === 'user' ? '我的交易费用设置' : '系统默认'}。`"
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
        message="信号与成交时间分离"
        :description="`${strategyExecutionSummary} 清仓信号同样在收盘确认，所有信号均在下一交易日开盘成交，避免未来函数。`"
      />

      <Card class="strategy-panel" :bordered="false" title="第 2 步 · 策略参数设置">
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
              <FormItem label="初始资金（元）">
                <InputNumber
                  v-model:value="form.initialCash"
                  class="w-full"
                  :min="0.01"
                  :precision="2"
                  :step="10_000"
                />
              </FormItem>
            </Col>
          </Row>

          <Divider class="param-divider" orientation="left">
            触发与清仓条件
          </Divider>
          <Row :gutter="16">
            <Col
              v-if="props.strategyType === 'daily_drop'"
              :xs="24"
              :md="12"
              :xl="6"
            >
              <FormItem label="当日下跌阈值（%）">
                <InputNumber
                  v-model:value="form.dropPercent"
                  class="w-full"
                  :max="50"
                  :min="0.0001"
                  :precision="4"
                  :step="0.5"
                />
              </FormItem>
            </Col>
            <Col
              v-else-if="props.strategyType === 'position_loss'"
              :xs="24"
              :md="12"
              :xl="6"
            >
              <FormItem
                label="持仓净亏损分档（%）"
                extra="默认 2%，依次在 -2%、-4%、-6% 等档位各触发一次"
              >
                <InputNumber
                  v-model:value="form.positionLossPercent"
                  class="w-full"
                  :max="50"
                  :min="0.0001"
                  :precision="4"
                  :step="0.5"
                />
              </FormItem>
            </Col>
            <Col v-else :xs="24" :md="12" :xl="6">
              <FormItem
                label="回撤买入档位（%）"
                extra="以本轮最高收盘价为基准，默认依次在 2%、4%、6% 等累计回撤处买入"
              >
                <InputNumber
                  v-model:value="form.drawdownPercent"
                  class="w-full"
                  :max="50"
                  :min="0.0001"
                  :precision="4"
                  :step="0.5"
                />
              </FormItem>
            </Col>
            <Col :xs="24" :md="12" :xl="6">
              <FormItem
                :label="
                  props.strategyType === 'drawdown'
                    ? '累计净收益清仓阈值（%）'
                    : '整体浮盈清仓阈值（%）'
                "
                :extra="
                  props.strategyType === 'drawdown'
                    ? '按整体持仓预计净清仓收益计算'
                    : undefined
                "
              >
                <InputNumber
                  v-model:value="form.takeProfitPercent"
                  class="w-full"
                  :max="200"
                  :min="0.0001"
                  :precision="4"
                  :step="0.5"
                />
              </FormItem>
            </Col>
          </Row>

          <Divider class="param-divider" orientation="left">
            每次加仓规模
          </Divider>
          <Row :gutter="16">
            <Col :xs="24" :md="12" :xl="6">
              <FormItem
                label="每次加仓方式"
                extra="固定金额与固定数量互斥，只会提交当前选择的一项"
              >
                <RadioGroup
                  v-model:value="form.addSizingMode"
                  button-style="solid"
                >
                  <RadioButton value="quantity">固定数量</RadioButton>
                  <RadioButton value="amount">固定金额</RadioButton>
                </RadioGroup>
              </FormItem>
            </Col>
            <Col
              v-if="form.addSizingMode === 'quantity'"
              :xs="24"
              :md="12"
              :xl="6"
            >
              <FormItem
                label="每次加仓数量（100 的倍数）"
                :extra="
                  props.strategyType === 'position_loss'
                    ? '基础建仓使用相同数量'
                    : undefined
                "
              >
                <InputNumber
                  v-model:value="form.quantityPerAdd"
                  class="w-full"
                  :min="100"
                  :precision="0"
                  :step="100"
                />
              </FormItem>
            </Col>
            <Col v-else :xs="24" :md="12" :xl="6">
              <FormItem
                :label="
                  props.strategyType === 'position_loss'
                    ? '基础建仓/每次加仓金额（元）'
                    : '每次加仓金额（元）'
                "
                extra="按下一交易日含滑点买入价向下换算为 100 股/份的整数倍，佣金另计"
              >
                <InputNumber
                  v-model:value="form.amountPerAdd"
                  class="w-full"
                  :min="0.01"
                  :precision="2"
                  :step="10_000"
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
                  :max="2"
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
                  :max="2"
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
                  :max="10"
                  :min="0"
                  :precision="4"
                  :step="0.01"
                />
              </FormItem>
            </Col>
          </Row>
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
                  第 3 步 · 开始回测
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
              title="执行加仓"
              suffix="次"
              :value="result.metrics.executed_add_count"
            />
          </div>
          <div class="stat-card-wrapper neutral">
            <Statistic
              title="完成清仓周期"
              suffix="轮"
              :value="result.metrics.completed_cycle_count"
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

        <Card class="strategy-panel" :bordered="false">
          <div
            class="mb-4 flex flex-col gap-2 md:flex-row md:items-center md:justify-between"
          >
            <div>
              <h2 class="m-0 text-lg font-semibold text-foreground">
                策略权益与买入持有
              </h2>
              <p class="mb-0 mt-1 text-xs text-muted-foreground">
                {{ result.start }} 至 {{ result.end }} · 日线 ·
                {{ result.bar_count }} 根 K 线
              </p>
            </div>
            <Space wrap>
              <Tag color="blue">{{ strategyLabel(result.strategy_type) }}</Tag>
              <Tag>买入持有</Tag>
              <Tag color="purple">
                当前净浮盈
                {{
                  (result.metrics.current_net_floating_return * 100).toFixed(2)
                }}%
              </Tag>
            </Space>
          </div>
          <EquityChart
            :is-dark="isDark"
            :points="result.equity_curve"
            :strategy-title="strategyLabel(result.strategy_type)"
            :trades="result.trades"
          />
          <div class="mt-3 text-xs text-muted-foreground">
            Canvas 图表由 TradingView Lightweight Charts™ 提供。
          </div>
        </Card>

        <Card class="strategy-panel" :bordered="false" title="执行摘要">
          <div class="grid grid-cols-2 gap-4 md:grid-cols-4 xl:grid-cols-6">
            <div>
              <div class="summary-label">加仓方式</div>
              <div class="summary-value">
                {{
                  result.add_sizing_mode === 'amount'
                    ? `固定金额 ¥${formatMoney(result.amount_per_add || 0)}`
                    : `固定数量 ${result.quantity_per_add || 0} 股/份`
                }}
              </div>
            </div>
            <div>
              <div class="summary-label">
                {{ addSignalLabel(result.strategy_type) }}
              </div>
              <div class="summary-value">
                {{ result.metrics.add_signal_count }} 次
              </div>
            </div>
            <div v-if="result.strategy_type === 'position_loss'">
              <div class="summary-label">基础建仓</div>
              <div class="summary-value">
                {{ result.metrics.initial_position_count }} 次
              </div>
            </div>
            <template v-if="result.strategy_type === 'drawdown'">
              <div>
                <div class="summary-label">当前价格回撤</div>
                <div class="summary-value">
                  {{
                    (result.metrics.current_price_drawdown * 100).toFixed(2)
                  }}%
                </div>
              </div>
              <div>
                <div class="summary-label">本轮回撤高点</div>
                <div class="summary-value">
                  ¥{{ formatMoney(result.metrics.drawdown_reference_price) }}
                </div>
              </div>
            </template>
            <div>
              <div class="summary-label">清仓信号</div>
              <div class="summary-value">
                {{ result.metrics.take_profit_signal_count }} 次
              </div>
            </div>
            <div>
              <div class="summary-label">持仓成本 / 均价</div>
              <div class="summary-value">
                ¥{{ formatMoney(result.metrics.position_cost) }} /
                {{ formatMoney(result.metrics.average_cost) }}
              </div>
            </div>
            <div>
              <div class="summary-label">期末现金</div>
              <div class="summary-value">
                ¥{{ formatMoney(result.metrics.ending_cash) }}
              </div>
            </div>
            <div>
              <div class="summary-label">已实现 / 未实现盈亏</div>
              <div class="summary-value">
                ¥{{ formatMoney(result.metrics.realized_pnl) }} /
                {{ formatMoney(result.metrics.unrealized_pnl) }}
              </div>
            </div>
            <div>
              <div class="summary-label">区间末待执行信号</div>
              <div class="summary-value">
                {{ pendingSignalLabel(result.pending_signal) }}
              </div>
            </div>
            <div>
              <div class="summary-label">现金不足跳过</div>
              <div class="summary-value">
                {{ result.metrics.skipped_add_count }} 次
              </div>
            </div>
            <div>
              <div class="summary-label">最大持仓</div>
              <div class="summary-value">
                {{ result.metrics.max_position }} 股/份
              </div>
            </div>
          </div>
        </Card>

        <Card class="strategy-panel" :bordered="false" title="成交明细">
          <Table
            :columns="tradeColumns"
            :data-source="result.trades"
            :pagination="{ pageSize: 20, showSizeChanger: true }"
            :row-key="
              (record: DipBuyBacktestTrade, index?: number) =>
                `${record.time}-${record.side}-${index}`
            "
            :scroll="{ x: 1450 }"
            size="small"
          >
            <template #bodyCell="{ column, record }">
              <template
                v-if="['signal_time', 'time'].includes(String(column.key))"
              >
                {{ formatDate(record[String(column.key)]) }}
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
              <template v-else-if="column.key === 'signal_rate'">
                {{ (record.signal_rate * 100).toFixed(2) }}%
              </template>
              <template
                v-else-if="
                  [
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

      <Card v-else class="strategy-panel" :bordered="false">
        <Empty
          description="按顶部步骤操作：第 1 步导入行情（默认加载近五年日线）→ 第 2 步设置参数 → 第 3 步开始回测，结果将展示在此处"
        />
      </Card>
    </div>
  </Page>
</template>

<style scoped>
.strategy-panel {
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

:global(.dark) .strategy-panel {
  box-shadow: 0 12px 36px rgb(0 0 0 / 24%);
}
</style>
