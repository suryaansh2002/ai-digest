import type { LaunchOptions } from '@playwright/test';

// Playwright 1.64.1 defaults. Remove this backport when adopting upstream #43605.
// Keep one additive switch: a second --disable-features argument can replace defaults.
const disabledFeatures = [
  'AvoidUnnecessaryBeforeUnloadCheckSync',
  'DestroyProfileOnBrowserClose',
  'DialMediaRouteProvider',
  'GlobalMediaControls',
  'HttpsUpgrades',
  'LensOverlay',
  'MediaRouter',
  'PaintHolding',
  'ThirdPartyStoragePartitioning',
  'BlockOriginHeaderModificationOnRedirect',
  'AvoidCorsURLLoaderRestartOnRedirect',
  'Translate',
  'AutoDeElevate',
  'OptimizationHints',
  'NetworkTimeServiceQuerying',
  'AimEnabled',
  'msForceBrowserSignIn',
  'msEdgeUpdateLaunchServicesPreferredVersion',
];

/** Only disposable Windows Chromium launches use the upstream socket mitigation. */
export function chromiumTestLaunchOptions(
  platform: NodeJS.Platform = process.platform,
): LaunchOptions {
  if (platform !== 'win32') return {};
  return {
    ignoreDefaultArgs: [`--disable-features=${disabledFeatures.join(',')}`],
    args: [`--disable-features=${[...disabledFeatures, 'TcpPortRandomizationWin'].join(',')}`],
  };
}
