import { defineConfig, devices } from '@playwright/test';
import { chromiumTestLaunchOptions } from './scripts/chromium-test-options';

export default defineConfig({
  testDir: './audio-e2e',
  outputDir: 'test-results/audio-browser',
  fullyParallel: false,
  workers: 1,
  forbidOnly: Boolean(process.env.CI),
  retries: 0,
  reporter: [['list'], ['json', { outputFile: 'test-results/audio-report.json' }]],
  use: { baseURL: 'http://127.0.0.1:4181', trace: 'retain-on-failure' },
  webServer: {
    command: 'vite --config vite.audio.config.ts --host 127.0.0.1 --port 4181 --strictPort',
    url: 'http://127.0.0.1:4181/audio-e2e/',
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
