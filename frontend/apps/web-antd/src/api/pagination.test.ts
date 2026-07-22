import { describe, expect, it, vi } from 'vitest';

import { collectPaginatedResults } from './pagination';

describe('api/pagination', () => {
  it('按 next 指针持续拉取并合并结果', async () => {
    const fetchPage = vi
      .fn()
      .mockResolvedValueOnce({
        count: 3,
        next: '/api/resource/?page=2',
        previous: null,
        results: [{ id: 1 }, { id: 2 }],
      })
      .mockResolvedValueOnce({
        count: 3,
        next: null,
        previous: '/api/resource/?page=1',
        results: [{ id: 3 }],
      });

    const rows = await collectPaginatedResults(fetchPage);

    expect(fetchPage).toHaveBeenNthCalledWith(1, 1);
    expect(fetchPage).toHaveBeenNthCalledWith(2, 2);
    expect(rows).toEqual([{ id: 1 }, { id: 2 }, { id: 3 }]);
  });

  it('response.results 缺失时按空数组处理，避免运行时异常', async () => {
    const fetchPage = vi.fn().mockResolvedValueOnce({
      count: 0,
      next: null,
      previous: null,
    });

    const rows = await collectPaginatedResults(fetchPage as any);

    expect(fetchPage).toHaveBeenCalledTimes(1);
    expect(rows).toEqual([]);
  });

  it('提供并发数时根据 count 并发拉取后续页面并保持顺序', async () => {
    const fetchPage = vi
      .fn()
      .mockResolvedValueOnce({
        count: 5,
        next: '/api/resource/?page=2',
        previous: null,
        results: [{ id: 1 }, { id: 2 }],
      })
      .mockResolvedValueOnce({
        count: 5,
        next: '/api/resource/?page=3',
        previous: '/api/resource/?page=1',
        results: [{ id: 3 }, { id: 4 }],
      })
      .mockResolvedValueOnce({
        count: 5,
        next: null,
        previous: '/api/resource/?page=2',
        results: [{ id: 5 }],
      });

    const rows = await collectPaginatedResults(fetchPage, { concurrency: 2 });

    expect(fetchPage).toHaveBeenNthCalledWith(1, 1);
    expect(fetchPage).toHaveBeenNthCalledWith(2, 2);
    expect(fetchPage).toHaveBeenNthCalledWith(3, 3);
    expect(rows).toEqual([
      { id: 1 },
      { id: 2 },
      { id: 3 },
      { id: 4 },
      { id: 5 },
    ]);
  });
});
