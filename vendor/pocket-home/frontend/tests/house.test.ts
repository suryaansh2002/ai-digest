import { beforeEach, describe, expect, it } from 'vitest';
import { NAME_HINT, renameHouse, validHouseName } from '../src/data/house';
import { useSession } from '../src/data/session';
import { useOnline } from '../src/lib/online';
import { seedAreas } from './fixtures/areas';
import { makeProfile, makeRoom } from './fixtures/room';
import { apiError, deferred, jsonResponse, mockHttp } from './support/http';
import * as feedback from '../src/features/decorate/editStore';
import { vi } from 'vitest';

const room = makeRoom();
const profile = makeProfile();

beforeEach(() => {
  useSession.setState({ status: 'ready', room, profile, fromSnapshot: false });
  seedAreas();
  useOnline.setState({ online: true });
  vi.spyOn(feedback, 'toast').mockImplementation(() => undefined);
});

describe('what counts as a house name', () => {
  it.each([
    ['Our Nook', true],
    ['  Home sweet home  ', true], // trimmed before it is checked
    ['A', true],
    ['x'.repeat(40), true],
    ['😀 Our place 🏡', true],
    ['', false],
    ['    ', false],
    ['x'.repeat(41), false],
    ['bad\nname', false],
    ['tab\there', false],
  ])('%j is valid: %s', (name, valid) => {
    expect(validHouseName(name.trim())).toBe(valid);
  });
});

describe('renaming the house', () => {
  it('does not downgrade the furniture contract from a delayed rename response', async () => {
    useSession.setState({
      room: { ...room, furniture_contract_version: 1, furniture_rotation_enabled: false },
    });
    const response = deferred<Response>();
    mockHttp(() => response.promise);
    const rename = renameHouse(room.id, 'New home');
    useSession.setState({
      room: { ...room, furniture_contract_version: 2, furniture_rotation_enabled: true },
    });
    response.resolve(
      jsonResponse({
        ...room,
        name: 'New home',
        furniture_contract_version: 1,
        furniture_rotation_enabled: false,
      }),
    );
    await rename;
    expect(useSession.getState().room).toMatchObject({
      furniture_contract_version: 2,
      furniture_rotation_enabled: true,
    });
  });
  it('saves the trimmed name for the house and updates what is on screen', async () => {
    const calls = mockHttp(() => jsonResponse({ ...room, name: 'Home sweet home' }));
    expect(await renameHouse(room.id, '  Home sweet home  ')).toBeNull();
    expect(calls).toHaveLength(1);
    expect(calls[0].method).toBe('PATCH');
    expect(calls[0].url.searchParams.get('id')).toBe(`eq.${room.id}`);
    expect(calls[0].body).toEqual({ name: 'Home sweet home' });
    expect(useSession.getState().room?.name).toBe('Home sweet home');
    expect(feedback.toast).toHaveBeenCalledWith('Your house is now called Home sweet home.');
  });

  it.each(['', '   ', 'x'.repeat(41), 'bad\nname'])(
    'refuses %j without asking the server',
    async (name) => {
      const calls = mockHttp(() => jsonResponse(room));
      expect(await renameHouse(room.id, name)).toBe(NAME_HINT);
      expect(calls).toHaveLength(0);
      expect(useSession.getState().room?.name).toBe(room.name);
    },
  );

  it('does nothing offline', async () => {
    useOnline.setState({ online: false });
    const calls = mockHttp(() => jsonResponse(room));
    expect(await renameHouse(room.id, 'New')).toBe(
      'Reconnect and load your house before making changes.',
    );
    expect(calls).toHaveLength(0);
  });

  it('says so, and keeps the old name, when the server refuses', async () => {
    mockHttp(() => apiError('permission denied', 403));
    expect(await renameHouse(room.id, 'New')).toBe(
      "Couldn't rename the house. Check your connection and try again.",
    );
    expect(useSession.getState().room?.name).toBe(room.name);
    expect(feedback.toast).not.toHaveBeenCalled();
  });

  it('treats an update that changed no row as a failure', async () => {
    // What the server answers when the update matches no row (for example someone outside the house).
    mockHttp(() => apiError('JSON object requested, multiple (or no) rows returned', 406));
    expect(await renameHouse(room.id, 'New')).toContain("Couldn't rename");
  });

  it('does not apply the answer to a different house if you switched while it was in flight', async () => {
    mockHttp(() => {
      useSession.setState({ room: makeRoom({ id: 'another-house', name: 'Elsewhere' }) });
      return jsonResponse({ ...room, name: 'New' });
    });
    await renameHouse(room.id, 'New');
    expect(useSession.getState().room?.name).toBe('Elsewhere');
  });
});
