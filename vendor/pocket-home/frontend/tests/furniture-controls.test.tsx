import { act, render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import { EditOverlay } from '../src/features/decorate/EditOverlay';
import { startPlacing, useEdit } from '../src/features/decorate/editStore';
import { applyItemChange, useItems } from '../src/data/items';
import { useSession } from '../src/data/session';
import { useOnline } from '../src/lib/online';
import { registerPlacementGuard } from '../src/game/placementGuard';
import * as sound from '../src/lib/sound';
import { makeItem } from './fixtures/data';
import { componentHome } from './support/components';
import { deferred, jsonResponse, mockHttp } from './support/http';

const sofa = makeItem({ item_key: 'sofa_cozy_rose', rotation: 0, placement_version: 3 });
let removeGuard: () => void;
beforeEach(() => {
  const home = componentHome();
  useSession.setState({
    room: { ...home.room, furniture_contract_version: 2, furniture_rotation_enabled: true },
  });
  useItems.setState({ items: [sofa] });
  useEdit.setState({ editing: true, selectedId: sofa.id });
  removeGuard = registerPlacementGuard(() => ({ ok: true }));
  vi.spyOn(sound, 'playInteractionSound').mockReturnValue(true);
});
afterEach(() => removeGuard());

it('turns in place with no cost, keeps the name/Flip/Store controls, and disables only the pending item', async () => {
  const response = deferred<Response>();
  const calls = mockHttp(() => response.promise);
  render(<EditOverlay />);
  const user = userEvent.setup();
  await user.click(screen.getByRole('button', { name: 'Rotate' }));
  expect(screen.getByTestId('edit-item-name')).toHaveTextContent('Rose cosy sofa');
  for (const name of ['Rotate', 'Flip', 'Store'])
    expect(screen.getByRole('button', { name })).toBeDisabled();
  expect(calls[0].body).toMatchObject({
    p_rotation: 90,
    p_tile_x: 2,
    p_tile_y: 4,
    p_expected_version: 3,
  });
  await act(async () =>
    response.resolve(jsonResponse({ ...sofa, rotation: 90, placement_version: 4 })),
  );
  expect(screen.getByRole('button', { name: 'Rotate' })).toBeEnabled();
  expect(useSession.getState().room?.coins).toBe(200);
  expect(sound.playInteractionSound).toHaveBeenCalledWith(
    'edit.rotate',
    expect.objectContaining({ scope: expect.any(Number), operationId: expect.any(String) }),
  );
});

it('keeps rotate/flip changes in a stored-item draft until Place saves the full pose once', async () => {
  const stored = { ...sofa, is_placed: false, tile_x: null, tile_y: null, area_id: null };
  useItems.setState({ items: [stored] });
  startPlacing(sofa.id);
  useEdit.setState({ ghost: { x: 3, y: 7, ok: true, reason: null } });
  const calls = mockHttp(() =>
    jsonResponse({
      ...sofa,
      rotation: 90,
      flipped: true,
      tile_x: 3,
      tile_y: 7,
      placement_version: 4,
    }),
  );
  render(<EditOverlay />);
  const user = userEvent.setup();
  await user.click(screen.getByRole('button', { name: 'Rotate' }));
  await user.click(screen.getByRole('button', { name: 'Flip' }));
  expect(calls).toHaveLength(0);
  expect(useItems.getState().items).toEqual([stored]);
  expect(useEdit.getState().draft).toEqual({ rotation: 90, flipped: true, version: 3 });
  await user.click(screen.getByRole('button', { name: 'Place item' }));
  expect(calls).toHaveLength(1);
  expect(calls[0].body).toMatchObject({
    p_rotation: 90,
    p_flipped: true,
    p_is_placed: true,
    p_tile_x: 3,
    p_tile_y: 7,
  });
  expect(useEdit.getState().placingId).toBeNull();
});

it('Cancel discards draft turns and re-placement begins from the saved pose', async () => {
  const stored = {
    ...sofa,
    is_placed: false,
    rotation: 180 as const,
    flipped: true,
    area_id: null,
    tile_x: null,
    tile_y: null,
  };
  useItems.setState({ items: [stored] });
  startPlacing(sofa.id);
  render(<EditOverlay />);
  const user = userEvent.setup();
  await user.click(screen.getByRole('button', { name: 'Rotate' }));
  expect(useEdit.getState().draft?.rotation).toBe(270);
  await user.click(screen.getByRole('button', { name: 'Cancel' }));
  expect(useItems.getState().items).toEqual([stored]);
  act(() => startPlacing(sofa.id));
  expect(useEdit.getState().draft).toEqual({ rotation: 180, flipped: true, version: 3 });
});

it.each([
  ['legacy', /not switched on/],
  ['paused', /not switched on/],
  ['single-facing', /can't turn yet/],
  ['round', /same from every side/],
] as const)('keeps Rotate on the bar but disabled, saying why, for %s', (mode, reason) => {
  if (mode === 'legacy') useSession.setState({ room: componentHome().room });
  if (mode === 'paused')
    useSession.setState({
      room: { ...useSession.getState().room!, furniture_rotation_enabled: false },
    });
  if (mode === 'single-facing')
    useItems.setState({
      items: [makeItem({ item_key: 'wardrobe_oak', rotation: 0, placement_version: 0 })],
    });
  if (mode === 'round')
    useItems.setState({ items: [makeItem({ rotation: 0, placement_version: 0 })] });
  render(<EditOverlay />);
  expect(screen.getByRole('button', { name: 'Rotate' })).toBeDisabled();
  expect(screen.getByRole('button', { name: 'Rotate' })).toHaveAttribute(
    'title',
    expect.stringMatching(reason),
  );
  expect(screen.getByRole('button', { name: 'Flip' })).toBeInTheDocument();
});

it.each([
  ['wardrobe_oak', /Only its front is drawn/],
  ['stool_round_oak', /same from every side/],
  ['art_sunset', /hangs on the wall/],
])('says on screen, not only in a tooltip, why %s cannot turn', (item_key, reason) => {
  useItems.setState({ items: [makeItem({ item_key, rotation: 0, placement_version: 0 })] });
  render(<EditOverlay />);
  expect(screen.getByTestId('edit-item-name')).toHaveTextContent(reason);
});

it('shows no turning note for a piece that can turn', () => {
  render(<EditOverlay />);
  expect(screen.getByTestId('edit-item-name')).not.toHaveTextContent(/turn/);
});

it('disables mutations while offline', () => {
  useOnline.setState({ online: false });
  render(<EditOverlay />);
  for (const name of ['Rotate', 'Flip', 'Store'])
    expect(screen.getByRole('button', { name })).toBeDisabled();
});

it('never retargets an old placement draft onto a partner version that arrived before Place', async () => {
  const stored = { ...sofa, is_placed: false, tile_x: null, tile_y: null, area_id: null };
  useItems.setState({ items: [stored] });
  startPlacing(sofa.id);
  useEdit.setState({ ghost: { x: 3, y: 7, ok: true, reason: null } });
  render(<EditOverlay />);
  act(() => applyItemChange('UPDATE', { ...stored, rotation: 180, placement_version: 4 }));
  await userEvent.setup().click(screen.getByRole('button', { name: 'Place item' }));
  expect(fetch).not.toHaveBeenCalled();
  expect(useItems.getState().items[0]).toMatchObject({
    rotation: 180,
    placement_version: 4,
    is_placed: false,
  });
  expect(screen.getByRole('alert')).toHaveTextContent('Your partner changed that item');
});
