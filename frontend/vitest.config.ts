import react from '@vitejs/plugin-react';
import { fileURLToPath } from 'node:url';
import { defineConfig } from 'vitest/config';

export default defineConfig({
  // Unit tests must not load a developer's .env.local or the PWA/build plugins.
  envDir: false,
  plugins: [react()],
  define: { __APP_VERSION__: JSON.stringify('test') },
  server: {
    fs: {
      // Settings imports the actual guide; keep access confined to frontend and docs.
      allow: [
        fileURLToPath(new URL('.', import.meta.url)),
        fileURLToPath(new URL('../docs', import.meta.url)),
      ],
    },
  },
  test: {
    sequence: { hooks: 'stack' },
    clearMocks: true,
    mockReset: true,
    restoreMocks: true,
    unstubEnvs: true,
    unstubGlobals: true,
    allowOnly: !process.env.CI,
    setupFiles: ['./tests/setup/common.ts'],
    env: {
      TZ: 'UTC',
      VITE_SUPABASE_URL: 'http://127.0.0.1:54321',
      VITE_SUPABASE_ANON_KEY: 'test-anon-key',
      VITE_ROOM_TIMEZONE: 'Asia/Singapore',
      VITE_API_BASE_URL: 'http://127.0.0.1:8000',
      VITE_VAPID_PUBLIC_KEY: '',
    },
    coverage: {
      provider: 'v8',
      include: ['src/**/*.{ts,tsx}'],
      exclude: ['src/**/*.d.ts', 'src/**/*.test.{ts,tsx}'],
      reporter: ['text', 'json-summary', 'lcov', 'html'],
      reportsDirectory: './coverage',
    },
    projects: [
      {
        extends: true,
        test: {
          name: 'unit',
          environment: 'node',
          include: ['tests/**/*.test.ts', 'src/**/*.test.ts'],
          exclude: ['**/*.dom.test.ts'],
        },
      },
      {
        extends: true,
        test: {
          name: 'dom',
          environment: 'jsdom',
          include: [
            'tests/**/*.dom.test.ts',
            'src/**/*.dom.test.ts',
            'tests/**/*.test.tsx',
            'src/**/*.test.tsx',
          ],
          setupFiles: ['./tests/setup/common.ts', './tests/setup/dom.ts'],
        },
      },
    ],
  },
});
