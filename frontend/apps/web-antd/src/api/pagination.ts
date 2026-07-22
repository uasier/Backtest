import type { Paginated } from './types';

export interface CollectPaginatedOptions {
  concurrency?: number;
}

function normalizedConcurrency(value: number | undefined): number {
  if (typeof value !== 'number' || !Number.isFinite(value) || value < 2)
    return 1;
  return Math.floor(value);
}

function totalPagesFromResponse<T>(response: Paginated<T>): number {
  const pageSize = response.results?.length || 0;
  const total = Number(response.count || 0);
  if (pageSize <= 0 || total <= pageSize) return 1;
  return Math.ceil(total / pageSize);
}

export async function collectPaginatedResults<T>(
  fetchPage: (page: number) => Promise<Paginated<T>>,
  options: CollectPaginatedOptions = {},
): Promise<T[]> {
  const firstResponse = await fetchPage(1);
  const results: T[] = [...(firstResponse.results || [])];
  if (!firstResponse.next) return results;

  const concurrency = normalizedConcurrency(options.concurrency);
  if (concurrency <= 1) {
    let page = 2;
    while (true) {
      const response = await fetchPage(page);
      results.push(...(response.results || []));
      if (!response.next) break;
      page += 1;
    }
    return results;
  }

  const totalPages = totalPagesFromResponse(firstResponse);
  if (totalPages <= 1) {
    let page = 2;
    while (true) {
      const response = await fetchPage(page);
      results.push(...(response.results || []));
      if (!response.next) break;
      page += 1;
    }
    return results;
  }

  const pages = Array.from(
    { length: totalPages - 1 },
    (_value, index) => index + 2,
  );
  for (let start = 0; start < pages.length; start += concurrency) {
    const chunk = pages.slice(start, start + concurrency);
    const responses = await Promise.all(chunk.map((page) => fetchPage(page)));
    for (const response of responses) results.push(...(response.results || []));
  }
  return results;
}
