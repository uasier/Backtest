/** DRF 标准分页结构。 */
export interface Paginated<T> {
  count: number;
  next: null | string;
  previous: null | string;
  results: T[];
}

/** 列表分页查询参数公共部分。 */
export interface PageQuery {
  page?: number;
  page_size?: number;
  q?: string;
}
