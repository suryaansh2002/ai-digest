import { act, render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { interactWithPet, usePets } from '../src/data/pets';
import { acceptPetFx, type PetFx } from '../src/game/petsNet';
import { PetActions } from '../src/features/pets/PetActions';
import { PetSheet } from '../src/features/pets/PetSheet';
import {
  hidePetActions,
  openPet,
  showPetActions,
  startThrow,
  stopThrow,
  usePetUi,
} from '../src/features/pets/petUi';
import { useEdit } from '../src/features/decorate/editStore';
import { useOnline } from '../src/lib/online';
import { componentHome } from './support/components';
import { makePet } from './fixtures/data';
import { apiError, jsonResponse, mockHttp } from './support/http';
import { selectArea, useAreas } from '../src/data/areas';

// A fresh pet id per test, because the data layer rate-limits writes per pet.
let petId = 0;
const nextPet = () => `pet-${++petId}`;

beforeEach(() => {
  componentHome();
  hidePetActions();
  openPet(null);
  useEdit.setState({ editing: false });
  usePets.setState({ pets: [makePet({ id: 'pet-1' })], eggs: [], loaded: true });
});

describe('recording a pat', () => {
  it('asks the server once and shows the pet as loved on this phone', async () => {
    const id = nextPet();
    const stamped = makePet({ id, last_petted_at: '2026-10-31T12:00:00Z' });
    usePets.setState({ pets: [makePet({ id })] });
    const calls = mockHttp(() => jsonResponse(stamped));
    await interactWithPet(id);
    expect(calls).toHaveLength(1);
    expect(calls[0].url.pathname).toBe('/rest/v1/rpc/pet_interact');
    expect(calls[0].body).toEqual({ p_pet: id });
    expect(usePets.getState().pets[0].last_petted_at).toBe('2026-10-31T12:00:00Z');
  });

  it('is rate limited per pet on the phone: ten quick pats make one request', async () => {
    const id = nextPet();
    usePets.setState({ pets: [makePet({ id })] });
    const calls = mockHttp(() =>
      jsonResponse(makePet({ id, last_petted_at: '2026-10-31T12:00:00Z' })),
    );
    const t = Date.now();
    for (let i = 0; i < 10; i++) await interactWithPet(id, t + i * 200);
    expect(calls).toHaveLength(1);
    await interactWithPet(id, t + 9000);
    expect(calls).toHaveLength(2);
  });

  it('does nothing offline, and a server refusal changes nothing and does not throw', async () => {
    const id = nextPet();
    usePets.setState({ pets: [makePet({ id })] });
    const calls = mockHttp(() => apiError('not a member', 400));
    useOnline.setState({ online: false });
    await interactWithPet(id);
    expect(calls).toHaveLength(0);
    useOnline.setState({ online: true });
    await expect(interactWithPet(id, Date.now() + 100_000)).resolves.toBeUndefined();
    expect(usePets.getState().pets[0].last_petted_at).toBeUndefined();
  });
});

describe('what a received effect must look like', () => {
  const base: PetFx = { kind: 'pet', pet_id: 'p', by: 'partner', t: 1, area_id: 'living' };
  const ok = (fx: PetFx | null | undefined, legacy = false) =>
    acceptPetFx(fx, 'partner', 'living', legacy);

  it('accepts a pat and a ball with a whole-number tile from your partner', () => {
    expect(ok(base)).toBe(true);
    expect(ok({ ...base, kind: 'ball', tile: { x: 4, y: 7 } })).toBe(true);
  });

  it('accepts a welcome that says where the arriver stands, and a wave, from your partner (#112)', () => {
    const greet: PetFx = { ...base, kind: 'greet', pet_id: '', from: { x: 100, y: 120 } };
    expect(ok(greet)).toBe(true);
    expect(ok({ ...greet, from: undefined })).toBe(false); // nobody to walk to
    expect(ok({ ...greet, from: { x: -4, y: 120 } })).toBe(false);
    expect(ok({ ...greet, by: 'me' })).toBe(false);
    expect(ok({ ...greet, area_id: 'garden' })).toBe(false);
    expect(ok({ ...base, kind: 'wave', pet_id: '' })).toBe(true);
    expect(ok({ ...base, kind: 'wave', pet_id: '', by: 'stranger' })).toBe(false);
    expect(ok({ ...base, kind: 'wave', pet_id: '', area_id: 'garden' })).toBe(false);
  });

  it('refuses your own echo, strangers, other areas, junk and a ball with no sensible tile', () => {
    expect(acceptPetFx(base, undefined, 'living', false)).toBe(false);
    expect(acceptPetFx({ ...base, by: 'me' }, 'partner', 'living', false)).toBe(false);
    expect(ok({ ...base, area_id: 'garden' })).toBe(false);
    expect(ok({ ...base, kind: 'dance' as 'pet' })).toBe(false);
    expect(ok({ ...base, t: Number.NaN })).toBe(false);
    expect(ok({ ...base, pet_id: 5 as unknown as string })).toBe(false);
    expect(ok({ ...base, kind: 'ball' })).toBe(false);
    expect(ok({ ...base, kind: 'ball', tile: { x: 1.5, y: 2 } })).toBe(false);
    expect(ok(null)).toBe(false);
    expect(ok(undefined)).toBe(false);
  });

  it('an older app that sends no area is accepted only while the house is legacy', () => {
    const noArea: PetFx = { kind: 'pet', pet_id: 'p', by: 'partner', t: 1 };
    expect(ok(noArea, true)).toBe(true);
    expect(ok(noArea, false)).toBe(false);
  });

  it('bounds ball targets and optional throw origins without requiring the new field from old clients', () => {
    const ball: PetFx = { ...base, kind: 'ball', tile: { x: 4, y: 7 } };
    expect(ok(ball)).toBe(true);
    expect(ok({ ...ball, from: { x: 120.5, y: 96 } })).toBe(true);
    for (const tile of [
      { x: -1, y: 7 },
      { x: 16, y: 7 },
      { x: 4, y: 12 },
      { x: 4, y: 2 },
    ])
      expect(ok({ ...ball, tile })).toBe(false);
    for (const from of [
      { x: Infinity, y: 96 },
      { x: 5, y: -1 },
      { x: 256, y: 96 },
    ])
      expect(ok({ ...ball, from })).toBe(false);
  });
});

describe('the pet action bar', () => {
  it('cancels a pending throw when switching rooms, before another floor tap', () => {
    render(<PetActions />);
    act(() => showPetActions('pet-1', useAreas.getState().viewEpoch));
    act(() => startThrow('pet-1'));
    act(() => selectArea(useAreas.getState().areas[1].id));
    expect(screen.queryByRole('group')).not.toBeInTheDocument();
    expect(usePetUi.getState().throwFor).toBeNull();
    expect(usePetUi.getState().actionPetId).toBeNull();
  });

  it('does not re-arm a hidden throw after editing ends', () => {
    render(<PetActions />);
    act(() => showPetActions('pet-1', useAreas.getState().viewEpoch));
    act(() => startThrow('pet-1'));
    act(() => useEdit.setState({ editing: true }));
    act(() => useEdit.setState({ editing: false }));
    expect(usePetUi.getState().throwFor).toBeNull();
    expect(screen.queryByRole('group')).not.toBeInTheDocument();
  });

  it('forgets an interaction when the pet leaves, rather than consuming the next floor tap', () => {
    render(<PetActions />);
    act(() => showPetActions('pet-1', useAreas.getState().viewEpoch));
    act(() => startThrow('pet-1'));
    act(() => usePets.setState({ pets: [] }));
    expect(usePetUi.getState().throwFor).toBeNull();
    expect(usePetUi.getState().actionPetId).toBeNull();
  });

  it('cancels old scene state even if the living room is reselected with a new view epoch', () => {
    render(<PetActions />);
    act(() => showPetActions('pet-1', useAreas.getState().viewEpoch));
    act(() => startThrow('pet-1'));
    act(() => useAreas.setState({ viewEpoch: 'new-view' }));
    expect(usePetUi.getState().throwFor).toBeNull();
    expect(screen.queryByRole('group')).not.toBeInTheDocument();
    act(() => startThrow('pet-1'));
    expect(usePetUi.getState().throwFor).toBeNull();
  });

  it('opening details directly cancels a pending throw', () => {
    showPetActions('pet-1', useAreas.getState().viewEpoch);
    startThrow('pet-1');
    openPet('pet-1');
    openPet(null);
    expect(usePetUi.getState().throwFor).toBeNull();
    expect(usePetUi.getState().actionViewEpoch).toBeNull();
  });

  it('is hidden until you tap a pet, then offers Play and Details by name', async () => {
    render(<PetActions />);
    expect(screen.queryByRole('group')).not.toBeInTheDocument();
    act(() => showPetActions('pet-1', useAreas.getState().viewEpoch));
    expect(screen.getByRole('group', { name: 'Biscuit actions' })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Play with Biscuit' })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Biscuit details' })).toBeInTheDocument();
    expect(screen.getByText('Pat, play or say hello')).toBeInTheDocument();
  });

  it('says so when the pet is feeling loved', () => {
    usePets.setState({ pets: [makePet({ id: 'pet-1', last_petted_at: '2026-10-31T11:30:00Z' })] });
    render(<PetActions />);
    act(() => showPetActions('pet-1', useAreas.getState().viewEpoch));
    expect(screen.getByText('Feeling loved')).toBeInTheDocument();
  });

  it('Play arms the throw, tells you what to do, and Cancel disarms it', async () => {
    const user = userEvent.setup();
    render(<PetActions />);
    act(() => showPetActions('pet-1', useAreas.getState().viewEpoch));
    await user.click(screen.getByRole('button', { name: 'Play with Biscuit' }));
    expect(usePetUi.getState().throwFor).toBe('pet-1');
    expect(screen.getByText('Tap the floor to throw the ball')).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: 'Cancel playing with Biscuit' }));
    expect(usePetUi.getState().throwFor).toBeNull();
    expect(usePetUi.getState().actionPetId).toBe('pet-1');
  });

  it('Details closes the bar and opens the pet sheet', async () => {
    const user = userEvent.setup();
    render(<PetActions />);
    act(() => showPetActions('pet-1', useAreas.getState().viewEpoch));
    await user.click(screen.getByRole('button', { name: 'Biscuit details' }));
    expect(usePetUi.getState().openPetId).toBe('pet-1');
    expect(usePetUi.getState().actionPetId).toBeNull();
  });

  it('goes away on its own after a few seconds, and starting a throw restarts the wait', () => {
    vi.useFakeTimers();
    render(<PetActions />);
    act(() => showPetActions('pet-1', useAreas.getState().viewEpoch));
    act(() => void vi.advanceTimersByTime(6000));
    act(() => startThrow('pet-1'));
    act(() => void vi.advanceTimersByTime(6000));
    expect(screen.getByRole('group')).toBeInTheDocument();
    act(() => void vi.advanceTimersByTime(3000));
    expect(screen.queryByRole('group')).not.toBeInTheDocument();
    expect(usePetUi.getState().throwFor).toBeNull();
    vi.useRealTimers();
  });

  it('stays out of the way while editing the room or while the sheet is open, and for a pet that left', () => {
    render(<PetActions />);
    act(() => showPetActions('pet-1', useAreas.getState().viewEpoch));
    act(() => useEdit.setState({ editing: true }));
    expect(screen.queryByRole('group')).not.toBeInTheDocument();
    act(() => useEdit.setState({ editing: false }));
    expect(screen.queryByRole('group')).not.toBeInTheDocument();
    act(() => showPetActions('pet-1', useAreas.getState().viewEpoch));
    act(() => openPet('pet-1'));
    expect(screen.queryByRole('group')).not.toBeInTheDocument();
    act(() => openPet(null));
    act(() => usePets.setState({ pets: [] }));
    expect(screen.queryByRole('group')).not.toBeInTheDocument();
  });

  it('keeps the throw state simple: stopping with nothing armed is harmless', () => {
    stopThrow();
    expect(usePetUi.getState().throwFor).toBeNull();
  });
});

describe('the pet sheet', () => {
  it('shows "Feeling loved" only while the pat is recent', () => {
    usePets.setState({ pets: [makePet({ id: 'pet-1', last_petted_at: '2026-10-31T11:00:00Z' })] });
    act(() => openPet('pet-1'));
    const { unmount } = render(<PetSheet />);
    expect(screen.getByText('💗 Feeling loved')).toBeInTheDocument();
    unmount();
    act(() =>
      usePets.setState({
        pets: [makePet({ id: 'pet-1', last_petted_at: '2026-10-31T08:00:00Z' })],
      }),
    );
    render(<PetSheet />);
    expect(screen.queryByText('💗 Feeling loved')).not.toBeInTheDocument();
  });
});
