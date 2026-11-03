import { beforeEach, describe, expect, it, vi } from 'vitest';
import { buyEgg, feedPet, fetchPets, hatchEgg, renamePet, usePets } from '../src/data/pets';
import { useItems } from '../src/data/items';
import { useSession } from '../src/data/session';
import { useOnline } from '../src/lib/online';
import { supabase } from '../src/data/supabase';
import { makeEgg, makeItem, makePet } from './fixtures/data';
import { makeProfile, makeRoom } from './fixtures/room';
import { seedAreas } from './fixtures/areas';
import { apiError, deferred, jsonResponse, mockHttp } from './support/http';

it('refuses offline renaming at the data boundary without changing the pet', async () => {
  const pet = makePet();
  usePets.setState({ pets: [pet] });
  useOnline.setState({ online: false });
  expect(await renamePet(pet.id, 'Offline name')).toBe(false);
  expect(usePets.getState().pets).toEqual([pet]);
  expect(fetch).not.toHaveBeenCalled();
});

beforeEach(() => {
  useSession.setState({
    status: 'ready',
    room: makeRoom(),
    profile: makeProfile(),
    fromSnapshot: false,
  });
  seedAreas();
  useOnline.setState({ online: true });
  vi.spyOn(supabase.auth, 'getSession').mockResolvedValue({ data: { session: null }, error: null });
});

describe('pet data workflows', () => {
  it('loads pets and eggs together for the requested room', async () => {
    const pet = makePet();
    const egg = makeEgg();
    const calls = mockHttp(({ url }) =>
      jsonResponse(url.pathname.endsWith('/pets') ? [pet] : [egg]),
    );
    await fetchPets(pet.room_id);
    expect(usePets.getState()).toMatchObject({ pets: [pet], eggs: [egg], loaded: true });
    expect(calls.every((c) => c.url.searchParams.get('room_id') === `eq.${pet.room_id}`)).toBe(
      true,
    );
  });

  it('retains existing pets if either part of a refresh fails', async () => {
    const pet = makePet();
    usePets.setState({ pets: [pet], loaded: true });
    mockHttp(({ url }) => (url.pathname.endsWith('/eggs') ? apiError() : jsonResponse([])));
    await fetchPets(pet.room_id);
    expect(usePets.getState()).toMatchObject({ pets: [pet], loaded: true });
  });

  it('buys an egg and refreshes coins from the server', async () => {
    const egg = makeEgg();
    useSession.setState({ room: makeRoom() });
    mockHttp(({ url }) =>
      jsonResponse(url.pathname.endsWith('/rpc/buy_egg') ? egg : makeRoom({ coins: 150 })),
    );
    expect(await buyEgg(egg.room_id)).toBeNull();
    expect(usePets.getState().eggs).toEqual([egg]);
    await vi.waitFor(() => expect(useSession.getState().room?.coins).toBe(150));
  });

  it('uses the server-selected pet and prevents duplicate local entries', async () => {
    const egg = makeEgg();
    const pet = makePet();
    usePets.setState({ eggs: [egg] });
    mockHttp(() => jsonResponse(pet));
    expect(await hatchEgg(egg.id)).toEqual({ pet });
    expect(await hatchEgg(egg.id)).toEqual({ pet });
    expect(usePets.getState().pets).toEqual([pet]);
    expect(usePets.getState().eggs[0].hatched).toBe(true);
  });

  it.each(['not ready', 'already hatched'])(
    'keeps pet state unchanged when hatching fails: %s',
    async (message) => {
      const egg = makeEgg();
      usePets.setState({ eggs: [egg] });
      mockHttp(() => apiError(message));
      expect(await hatchEgg(egg.id)).toHaveProperty('error');
      expect(usePets.getState()).toMatchObject({ eggs: [egg], pets: [] });
    },
  );

  it.each([true, false])(
    'consumes food only after feeding succeeds (success=%s)',
    async (success) => {
      const pet = makePet({ fullness: 20 });
      const food = makeItem({ item_key: 'food_berries', is_placed: false });
      usePets.setState({ pets: [pet] });
      useItems.setState({ items: [food] });
      mockHttp(() =>
        success ? jsonResponse({ ...pet, fullness: 45 }) : apiError('food item not available'),
      );
      const result = await feedPet(pet.id, food.id);
      expect(result === null).toBe(success);
      expect(useItems.getState().items).toEqual(success ? [] : [food]);
      expect(usePets.getState().pets[0].fullness).toBe(success ? 45 : 20);
    },
  );

  it.each([true, false])(
    'optimistically renames a pet and rolls back on failure (success=%s)',
    async (success) => {
      const pet = makePet();
      usePets.setState({ pets: [pet] });
      const response = deferred<Response>();
      const calls = mockHttp(() => response.promise);
      const pending = renamePet(pet.id, '  Noodle  ');
      expect(usePets.getState().pets[0].name).toBe('Noodle');
      response.resolve(success ? new Response(null, { status: 204 }) : apiError());
      expect(await pending).toBe(success);
      expect(usePets.getState().pets[0].name).toBe(success ? 'Noodle' : pet.name);
      expect(calls[0].body).toEqual({ name: 'Noodle' });
    },
  );

  it('does not send empty, unchanged or unknown pet names', async () => {
    const pet = makePet();
    usePets.setState({ pets: [pet] });
    expect(await renamePet(pet.id, '   ')).toBe(false);
    expect(await renamePet(pet.id, pet.name)).toBe(false);
    expect(await renamePet('missing', 'Noodle')).toBe(false);
    expect(fetch).not.toHaveBeenCalled();
  });
});
