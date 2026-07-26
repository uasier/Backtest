type TableSortOrder = 'ascend' | 'descend' | null | undefined;

export function compareNumber(left: number, right: number) {
  return left - right;
}

export function compareBoolean(left: boolean, right: boolean) {
  return Number(left) - Number(right);
}

export function compareNullableNumber(
  left: null | number,
  right: null | number,
  sortOrder: TableSortOrder,
) {
  if (left === null && right === null) return 0;
  if (left === null) return sortOrder === 'descend' ? -1 : 1;
  if (right === null) return sortOrder === 'descend' ? 1 : -1;
  return compareNumber(left, right);
}
