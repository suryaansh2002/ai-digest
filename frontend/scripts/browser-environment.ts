export type BrowserEnvironment = {
  project: string;
  appURL: string;
  productionURL: string;
  controlURL: string;
  controlToken: string;
  supabaseURL: string;
};

export function browserEnvironment(env: NodeJS.ProcessEnv): BrowserEnvironment {
  if (!/^pocket-test-[0-9a-f]{12}$/.test(env.POCKET_E2E_PROJECT ?? ''))
    throw new Error('Run npm run e2e to create an owned disposable browser environment.');
  const endpoint = (name: string) => {
    const url = new URL(env[name] ?? 'invalid');
    if (
      url.protocol !== 'http:' ||
      url.hostname !== '127.0.0.1' ||
      !url.port ||
      url.pathname !== '/' ||
      url.username ||
      url.password ||
      url.search ||
      url.hash
    )
      throw new Error(`Browser tests refuse an unowned/non-loopback ${name}`);
    return url.origin;
  };
  const appURL = endpoint('POCKET_E2E_APP_URL');
  const productionURL = endpoint('POCKET_E2E_PRODUCTION_URL');
  const controlURL = endpoint('POCKET_E2E_CONTROL_URL');
  const supabaseURL = endpoint('VITE_SUPABASE_URL');
  if (new Set([appURL, productionURL, controlURL, supabaseURL]).size !== 4)
    throw new Error('Browser services must have independent owned endpoints');
  const controlToken = env.POCKET_E2E_CONTROL_TOKEN ?? '';
  if (controlToken.length < 32) throw new Error('Missing ephemeral fixture authorization');
  return {
    project: env.POCKET_E2E_PROJECT!,
    appURL,
    productionURL,
    controlURL,
    supabaseURL,
    controlToken,
  };
}
