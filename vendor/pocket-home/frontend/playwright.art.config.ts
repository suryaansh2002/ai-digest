import { defineConfig, devices } from '@playwright/test';
import { chromiumTestLaunchOptions } from './scripts/chromium-test-options';

export default defineConfig({
  testDir: './art-e2e',
  outputDir: 'test-results/art-browser',
  fullyParallel: false,
  workers: 1,
  forbidOnly: Boolean(process.env.CI),
  retries: 0,
  reporter: 'list',
  use: { baseURL: 'http://127.0.0.1:4179', trace: 'retain-on-failure' },
  webServer: {
    command: 'vite --config vite.art.config.ts --host 127.0.0.1 --port 4179 --strictPort',
    url: 'http://127.0.0.1:4179/art-e2e/',
    reuseExistingServer: false,
    timeout: 30_000,
  },
  projects: [
    {
      name: 'chromium',
      use: { ...devices['Desktop Chrome'], launchOptions: chromiumTestLaunchOptions() },
    },
    { name: 'webkit', use: { ...devices['Desktop Safari'] } },
  ],
});
