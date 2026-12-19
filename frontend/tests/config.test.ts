import { render, screen, fireEvent } from '@testing-library/react';
import { createElement } from 'react';
import { describe, expect, it, vi } from 'vitest';
import { ApiError } from '@/lib/api';
import { loadConfig } from '@/lib/config';
import ServiceDown from '@/components/ServiceDown';

const json = (body: unknown, ok = true) => ({ ok, status: ok ? 200 : 500, json: async () => body }) as Response;

const publicConfig = {
  brand: { name: 'LipiParse' },
  googleClientId: 'gid',
  documentTypes: ['bank_statement'],
  limits: { maxPages: 3, maxFileMb: 10 },
  screens: ['upload'],
};

describe('loadConfig', () => {
  it('merges static and public config', async () => {
    const fetchFn = vi.fn(async (url: string) =>
      url.endsWith('/config.json') ? json({ apiBase: 'http://api.test' }) : json(publicConfig),
    );
    const cfg = await loadConfig('', fetchFn as unknown as typeof fetch);
    expect(cfg.apiBase).toBe('http://api.test');
    expect(cfg.brand.name).toBe('LipiParse');
    expect(cfg.limits.maxFileMb).toBe(10);
    expect(fetchFn).toHaveBeenCalledWith('http://api.test/public-config');
  });

  it('requests config.json under the base path', async () => {
    const urls: string[] = [];
    const fetchFn = async (url: string) => {
      urls.push(url);
      return url.endsWith('/config.json') ? json({ apiBase: 'http://api.test' }) : json(publicConfig);
    };
    await loadConfig('/LipiParse', fetchFn as unknown as typeof fetch);
    expect(urls[0]).toBe('/LipiParse/config.json');
  });

  it('throws service_unreachable when API fails', async () => {
    const fetchFn = async (url: string) => {
      if (url.endsWith('/config.json')) return json({ apiBase: 'http://api.test' });
      throw new TypeError('Failed to fetch');
    };
    await expect(loadConfig('', fetchFn as unknown as typeof fetch)).rejects.toMatchObject({
      code: 'service_unreachable',
    });
    await expect(loadConfig('', fetchFn as unknown as typeof fetch)).rejects.toBeInstanceOf(ApiError);
  });
});

describe('ServiceDown', () => {
  it('renders a Retry button when config fails', () => {
    const onRetry = vi.fn();
    render(createElement(ServiceDown, { onRetry }));
    fireEvent.click(screen.getByRole('button', { name: 'Retry' }));
    expect(onRetry).toHaveBeenCalledOnce();
  });
});
