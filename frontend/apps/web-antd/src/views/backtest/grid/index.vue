<script setup lang="ts">
import type {
  GridBacktestCoverage,
  GridBacktestRequest,
  GridBacktestResult,
  GridBacktestTrade,
  KlineInterval,
  MarketDataExtraction,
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
  Empty,
  Form,
  FormItem,
  Input,
  InputNumber,
  message,
  Row,
  Select,
  Space,
  Statistic,
  Table,
  Tag,
} from 'ant-design-vue';

import {
  createGridBacktestShareApi,
  getGridBacktestCoverageApi,
  getGridBacktestMarketDataStatusApi,
  prepareGridBacktestMarketDataApi,
  runGridBacktestApi,
} from '#/api';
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
  commissionPercent: number;
  end: string;
  gridCount: number;
  initialCash: number;
  interval: 'auto' | KlineInterval;
  lowerPrice: number;
  minCommission: number;
  quantityPerGrid: number;
  slippagePercent: number;
  stampDutyPercent: number;
  start: string;
  symbol: string;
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
  commissionPercent: 0.03,
  end: '',
  gridCount: 10,
  initialCash: 100_000,
  interval: 'auto',
  lowerPrice: 0,
  minCommission: 5,
  quantityPerGrid: 100,
  slippagePercent: 0,
  stampDutyPercent: 0.05,
  start: '',
  symbol: '',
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
  { dataIndex: 'grid_level', key: 'grid_level', title: '网格价', width: 110 },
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

const symbolValid = computed(() => /^\d{6}$/.test(form.symbol.trim()));
const coverageMatches = computed(
  () => coverage.value?.symbol === form.symbol.trim(),
);
const extractionMatches = computed(
  () => extraction.value?.symbol === form.symbol.trim(),
);

function applyCoverageDefaults(data: GridBacktestCoverage) {
  form.start = data.suggested_start;
  form.end = data.suggested_end;
  form.interval = 'auto';
  form.lowerPrice = data.defaults.lower_price;
  form.upperPrice = data.defaults.upper_price;
  form.gridCount = data.defaults.grid_count;
  form.quantityPerGrid = data.defaults.quantity_per_grid;
  form.initialCash = data.defaults.initial_cash;
  applyTradingFees(data.defaults);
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
    const prepared = await prepareBacktestMarketData(
      {
        prepare: prepareGridBacktestMarketDataApi,
        status: getGridBacktestMarketDataStatusApi,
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
    const data = await getGridBacktestCoverageApi(symbol);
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
  if (!(form.lowerPrice > 0 && form.upperPrice > form.lowerPrice))
    return '网格上界必须大于正数下界';
  if (!(form.initialCash > 0)) return '初始资金必须大于 0';
  if (form.quantityPerGrid < 100 || form.quantityPerGrid % 100)
    return '每格数量必须是 100 的正整数倍';
  return '';
}

function requestPayload(): GridBacktestRequest {
  return {
    end: form.end,
    grid_count: form.gridCount,
    initial_cash: form.initialCash,
    interval: form.interval,
    lower_price: form.lowerPrice,
    quantity_per_grid: form.quantityPerGrid,
    start: form.start,
    symbol: form.symbol,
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
  if (trade.reason === 'initial_position') return '初始建仓';
  return trade.reason === 'grid_buy' ? '网格买入' : '网格卖出';
}

function formatTradeNumber(trade: Record<string, any>, key: unknown) {
  return formatMoney(Number(trade[String(key)] ?? 0));
}

function returnColor(value: number) {
  if (value > 0) return '#16a34a';
  if (value < 0) return '#dc2626';
  return undefined;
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
              <div class="backtest-icon">网</div>
              <h1 class="m-0 text-2xl font-bold text-foreground">网格回测</h1>
            </div>
          </div>
          <div class="flex w-full max-w-xl gap-2">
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
              @click="loadCoverage"
            >
              导入/更新并加载
            </Button>
          </div>
        </div>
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

      <Card class="backtest-panel" :bordered="false" title="策略参数">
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
              <FormItem label="K 线周期">
                <Select
                  v-model:value="form.interval"
                  :options="intervalOptions"
                />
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
            <Col :xs="24" :md="12" :xl="6">
              <FormItem label="网格下界">
                <InputNumber
                  v-model:value="form.lowerPrice"
                  class="w-full"
                  :min="0.0001"
                  :precision="4"
                />
              </FormItem>
            </Col>
            <Col :xs="24" :md="12" :xl="6">
              <FormItem label="网格上界">
                <InputNumber
                  v-model:value="form.upperPrice"
                  class="w-full"
                  :min="0.0001"
                  :precision="4"
                />
              </FormItem>
            </Col>
            <Col :xs="24" :md="12" :xl="6">
              <FormItem label="网格数量">
                <InputNumber
                  v-model:value="form.gridCount"
                  class="w-full"
                  :max="50"
                  :min="2"
                  :precision="0"
                />
              </FormItem>
            </Col>
            <Col :xs="24" :md="12" :xl="6">
              <FormItem label="每格数量（100 的倍数）">
                <InputNumber
                  v-model:value="form.quantityPerGrid"
                  class="w-full"
                  :min="100"
                  :precision="0"
                  :step="100"
                />
              </FormItem>
            </Col>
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
          <div class="flex flex-wrap items-center justify-between gap-3">
            <span class="text-xs text-muted-foreground">
              交易费用由“交易费用设置”统一维护，执行时后端按当前账号重新读取。
            </span>
            <Space wrap>
              <BacktestShareButton
                :create-share="createShare"
                :disabled="shareDisabled"
              />
              <Button
                v-if="canRun"
                type="primary"
                :disabled="!coverageMatches"
                :loading="running"
                @click="runBacktest"
              >
                开始回测
              </Button>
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
        <div class="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
          <Card class="backtest-panel" :bordered="false">
            <Statistic
              title="策略总收益"
              :precision="2"
              suffix="%"
              :value="result.metrics.total_return * 100"
              :value-style="{ color: returnColor(result.metrics.total_return) }"
            />
          </Card>
          <Card class="backtest-panel" :bordered="false">
            <Statistic
              title="资金周转值"
              :precision="2"
              prefix="¥"
              :value="result.metrics.capital_turnover_value"
            />
          </Card>
          <Card class="backtest-panel" :bordered="false">
            <Statistic
              title="资金收益率"
              :precision="2"
              suffix="%"
              :value="result.metrics.capital_return * 100"
              :value-style="{
                color: returnColor(result.metrics.capital_return),
              }"
            />
          </Card>
          <Card class="backtest-panel" :bordered="false">
            <Statistic
              title="年化收益"
              :precision="2"
              suffix="%"
              :value="result.metrics.annualized_return * 100"
              :value-style="{
                color: returnColor(result.metrics.annualized_return),
              }"
            />
          </Card>
          <Card class="backtest-panel" :bordered="false">
            <Statistic
              title="最大回撤"
              :precision="2"
              suffix="%"
              :value="result.metrics.max_drawdown * 100"
              :value-style="{ color: '#dc2626' }"
            />
          </Card>
          <Card class="backtest-panel" :bordered="false">
            <Statistic
              title="相对买入持有"
              :precision="2"
              suffix="%"
              :value="result.metrics.excess_return * 100"
              :value-style="{
                color: returnColor(result.metrics.excess_return),
              }"
            />
          </Card>
          <Card class="backtest-panel" :bordered="false">
            <Statistic
              title="期末资产"
              :precision="2"
              prefix="¥"
              :value="result.metrics.final_value"
            />
          </Card>
          <Card class="backtest-panel" :bordered="false">
            <Statistic
              title="网格成交"
              suffix="笔"
              :value="result.metrics.grid_trade_count"
            />
          </Card>
          <Card class="backtest-panel" :bordered="false">
            <Statistic
              title="总费用"
              :precision="2"
              prefix="¥"
              :value="result.metrics.total_fees"
            />
          </Card>
          <Card class="backtest-panel" :bordered="false">
            <Statistic
              title="期末持仓"
              suffix="股/份"
              :value="result.metrics.ending_position"
            />
          </Card>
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
                策略权益与买入持有
              </h2>
              <p class="mb-0 mt-1 text-xs text-muted-foreground">
                {{ result.start }} 至 {{ result.end }} ·
                {{ KLINE_INTERVAL_LABELS[result.interval] }} ·
                {{ result.bar_count }} 根 K 线
              </p>
            </div>
            <Space wrap>
              <Tag color="blue">网格策略</Tag>
              <Tag>买入持有</Tag>
              <Tag color="purple">步长 {{ result.metrics.grid_step }}</Tag>
            </Space>
          </div>
          <EquityChart
            :is-dark="isDark"
            :points="result.equity_curve"
            strategy-title="网格策略"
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
          </div>
          <div class="mt-4 flex flex-wrap gap-2">
            <Tag v-for="level in result.grid_levels" :key="level">
              {{ level }}
            </Tag>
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
                <Tag :color="record.side === 'buy' ? 'green' : 'red'">
                  {{ record.side === 'buy' ? '买入' : '卖出' }}
                </Tag>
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
        <Empty description="先导入或更新行情并加载 K 线，再调整参数开始回测" />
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

.backtest-icon {
  display: flex;
  align-items: center;
  justify-content: center;
  width: 42px;
  height: 42px;
  font-weight: 700;
  color: #fff;
  background: linear-gradient(145deg, #2563eb, #7c3aed);
  border-radius: 12px;
  box-shadow: 0 8px 22px rgb(79 70 229 / 24%);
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
