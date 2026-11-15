import { defineConfig, devices } from '@playwright/test';
import { readFileSync } from 'node:fs';
import { chromiumTestLaunchOptions } from './scripts/chromium-test-options';

// The canary journeys run first (--set=canary) and everything else after (--set=rest); no set runs it all.
const canary = (
  JSON.parse(readFileSync(new URL('./e2e/canary.json', import.meta.url), 'utf8')) as {
    files: string[];
  }
).files.map((file) => `**/${file}`);
const selection = process.env.POCKET_E2E_SET;

export default defineConfig({
  testDir: 'e2e',
  ...(selection === 'canary' ? { testMatch: canary } : {}),
  ...(selection === 'rest' ? { testIgnore: canary } : {}),
  timeout: 90_000,
  expect: { timeout: 15_000 },
  fullyParallel: false,
  workers: 1,
  retries: 0,
  forbidOnly: Boolean(process.env.CI),
  outputDir: 'test-results/browser',
  reporter: [
    ['list'],
    ['html', { open: 'never' }],
    ['junit', { outputFile: 'test-results/browser.xml' }],
    ['json', { outputFile: 'test-results/browser.json' }],
  ],
  use: {
    baseURL: process.env.POCKET_E2E_APP_URL,
    actionTimeout: 15_000,
    navigationTimeout: 30_000,
    trace: 'retain-on-failure',
    screenshot: 'only-on-failure',
    serviceWorkers: 'allow',
  },
  projects: [
    {
      name: 'chromium',
      use: {
        browserName: 'chromium',
        viewport: { width: 390, height: 760 },
        launchOptions: chromiumTestLaunchOptions(),
      },
    },
    { name: 'webkit', use: { ...devices['iPhone 13'] } },
  ],
});
