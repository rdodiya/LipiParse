import { defineConfig } from '@playwright/test';

// End-to-end tests run against the built static site (the files that get deployed) and the mock core.
// Build first with the same base path: `NEXT_PUBLIC_BASE_PATH=/LipiParse npm run build`.
// Local browser: Playwright's Chromium is installed with `npx playwright install chromium`; without it, use Edge:
// `PW_CHANNEL=msedge npm run e2e`.
const BASE = process.env.NEXT_PUBLIC_BASE_PATH ?? '/LipiParse';
// The port the built site is served on. PW_PORT moves it when 3000 is taken; the mock core allows CORS from the same origin.
const PORT = process.env.PW_PORT ?? '3000';

export default defineConfig({
  testDir: 'e2e',
  // One mock core holds all state, so the specs share it one at a time (each uses its own file names).
  workers: 1,
  retries: process.env.CI ? 1 : 0,
  reporter: process.env.CI ? [['list'], ['html', { open: 'never' }]] : 'list',
  timeout: 30_000,
  use: {
    baseURL: `http://localhost:${PORT}${BASE}/`,
    channel: process.env.PW_CHANNEL || undefined,
    trace: 'retain-on-failure',
  },
  // The mock only allows CORS from the site origin, and public/config.json points at http://localhost:8000.
  webServer: [
    {
      command: `node mock-core/server.mjs --port 8000 --origin http://localhost:${PORT}`,
      url: 'http://localhost:8000/public-config',
      reuseExistingServer: false,
    },
    {
      command: `node scripts/serve-out.mjs --port ${PORT} --base "${BASE}"`,
      url: `http://localhost:${PORT}${BASE}/`,
      reuseExistingServer: false,
    },
  ],
});
