import { defineConfig } from 'vitest/config';
import react from '@vitejs/plugin-react';
import tailwindcss from '@tailwindcss/vite';
import { readFileSync } from 'node:fs';
import { VitePWA } from 'vite-plugin-pwa';

const pkg = JSON.parse(readFileSync(new URL('./package.json', import.meta.url), 'utf8')) as { version: string };

export default defineConfig({
  define: { __APP_VERSION__: JSON.stringify(pkg.version) },
  // The guide lives in ../docs so the repo has one copy, shown both in GitHub and in the app.
  server: { fs: { allow: ['..'] } },
  plugins: [
    react(),
    tailwindcss(),
    VitePWA({
      // 'prompt': never reload mid-session; the UpdateBanner asks the user.
      registerType: 'prompt',
      includeAssets: ['icons/apple-touch-icon.png'],
      manifest: {
        name: 'Pocket Home',
        short_name: 'PocketHome',
        description: 'A tiny home for two, in your pocket.',
        start_url: '/',
        scope: '/',
        display: 'standalone',
        theme_color: '#2A2145',
        background_color: '#2A2145',
        icons: [
          { src: 'icons/icon-192.png', sizes: '192x192', type: 'image/png' },
          { src: 'icons/icon-512.png', sizes: '512x512', type: 'image/png' },
          { src: 'icons/maskable-512.png', sizes: '512x512', type: 'image/png', purpose: 'maskable' },
        ],
      },
      workbox: {
        globPatterns: ['**/*.{js,css,html,png,svg,woff2}'],
        // Push + notification-click handlers (public/push-sw.js).
        importScripts: ['push-sw.js'],
        // Never cache Supabase / API calls.
        navigateFallbackDenylist: [/^\/v1\//],
      },
    }),
  ],
  test: { environment: 'jsdom', include: ['tests/**/*.test.ts', 'src/**/*.test.ts'] },
});
