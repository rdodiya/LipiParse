import { describe, expect, it } from 'vitest';
import { buildCsp } from '@/lib/csp';

const directive = (csp: string, name: string) => csp.split(';').map((d) => d.trim()).find((d) => d.startsWith(`${name} `)) ?? '';

describe('buildCsp', () => {
  const csp = buildCsp({ apiOrigin: 'https://api.example.org', dev: false });

  it('lets the page talk to itself, the API origin, Google sign-in, and Cloudflare Web Analytics, and nothing else', () => {
    expect(directive(csp, 'default-src')).toBe("default-src 'self'");
    expect(directive(csp, 'connect-src')).toBe("connect-src 'self' https://api.example.org https://accounts.google.com/gsi/ https://cloudflareinsights.com");
    expect(directive(csp, 'script-src')).toContain('https://accounts.google.com/gsi/client');
    expect(directive(csp, 'script-src')).toContain('https://static.cloudflareinsights.com/beacon.min.js');
    expect(directive(csp, 'frame-src')).toContain('https://accounts.google.com/gsi/');
  });

  it('allows what the preview needs: blob frames for PDFs, blob and data images', () => {
    expect(directive(csp, 'frame-src')).toContain('blob:');
    expect(directive(csp, 'img-src')).toContain('blob:');
    expect(directive(csp, 'img-src')).toContain('data:');
  });

  it('loads fonts from the site itself, never from Google Fonts', () => {
    expect(directive(csp, 'font-src')).toBe("font-src 'self'");
    expect(csp).not.toMatch(/fonts\.g(oogleapis|static)\.com/);
  });

  it("needs 'unsafe-inline' for scripts (static export cannot use nonces) but never 'unsafe-eval' in production", () => {
    expect(directive(csp, 'script-src')).toContain("'unsafe-inline'");
    expect(csp).not.toContain('unsafe-eval');
  });

  it('closes plugins, base-uri and form targets', () => {
    expect(csp).toContain("base-uri 'self'");
    expect(csp).toContain("form-action 'self'");
    expect(directive(csp, 'object-src')).not.toContain('http');
  });

  it('does not use directives a meta tag ignores', () => {
    expect(csp).not.toContain('frame-ancestors');
    expect(csp).not.toContain('report-uri');
  });

  it('adds eval and websockets only in dev, for Next hot reload', () => {
    const dev = buildCsp({ apiOrigin: 'http://localhost:8000', dev: true });
    expect(directive(dev, 'script-src')).toContain("'unsafe-eval'");
    expect(directive(dev, 'connect-src')).toContain('ws://localhost:*');
  });

  it('reduces the API value to its origin, and rejects one that is not a URL', () => {
    expect(buildCsp({ apiOrigin: 'https://api.example.org/v1/', dev: false })).toContain('https://api.example.org ');
    expect(() => buildCsp({ apiOrigin: 'api.example.org', dev: false })).toThrow(/NEXT_PUBLIC_API_ORIGIN/);
    expect(() => buildCsp({ apiOrigin: "https://a.org; script-src *", dev: false })).toThrow(/NEXT_PUBLIC_API_ORIGIN/);
  });
});
