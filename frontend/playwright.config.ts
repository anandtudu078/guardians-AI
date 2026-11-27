import { defineConfig, devices } from '@playwright/test';

/**
 * Browser-level end-to-end coverage for the public surface.
 *
 * The control room is gated by Supabase Auth, so these tests cover the pages a
 * signed-out visitor can actually reach: the landing page, the payload sandbox,
 * and the operator sign-in screen. They run against a real `next start` build.
 */
export default defineConfig({
  testDir: './e2e',
  timeout: 30_000,
  fullyParallel: true,
  forbidOnly: !!process.env.CI,
  retries: process.env.CI ? 1 : 0,
  reporter: process.env.CI ? [['list'], ['html', { open: 'never' }]] : 'list',
  use: {
    baseURL: 'http://127.0.0.1:3100',
    trace: 'on-first-retry',
  },
  projects: [{ name: 'chromium', use: { ...devices['Desktop Chrome'] } }],
  webServer: {
    command: 'npm run start -- -p 3100',
    url: 'http://127.0.0.1:3100/welcome',
    reuseExistingServer: !process.env.CI,
    timeout: 120_000,
  },
});
