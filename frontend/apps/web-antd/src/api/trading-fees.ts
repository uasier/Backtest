import { requestClient } from '#/api/request';

export interface TradingFeeValues {
  commission_rate: number;
  min_commission: number;
  slippage_rate: number;
  stamp_duty_rate: number;
}

export interface TradingFeeConfig extends TradingFeeValues {
  is_customized: boolean;
  updated_at: null | string;
}

export type TradingFeeConfigUpdate = TradingFeeValues;

export function getMyTradingFeesApi() {
  return requestClient.get<TradingFeeConfig>('/trading-fees/me/');
}

export function updateMyTradingFeesApi(payload: TradingFeeConfigUpdate) {
  return requestClient.put<TradingFeeConfig>('/trading-fees/me/', payload);
}
