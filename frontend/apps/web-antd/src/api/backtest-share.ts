import type {
  DipBuyBacktestRequest,
  DipBuyBacktestResult,
} from './dip-buy-backtest';
import type { DrawdownBuyBacktestRequest } from './drawdown-buy-backtest';
import type { GridBacktestRequest, GridBacktestResult } from './grid-backtest';
import type { PositionLossBacktestRequest } from './position-loss-backtest';

import { baseRequestClient } from '#/api/request';

export type BacktestShareStrategy =
  | 'daily_drop'
  | 'drawdown'
  | 'grid'
  | 'position_loss';

interface BacktestShareBase {
  /** 服务端生成该不可变快照的时间。 */
  created_at: string;
  /** 快照数据协议版本，用于后续兼容演进。 */
  schema_version: number;
  /** 用于公开链接读取快照的 UUID 令牌。 */
  token: string;
}

/** 历史快照可能保留旧版固定网格参数、缺少新版模式字段，仅用于公开页面展示。 */
export interface GridBacktestShareParameters
  extends Omit<GridBacktestRequest, 'grid_mode' | 'initial_position' | 'trade_mode'> {
  grid_count?: number;
  grid_mode?: GridBacktestRequest['grid_mode'];
  initial_position?: number;
  quantity_per_grid?: number;
  trade_mode?: GridBacktestRequest['trade_mode'];
}

export interface GridBacktestShare extends BacktestShareBase {
  /** 网格快照实际执行的策略参数。 */
  parameters: GridBacktestShareParameters;
  /** 服务端冻结的完整网格回测表现。 */
  result: GridBacktestResult;
  /** 网格交易策略标识。 */
  strategy: 'grid';
}

export interface DailyDropBacktestShare extends BacktestShareBase {
  /** 跌幅加仓快照实际执行的策略参数。 */
  parameters: DipBuyBacktestRequest;
  /** 服务端冻结的完整跌幅加仓回测表现。 */
  result: DipBuyBacktestResult;
  /** 当日跌幅加仓策略标识。 */
  strategy: 'daily_drop';
}

export interface PositionLossBacktestShare extends BacktestShareBase {
  /** 持仓亏损加仓快照实际执行的策略参数。 */
  parameters: PositionLossBacktestRequest;
  /** 服务端冻结的完整持仓亏损加仓回测表现。 */
  result: DipBuyBacktestResult;
  /** 持仓亏损分档加仓策略标识。 */
  strategy: 'position_loss';
}

export interface DrawdownBuyBacktestShare extends BacktestShareBase {
  /** 回撤买入快照实际执行的策略参数。 */
  parameters: DrawdownBuyBacktestRequest;
  /** 服务端冻结的完整回撤买入回测表现。 */
  result: DipBuyBacktestResult;
  /** 回撤档位买入策略标识。 */
  strategy: 'drawdown';
}

export type PublicBacktestShare =
  | DailyDropBacktestShare
  | DrawdownBuyBacktestShare
  | GridBacktestShare
  | PositionLossBacktestShare;

export interface BacktestShareCreated extends BacktestShareBase {
  /** 已创建快照的策略类型。 */
  strategy: BacktestShareStrategy;
}

/**
 * 公开落地页使用不附带登录重试的基础客户端，确保匿名读取不会跳转登录。
 */
export function getPublicBacktestShareApi(token: string) {
  return baseRequestClient.get<PublicBacktestShare>(
    `/public/backtest-shares/${encodeURIComponent(token)}/`,
  );
}
