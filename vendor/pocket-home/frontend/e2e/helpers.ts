import {
  test as base,
  expect,
  type Browser,
  type BrowserContext,
  type Page,
  type WebSocketRoute,
} from '@playwright/test';
import type { SupabaseClient } from '@supabase/supabase-js';
import { canvasSettled } from './settled';
import type Phaser from 'phaser';
import type { Item } from '../src/data/items';
import type { Pet, Egg } from '../src/data/pets';
import type { QuestPost } from '../src/data/quests';
import type { Profile, Room } from '../src/data/types';
import type { Area, AreaReceipt } from '../src/data/types';
import type { AreaState } from '../src/data/areas';
import { browserEnvironment } from '../scripts/browser-environment';
import type { Avatar } from '../src/game/entities/Avatar';
import type { SeatSnapshot } from '../src/game/furnitureProtocol';
import type { FurnitureActivity } from '../src/features/room/furnitureUi';

export { expect } from '@playwright/test';
export type Debug = {
  media?: {
    count: number;
    active: boolean;
    reduced: boolean;
    items: { id: string; key: string; frame: string; alpha: number; remaining: number }[];
  };
  objects?: {
    count: number;
    active: boolean;
    reduced: boolean;
    nearest: string | null;
    items: {
      id: string;
      on: boolean;
      alpha: number;
      x: number;
      y: number;
      draws: number;
      stateVersion: number;
    }[];
  };
  furniture: SeatSnapshot & { connection: string | null };
  furnitureActivity: FurnitureActivity | null;
  together: {
    resting: { item: string; kind: 'sit' | 'sleep'; area: string | null } | null;
    together: { item: string; kind: 'sit' | 'sleep'; area: string | null; partner: string } | null;
    fx: { hearts: number; still: boolean } | null;
  };
  furniturePoseSprites: number;
  renderResources: { children: number; textures: number; frames: number };
  mine: ReturnType<Avatar['debug']>;
  characterResources: { textures: number; animations: number };
  readyBall: { x: number; y: number; visible: boolean } | null;
  theirs: ReturnType<Avatar['debug']> | null;
  tileToScreen: (tile: { x: number; y: number }) => { x: number; y: number };
  pets: Array<{
    id: string;
    x: number;
    y: number;
    joy: number;
    pose: string;
    ball: boolean;
    ballVisual: {
      x: number;
      y: number;
      visible: boolean;
      texture: string;
      airborne: boolean;
      phase: 'flight' | 'bounce' | 'rest';
    } | null;
    floatingHeart: boolean;
    catchSparkle: boolean;
    carrying: boolean;
    greeting: boolean;
    carryEnd: string | null;
    carryVisual: { x: number; y: number } | null;
    facingPlayer: string | null;
    emote: string;
    centre: { x: number; y: number } | null;
  }>;
  simulatedPets: Array<{ id: string; x: number; y: number; wait: number }>;
  petSimulationSeconds: number;
  worldToScreen: (wx: number, wy: number) => { x: number; y: number };
  areaId: string | null;
  wallKey: string;
  floorKey: string;
  tileCount: number;
  visibleItemIds: string[];
  walkable: (tile: { x: number; y: number }) => boolean;
};
type Pocket = {
  diagnostics: {
    audio: (typeof import('../src/lib/sound'))['audioStats'];
    bus: () => Record<string, number>;
  };
  items: { getState: () => { items: Item[] } };
  session: { getState: () => { room: Room | null; profile: Profile; members: Profile[] } };
  pets: { getState: () => { pets: Pet[] } };
  quests: { getState: () => { posts: QuestPost[] } };
  supabase: SupabaseClient;
  areas: { getState: () => AreaState };
};
declare global {
  interface Window {
    __pocket: Pocket;
    __roomScene?: { debugState: () => Debug | null; events: Phaser.Events.EventEmitter };
  }
}
type Person = { name: string; email: string; password: string };
type ScopeState = {
  rooms: Room[];
  items: Item[];
  pets: Pet[];
  eggs: Egg[];
  posts: QuestPost[];
  users: Array<{ id: string; email: string }>;
  areas: Area[];
  area_purchases: AreaReceipt[];
};
type Arrange =
  | { action: 'wallet'; coins: number }
  | { action: 'egg-ready' }
  | { action: 'pet-hunger'; fullness: number }
  | { action: 'expansion'; coins: number }
  | { action: 'many-rooms' }
  | { action: 'word-seed'; seed: number }
  | { action: 'furniture'; enabled?: boolean; coins?: number }
  | { action: 'lights' | 'objects'; coins?: number };
type Actor = {
  page: Page;
  context: BrowserContext;
  credentials: Person;
  entryPath: string;
  pauseRealtime: () => Promise<void>;
  resumeRealtime: () => void;
};
type People = {
  a: Actor;
  b: Actor;
  c: Actor;
  state: () => Promise<ScopeState>;
  arrange: (body: Arrange) => Promise<void>;
  publishUpdate: () => Promise<string>;
  publishBaseline: () => Promise<string>;
};
export type Home = People;

export const test = base.extend<{
  people: People;
  home: Home;
  debugOverlay: boolean;
  arrivalNotifications: boolean;
  /** Fixes the pet simulation's randomness (development server only); false uses real randomness. */
  petSeed: number | false;
}>({
  debugOverlay: [true, { option: true }],
  arrivalNotifications: [true, { option: true }],
  petSeed: [1, { option: true }],
  people: async (
    {
      playwright,
      browserName,
      headless,
      channel,
      launchOptions,
      request,
      baseURL,
      viewport,
      userAgent,
      deviceScaleFactor,
      isMobile,
      hasTouch,
      debugOverlay,
      arrivalNotifications,
      petSeed,
    },
    run,
    testInfo,
  ) => {
    const env = browserEnvironment(process.env);
    const headers = { Authorization: `Bearer ${env.controlToken}` };
    const health = await request.get(`${env.controlURL}/__test/health`, { headers });
    expect(await health.json()).toEqual({ project_id: env.project });
    const response = await request.post(`${env.controlURL}/__test/scopes`, { headers });
    expect(response.ok()).toBe(true);
    const scope = (await response.json()) as { id: string; people: Person[] };
    const contexts: BrowserContext[] = [];
    const outbound: string[] = [];
    const pageErrors: string[] = [];
    let ownedBrowser: Browser | undefined;
    try {
      // A journey owns its browser as well as its accounts/contexts. In particular,
      // Windows WebKit must not inherit graphics state from dozens of prior rooms.
      // Partners still share this process; repeated games/remounts stay in one journey.
      const browser = await playwright[browserName].launch({ headless, channel, ...launchOptions });
      ownedBrowser = browser;
      const allowed = new Set([env.appURL, env.productionURL, env.supabaseURL, env.controlURL]);
      async function actor(credentials: Person): Promise<Actor> {
        const context = await browser.newContext({
          baseURL,
          viewport,
          userAgent,
          deviceScaleFactor,
          isMobile,
          hasTouch,
          serviceWorkers: 'allow',
        });
        if (petSeed !== false)
          await context.addInitScript((seed) => {
            (window as unknown as { __POCKET_SEED__: number }).__POCKET_SEED__ = seed;
          }, petSeed);
        if (!arrivalNotifications)
          await context.addInitScript(() => {
            // The fixture also visits about:blank, where WebKit denies localStorage.
            if (!['http:', 'https:'].includes(location.protocol)) return;
            const settings = JSON.parse(localStorage.getItem('pocket-home.settings') ?? '{}');
            localStorage.setItem(
              'pocket-home.settings',
              JSON.stringify({ ...settings, tellPartnerWhenHome: false }),
            );
          });
        contexts.push(context);
        await context.route('**/*', async (route) => {
          const url = new URL(route.request().url());
          if (!['http:', 'https:'].includes(url.protocol) || allowed.has(url.origin))
            await route.continue();
          else {
            outbound.push(url.origin);
            await route.abort('blockedbyclient');
          }
        });
        const sockets: WebSocketRoute[] = [];
        let paused = false;
        await context.routeWebSocket('**/realtime/v1/websocket**', (socket) => {
          const url = new URL(socket.url());
          if (url.protocol !== 'ws:' || `http://${url.host}` !== env.supabaseURL) {
            outbound.push(url.origin);
            void socket.close({ code: 1008, reason: 'Unexpected external origin' });
            return;
          }
          if (paused) void socket.close({ code: 1013, reason: 'Test transport interruption' });
          else {
            socket.connectToServer();
            sockets.push(socket);
          }
        });
        const page = await context.newPage();
        page.on('pageerror', (error) =>
          pageErrors.push(
            `${credentials.name} at ${new URL(page.url()).pathname}: ${error.message}`,
          ),
        );
        return {
          context,
          page,
          credentials,
          entryPath: baseURL === env.productionURL || !debugOverlay ? '/' : '/?debug=1',
          pauseRealtime: async () => {
            paused = true;
            await Promise.all(
              sockets
                .splice(0)
                .map((socket) =>
                  socket.close({ code: 1001, reason: 'Test transport interruption' }),
                ),
            );
          },
          resumeRealtime: () => {
            paused = false;
          },
        };
      }
      const [a, b, c] = await Promise.all(scope.people.map(actor));
      const state = async () => {
        const result = await request.get(`${env.controlURL}/__test/scopes/${scope.id}`, {
          headers,
        });
        expect(result.ok()).toBe(true);
        return result.json() as Promise<ScopeState>;
      };
      const arrange = async (body: Arrange) => {
        const result = await request.post(`${env.controlURL}/__test/scopes/${scope.id}/arrange`, {
          headers,
          data: body,
        });
        expect(result.ok()).toBe(true);
      };
      const publishUpdate = async () => {
        const result = await request.post(
          `${env.controlURL}/__test/scopes/${scope.id}/publish-update`,
          { headers, timeout: 180_000 },
        );
        expect(result.ok()).toBe(true);
        return ((await result.json()) as { version: string }).version;
      };
      const publishBaseline = async () => {
        const result = await request.post(
          `${env.controlURL}/__test/scopes/${scope.id}/publish-baseline`,
          { headers, timeout: 180_000 },
        );
        expect(result.ok()).toBe(true);
        return ((await result.json()) as { revision: string }).revision;
      };
      await run({ a, b, c, state, arrange, publishUpdate, publishBaseline });
      expect(outbound, 'Unexpected external browser origins').toEqual([]);
      expect(pageErrors, 'Uncaught browser JavaScript errors').toEqual([]);
    } finally {
      if (testInfo.status !== testInfo.expectedStatus) {
        for (const [index, context] of contexts.entries()) {
          const page = context.pages()[0];
          if (page && !page.isClosed())
            await page
              .screenshot({ path: testInfo.outputPath(`actor-${index}.png`) })
              .catch(() => undefined);
        }
      }
      // Closing the owned process also disposes every actor context on failure.
      await ownedBrowser?.close();
      const cleaned = await request.delete(`${env.controlURL}/__test/scopes/${scope.id}`, {
        headers,
        // Only ECONNRESET is retried; the owned cleanup endpoint is idempotent.
        maxRetries: 2,
      });
      expect(cleaned.ok(), 'Scoped account/upload cleanup must succeed').toBe(true);
    }
  },
  home: async ({ people }, run) => {
    await signUp(people.a);
    await people.a.page.getByRole('button', { name: 'Create our room' }).click();
    await ready(people.a.page);
    await signUp(people.b);
    const room = (await people.state()).rooms[0];
    await people.b.page.getByLabel('Invite code').fill(room.invite_code);
    await people.b.page.getByRole('button', { name: 'Join room' }).click();
    await ready(people.b.page);
    await expect(people.a.page.getByText('Bo is online')).toBeAttached();
    await expect(people.b.page.getByText('Ada is online')).toBeAttached();
    await run(people);
  },
});

export async function signUp(actor: Actor) {
  const { page, credentials } = actor;
  await page.goto(actor.entryPath);
  await page.getByRole('button', { name: 'New here? Create an account' }).click();
  await page.getByLabel('Your name').fill(credentials.name);
  await page.getByLabel('Email').fill(credentials.email);
  await page.getByLabel('Password').fill(credentials.password);
  await page.getByRole('button', { name: 'Create account', exact: true }).click();
  await expect(page.getByRole('button', { name: 'Create our room' })).toBeVisible();
}

export async function ready(page: Page) {
  await expect(page.locator('canvas')).toBeVisible();
  await expect(page.getByRole('button', { name: 'Edit room' })).toBeVisible();
  const installHint = page.getByRole('button', { name: 'Got it', exact: true });
  if (await installHint.isVisible()) await installHint.click();
}
export const roomOf = (page: Page) => page.evaluate(() => window.__pocket.session.getState().room);
export const itemsOf = (page: Page) => page.evaluate(() => window.__pocket.items.getState().items);
export const petsOf = (page: Page) => page.evaluate(() => window.__pocket.pets.getState().pets);
export const debug = (page: Page) =>
  page.evaluate(() => {
    const state = window.__roomScene?.debugState();
    return state ? { mine: state.mine, theirs: state.theirs } : null;
  });
export async function tileScreen(page: Page, tile: { x: number; y: number }) {
  // Leaving Edit (or Shop) resizes the game area; Phaser re-fits on the next frame. A tap point computed before
  // that lands on the wrong tile, so wait until the canvas fills its host and has stopped moving.
  await canvasSettled(page);
  return page.evaluate((position) => {
    const state = window.__roomScene?.debugState();
    if (!state) throw new Error('Room scene is not ready');
    return state.tileToScreen(position);
  }, tile);
}

/** Buys an egg, makes it ready, hatches it and leaves the pet hungry; both people end on the Pets tab. */
export async function adoptPet(home: Home) {
  const a = home.a.page;
  const b = home.b.page;
  await a.getByRole('button', { name: 'Shop', exact: true }).click();
  await a.getByRole('tab', { name: 'Eggs' }).click();
  await a
    .getByRole('listitem')
    .filter({ hasText: 'Forest egg' })
    .getByRole('button', { name: 'Buy' })
    .click();
  await expect.poll(async () => (await roomOf(b))?.coins).toBe(150);
  await a.getByRole('button', { name: 'Pets', exact: true }).click();
  await b.getByRole('button', { name: 'Pets', exact: true }).click();
  await expect(b.getByText(/Hatches in/)).toBeVisible();
  await expect(a.getByRole('button', { name: 'Hatch' })).toBeDisabled();
  await home.arrange({ action: 'egg-ready' });
  await expect(b.getByText('Ready to hatch!')).toBeVisible();
  await a.getByRole('button', { name: 'Hatch' }).click();
  const reveal = a.getByRole('dialog', { name: 'New pet' });
  await expect(reveal.getByText(/^(common|uncommon|rare)$/)).toBeVisible();
  await reveal.getByRole('button', { name: 'Great' }).click();
  await expect.poll(async () => (await petsOf(b)).length).toBe(1);
  await home.arrange({ action: 'pet-hunger', fullness: 10 });
  await expect.poll(async () => (await petsOf(a))[0].fullness).toBe(10);
}

export async function bigJpeg(page: Page): Promise<Buffer> {
  const data = await page.evaluate(() => {
    const canvas = document.createElement('canvas');
    canvas.width = 3000;
    canvas.height = 2000;
    const context = canvas.getContext('2d')!;
    const gradient = context.createLinearGradient(0, 0, 3000, 2000);
    gradient.addColorStop(0, '#e8527a');
    gradient.addColorStop(1, '#8cc8ff');
    context.fillStyle = gradient;
    context.fillRect(0, 0, 3000, 2000);
    return canvas.toDataURL('image/jpeg', 0.95).split(',')[1];
  });
  return Buffer.from(data, 'base64');
}
export async function postPhoto(page: Page, caption: string) {
  await page.getByRole('button', { name: 'Quests', exact: true }).click();
  // The photo library path: the camera input forces the camera, which a browser test can't drive.
  await page
    .getByTestId('library-input')
    .setInputFiles({ name: 'moment.jpg', mimeType: 'image/jpeg', buffer: await bigJpeg(page) });
  await page.getByLabel('Caption (optional)').fill(caption);
  await page.getByRole('button', { name: 'Post', exact: true }).click();
  await expect(page.getByRole('dialog', { name: 'Post your photo' })).toBeHidden();
}
