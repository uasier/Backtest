/** 服务端分页当前页与每页条数。 */
export interface ServerPaginationState {
  /** 当前页码，从 1 开始。 */
  current: number;
  /** 每页请求的记录条数。 */
  pageSize: number;
}

function positiveInteger(value: number, fallback: number): number {
  return Number.isFinite(value) && value > 0 ? Math.floor(value) : fallback;
}

/**
 * 把分页控件事件转换为稳定的服务端查询状态。
 * 修改每页条数时必须回到第一页，避免沿用旧页码请求不存在的数据页。
 */
export function resolveServerPaginationChange(
  state: ServerPaginationState,
  requestedPage: number,
  requestedPageSize: number,
): ServerPaginationState {
  const pageSize = positiveInteger(requestedPageSize, state.pageSize);
  const pageSizeChanged = pageSize !== state.pageSize;
  return {
    current: pageSizeChanged
      ? 1
      : positiveInteger(requestedPage, state.current),
    pageSize,
  };
}
