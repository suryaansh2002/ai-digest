import { act, render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, beforeEach, describe, expect, it } from 'vitest';
import {
  applyAreaStyle,
  areaStyleConflict,
  cancelAreaStyle,
  chooseAreaStyle,
  currentAreaStyle,
  reviewAreaStyle,
  startAreaStyleLifecycle,
  useAreaStyles,
} from '../src/data/areaStyles';
import { resolveAreaStyle, retainNewerAreaStyle } from '../src/data/areaThemeContract';
import { loadAreas, selectArea, useAreas } from '../src/data/areas';
import { useSession } from '../src/data/session';
import { useOnline } from '../src/lib/online';
import { startEditing, useEdit } from '../src/features/decorate/editStore';
import { ShopPanel } from '../src/features/shop/ShopPanel';
import { componentHome } from './support/components';
import { seedModernStyles } from './fixtures/styles';
import { apiError, deferred, jsonResponse, mockHttp } from './support/http';
import { areaResponse } from './fixtures/areas';
import { buildSnapshot } from '../src/data/offline';
import { useItems } from '../src/data/items';
import { usePets } from '../src/data/pets';
import { useQuests } from '../src/data/quests';
import { floorFrame, wallFrame } from '../src/game/themes';

let fixture: ReturnType<typeof seedModernStyles>, stop: () => void;
beforeEach(() => {
  componentHome();
  fixture = seedModernStyles();
  stop = startAreaStyleLifecycle();
});
afterEach(() => act(() => stop()));
const preview = () => chooseAreaStyle({ wall_key: 'wall_mint', floor_key: 'floor_grey' });
const target = () => fixture.areas[0];
const confirmed = (revision = 1) => ({
  ...target(),
  wall_key: 'wall_mint',
  floor_key: 'floor_grey',
  theme_revision: revision,
});

describe('private room style flow', () => {
  it('keeps an existing preview through a same-scope refresh while blocking new choices until ready', async () => {
    const response = deferred<Response>();
    mockHttp(({ url }) =>
      url.pathname.endsWith('/areas') ? response.promise : areaResponse(url)!,
    );
    expect(preview()).toBe(true);
    const draft = useAreaStyles.getState().draft;
    const loading = loadAreas(fixture.room, useSession.getState().profile!.id);
    expect(useAreas.getState().status).toBe('loading');
    expect(useAreaStyles.getState().draft).toBe(draft);
    expect(chooseAreaStyle({ floor_key: 'floor_teal' })).toBe(false);
    response.resolve(jsonResponse(fixture.areas));
    expect(await loading).toBe(true);
    expect(useAreaStyles.getState().draft).toBe(draft);
    expect(currentAreaStyle()).toMatchObject({ wall_key: 'wall_mint', floor_key: 'floor_grey' });
    expect(chooseAreaStyle({ floor_key: 'floor_teal' })).toBe(true);
  });
  it('keeps previews out of confirmed storage, the wallet and actual snapshot output', () => {
    useItems.setState({ loaded: true });
    usePets.setState({ loaded: true });
    useQuests.setState({ loaded: true });
    const before = buildSnapshot();
    expect(before).not.toBeNull();
    expect(preview()).toBe(true);
    expect(currentAreaStyle()).toMatchObject({ wall_key: 'wall_mint', floor_key: 'floor_grey' });
    expect(useAreas.getState().areas).toEqual(fixture.areas);
    expect(useSession.getState().room).toEqual(fixture.room);
    expect(buildSnapshot()).toEqual(before);
    expect(fetch).not.toHaveBeenCalled();
  });

  it('sends one atomic revisioned request and imports only its confirmed response', async () => {
    const response = deferred<Response>(),
      calls = mockHttp(() => response.promise);
    preview();
    const saving = applyAreaStyle();
    await Promise.resolve();
    expect(useAreas.getState().areas[0]).toEqual(target());
    expect(await applyAreaStyle()).toBe('failed');
    response.resolve(jsonResponse(confirmed()));
    expect(await saving).toBe('saved');
    expect(calls).toHaveLength(1);
    expect(calls[0].body).toEqual({
      p_room: fixture.room.id,
      p_area: target().id,
      p_wall_key: 'wall_mint',
      p_floor_key: 'floor_grey',
      p_expected_revision: 0,
    });
    expect(useAreas.getState().areas[0]).toEqual(confirmed());
    expect(useAreaStyles.getState().draft).toBeNull();
    expect(useSession.getState().room?.coins).toBe(fixture.room.coins);
  });

  it('retains a failed draft for retry without publishing it', async () => {
    preview();
    mockHttp(() => apiError('service unavailable', 503));
    expect(await applyAreaStyle()).toBe('failed');
    expect(useAreaStyles.getState().draft).not.toBeNull();
    expect(useAreaStyles.getState().request).toBeNull();
    expect(useAreas.getState().areas[0]).toEqual(target());
    mockHttp(() => jsonResponse(confirmed()));
    expect(await applyAreaStyle()).toBe('saved');
  });

  it('rejects an invalid confirmation without changing saved data', async () => {
    preview();
    mockHttp(() => jsonResponse({ ...confirmed(), room_id: 'foreign' }));
    expect(await applyAreaStyle()).toBe('failed');
    expect(useAreas.getState().areas).toEqual(fixture.areas);
  });

  it('pauses after a partner edit; Cancel restores the latest confirmed style', () => {
    preview();
    useAreas.setState({
      areas: fixture.areas.map((a) =>
        a.id === target().id ? { ...a, wall_key: 'wall_wood', theme_revision: 1 } : a,
      ),
    });
    expect(areaStyleConflict()).toBe(true);
    expect(currentAreaStyle().wall_key).toBe('wall_wood');
    expect(chooseAreaStyle({ floor_key: 'floor_teal' })).toBe(false);
    cancelAreaStyle();
    expect(currentAreaStyle().wall_key).toBe('wall_wood');
  });

  it('requires explicit review before saving over a changed base revision', async () => {
    preview();
    const latest = { ...target(), wall_key: 'wall_wood', theme_revision: 2 };
    const calls = mockHttp(({ url }) =>
      url.pathname.endsWith('/set_area_theme')
        ? apiError('area_theme_conflict', 400)
        : url.pathname.endsWith('/areas')
          ? jsonResponse(fixture.areas.map((a) => (a.id === latest.id ? latest : a)))
          : areaResponse(url)!,
    );
    expect(await applyAreaStyle()).toBe('failed');
    expect(areaStyleConflict()).toBe(true);
    expect(await applyAreaStyle()).toBe('failed');
    expect(calls.filter((call) => call.url.pathname.endsWith('/set_area_theme'))).toHaveLength(1);
    expect(reviewAreaStyle()).toBe(true);
    expect(useAreaStyles.getState().draft?.baseRevision).toBe(2);
    expect(currentAreaStyle().wall_key).toBe('wall_mint');
  });

  it.each([
    'room',
    'return visit',
    'house',
    'account',
    'session',
    'offline',
    'snapshot',
    'edit',
    'rollout',
  ])('drops local intent on a %s exit', (exit) => {
    preview();
    if (exit === 'room') selectArea(fixture.areas[1].id);
    if (exit === 'return visit') useAreas.setState({ viewEpoch: 'new-visit' });
    if (exit === 'house') useSession.setState({ room: { ...fixture.room, id: 'other-house' } });
    if (exit === 'account')
      useSession.setState({
        profile: { ...useSession.getState().profile!, id: 'different-user' },
      });
    if (exit === 'session') useAreas.setState({ scopeId: 'new-session' });
    if (exit === 'offline') useOnline.setState({ online: false });
    if (exit === 'snapshot') useSession.setState({ fromSnapshot: true });
    if (exit === 'edit') startEditing();
    if (exit === 'rollout') {
      selectArea(fixture.areas[1].id);
      preview();
      useAreas.setState({ expansionEnabled: false });
    }
    expect(useAreaStyles.getState().draft).toBeNull();
  });

  it.each(['room', 'session'])('isolates a late save after changing %s', async (exit) => {
    const response = deferred<Response>();
    mockHttp(() => response.promise);
    preview();
    const saving = applyAreaStyle();
    if (exit === 'room') selectArea(fixture.areas[1].id);
    else useAreas.setState({ scopeId: 'signed-in-again' });
    preview();
    const nextDraft = useAreaStyles.getState().draft;
    response.resolve(jsonResponse(confirmed()));
    expect(await saving).toBe('stale');
    expect(useAreaStyles.getState().draft).toBe(nextDraft);
    expect(useAreas.getState().areas[0].theme_revision).toBe(exit === 'room' ? 1 : 0);
  });

  it('never lets a slower response roll back a newer confirmed revision', async () => {
    const response = deferred<Response>();
    mockHttp(() => response.promise);
    preview();
    const saving = applyAreaStyle();
    const newer = { ...target(), wall_key: 'wall_wood', theme_revision: 3 };
    useAreas.setState({ areas: fixture.areas.map((a) => (a.id === newer.id ? newer : a)) });
    response.resolve(jsonResponse(confirmed()));
    await saving;
    expect(useAreas.getState().areas[0]).toEqual(newer);
    expect(
      retainNewerAreaStyle(fixture.room, { ...target(), name: 'New name' }, newer),
    ).toMatchObject({ name: 'New name', wall_key: 'wall_wood', theme_revision: 3 });
  });
});

describe('room styling controls', () => {
  it('applies a copied pair atomically without following later source edits', async () => {
    const user = userEvent.setup();
    selectArea(fixture.areas[1].id);
    useAreas.setState({
      areas: fixture.areas.map((a) =>
        a.id === target().id ? { ...a, wall_key: 'wall_yellow', floor_key: 'floor_brick' } : a,
      ),
    });
    render(<ShopPanel />);
    await user.click(screen.getByRole('tab', { name: 'Walls' }));
    await user.selectOptions(screen.getByLabelText('Copy style from'), target().id);
    act(() =>
      useAreas.setState({
        areas: useAreas
          .getState()
          .areas.map((a) =>
            a.id === target().id ? { ...a, wall_key: 'wall_wood', theme_revision: 1 } : a,
          ),
      }),
    );
    const row = {
      ...fixture.areas[1],
      wall_key: 'wall_yellow',
      floor_key: 'floor_brick',
      theme_revision: 1,
    };
    const calls = mockHttp(() => jsonResponse(row));
    await user.click(screen.getByRole('button', { name: 'Apply style' }));
    expect(calls[0].body).toMatchObject({
      p_area: row.id,
      p_wall_key: 'wall_yellow',
      p_floor_key: 'floor_brick',
      p_expected_revision: 0,
    });
    expect(useAreas.getState().areas[1]).toEqual(row);
    expect(useAreas.getState().areas[0].wall_key).toBe('wall_wood');
  });

  it('targets the selected room, includes defaults and copies only confirmed style keys', async () => {
    const user = userEvent.setup();
    selectArea(fixture.areas[1].id);
    useAreas.setState({
      areas: fixture.areas.map((a) =>
        a.id === target().id
          ? { ...a, wall_key: 'wall_wood', floor_key: 'floor_brick', theme_revision: 4 }
          : a,
      ),
    });
    render(<ShopPanel />);
    await user.click(screen.getByRole('tab', { name: 'Walls' }));
    expect(screen.getByRole('heading', { name: 'Walls for: Kitchen' })).toBeInTheDocument();
    expect(screen.getByText('Terracotta wall')).toBeInTheDocument();
    await user.selectOptions(screen.getByLabelText('Copy style from'), target().id);
    expect(useAreaStyles.getState().draft).toMatchObject({
      areaId: fixture.areas[1].id,
      wall_key: 'wall_wood',
      floor_key: 'floor_brick',
      baseRevision: 0,
    });
    expect(useAreas.getState().areas[1]).toEqual(fixture.areas[1]);
    expect(fetch).not.toHaveBeenCalled();
    await user.click(screen.getByRole('button', { name: 'Cancel' }));
    expect(useAreaStyles.getState().draft).toBeNull();
  });

  it('previews a look, disables duplicate/Cancel during save and clears after confirmation', async () => {
    const user = userEvent.setup();
    render(<ShopPanel />);
    await user.click(screen.getByRole('tab', { name: 'Walls' }));
    await user.click(screen.getByRole('button', { name: 'Preview Fresh Mint' }));
    const response = deferred<Response>();
    mockHttp(() => response.promise);
    await user.click(screen.getByRole('button', { name: 'Apply style' }));
    expect(screen.getByRole('button', { name: 'Applying…' })).toBeDisabled();
    expect(screen.getByRole('button', { name: 'Cancel' })).toBeDisabled();
    await act(async () => response.resolve(jsonResponse(confirmed())));
    expect(screen.queryByRole('region', { name: 'Style preview' })).not.toBeInTheDocument();
    expect(
      within(screen.getByText('Mint wall').closest('li')!).getByRole('button', { name: 'In use' }),
    ).toBeDisabled();
  });

  it('does not combine furniture editing and style preview controls', () => {
    startEditing();
    expect(useEdit.getState().editing).toBe(true);
    preview();
    expect(useEdit.getState().editing).toBe(false);
  });

  it('renders unknown and prototype-like keys safely without rewriting the saved row', () => {
    const row = { ...target(), wall_key: 'constructor', floor_key: '__proto__' };
    useAreas.setState({ areas: [row, ...fixture.areas.slice(1)] });
    expect(resolveAreaStyle(fixture.room, row)).toMatchObject({
      wall_key: 'constructor',
      floor_key: '__proto__',
    });
    expect(wallFrame('constructor', 0, 0, 3)).toBe(wallFrame('wall_default', 0, 0, 3));
    expect(floorFrame('__proto__', 0, 0)).toBe(floorFrame('floor_default', 0, 0));
    expect(useAreas.getState().areas[0]).toBe(row);
  });
});
