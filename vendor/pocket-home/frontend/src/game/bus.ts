import type { MovePacket } from './movement';
import type { PetFx, PetsPacket } from './petsNet';

// Tiny typed event bus between the data layer and Phaser. Positions fire ~10x/second, so they
// go through here rather than the React store.
type Events = {
  localMove: MovePacket; // game -> data layer (broadcast to partner)
  remoteMove: MovePacket; // data layer -> game
  localPets: PetsPacket; // game -> data layer (pet host only, ~2 per second)
  remotePets: PetsPacket; // data layer -> game
  localPetFx: PetFx; // game -> data layer: you petted a pet or threw it a ball
  remotePetFx: PetFx; // data layer -> game: your partner did
  welcome: undefined; // data layer -> game: I have just arrived and my partner is already here (#112)
  requestWave: { epoch: string }; // screens -> game: wave to my partner (#112)
  launch: { target: 'games' }; // game -> screens: you tapped a piece of furniture that opens one
  furnitureRequest: { item: string; epoch: string };
  furnitureLeave: { epoch: string };
  objectToggle: { item: string; epoch: string };
  objectNoteFx: { item: string; epoch: string; note: number };
  objectNote: { item: string; epoch: string; note: number };
  objectsOpen: { epoch: string };
};
type Handler<T> = (payload: T) => void;

const handlers: Record<string, Set<Handler<never>>> = {};
export const busListenerCounts = () =>
  Object.fromEntries(Object.entries(handlers).map(([key, set]) => [key, set.size]));

export const bus = {
  on<K extends keyof Events>(event: K, fn: Handler<Events[K]>) {
    const set = (handlers[event] ??= new Set());
    set.add(fn as Handler<never>);
    return () => set.delete(fn as Handler<never>);
  },
  emit<K extends keyof Events>(event: K, payload: Events[K]) {
    handlers[event]?.forEach((fn) => (fn as Handler<Events[K]>)(payload));
  },
};
