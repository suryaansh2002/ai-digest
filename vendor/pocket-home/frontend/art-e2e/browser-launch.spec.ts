import { chromium, expect, test, type LaunchOptions } from '@playwright/test';
import { chromiumTestLaunchOptions } from '../scripts/chromium-test-options';

async function commandLine(options: LaunchOptions): Promise<string[]> {
  const browser = await chromium.launch({
    headless: true,
    // Explicitly override inherited project options for the baseline launch.
    ignoreDefaultArgs: false,
    ...options,
    // CDP exposes the effective command line only with this diagnostic switch.
    args: ['--enable-automation', ...(options.args ?? [])],
  });
  try {
    const session = await browser.newBrowserCDPSession();
    return (await session.send('Browser.getBrowserCommandLine')).arguments;
  } finally {
    await browser.close();
  }
}

test('Windows socket mitigation preserves every other Chromium launch default', async ({
  browserName,
}, testInfo) => {
  if (browserName !== 'chromium') {
    expect(testInfo.project.use.launchOptions).toBeUndefined();
    return;
  }
  expect(testInfo.project.use.launchOptions).toEqual(chromiumTestLaunchOptions());
  expect(chromiumTestLaunchOptions('linux')).toEqual({});
  expect(chromiumTestLaunchOptions('darwin')).toEqual({});

  // Sequential independent launches, including on non-Windows hosts, detect drift
  // in the copied defaults when Playwright is upgraded. No app/server requests.
  const baseline = await commandLine({});
  const mitigated = await commandLine(chromiumTestLaunchOptions('win32'));
  const switches = (args: string[]) => args.filter((arg) => arg.startsWith('--disable-features='));
  expect(switches(baseline)).toHaveLength(1);
  expect(switches(mitigated)).toHaveLength(1);
  const features = (arg: string) => arg.slice('--disable-features='.length).split(',').sort();
  expect(features(switches(mitigated)[0])).toEqual(
    [...features(switches(baseline)[0]), 'TcpPortRandomizationWin'].sort(),
  );
  const otherArgs = (args: string[]) =>
    args.filter(
      (arg) => !arg.startsWith('--disable-features=') && !arg.startsWith('--user-data-dir='),
    );
  expect(otherArgs(mitigated)).toEqual(otherArgs(baseline));
});
