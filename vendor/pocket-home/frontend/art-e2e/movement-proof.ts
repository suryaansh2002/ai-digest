import Phaser from 'phaser';
import { RoomScene } from '../src/game/scenes/RoomScene';
import { useItems, type Item } from '../src/data/items';
import { useEdit } from '../src/features/decorate/editStore';
import { useSettings } from '../src/lib/settings';
import { CHARACTERS } from '../src/game/characters';
import { useAreas } from '../src/data/areas';
import type { FurnitureLayer } from '../src/game/entities/FurnitureLayer';

declare global {
  interface Window {
    movementProof: {
      state: () => { x: number; y: number; anim: string; steps: number; frames: number };
      preferences: (sound: boolean, footsteps: boolean, effectsVolume?: number) => void;
      block: (x: number, y: number, rotation: 0 | 90) => void;
      clear: () => void;
      editing: (value: boolean) => void;
      menu: (value: boolean) => void;
      point: (x: number, y: number) => { x: number; y: number };
      walkable: (x: number, y: number) => boolean;
      dispose: () => void;
      refreshHiddenDrag: () => boolean;
    };
  }
}
class MovementProof extends RoomScene {
  private frames = 0;
  init() {
    super.init({
      me: {
        user_id: '0-proof-owner',
        display_name: 'Local',
        character_key: Object.keys(CHARACTERS)[0],
        accent_color: '#E8527A',
      },
      wallKey: 'wall_default',
      floorKey: 'floor_default',
      areaId: null,
      viewEpoch: 'proof',
      livingAreaId: null,
      legacy: true,
    });
  }
  create() {
    super.create();
    window.movementProof = {
      state: () => {
        const state = this.debugState()!;
        return { ...state.mine, steps: state.footstepRequests, frames: this.frames };
      },
      preferences: (sound, footsteps, effectsVolume = 0.3) =>
        useSettings.setState({ sound, footsteps, effectsVolume }),
      block: (x, y, rotation) => {
        const item: Item = {
          id: 'proof-blocker',
          room_id: 'proof',
          area_id: null,
          item_key: 'sofa_cozy_rose',
          is_placed: true,
          tile_x: x,
          tile_y: y,
          flipped: false,
          rotation,
        };
        useItems.setState({ items: [item], loaded: true });
      },
      clear: () => useItems.setState({ items: [], loaded: true }),
      editing: (editing) => useEdit.setState({ editing }),
      menu: (value) => {
        document.getElementById('proof-menu')?.remove();
        if (value) {
          const menu = document.createElement('div');
          menu.id = 'proof-menu';
          menu.role = 'dialog';
          menu.textContent = 'Modal interaction fixture';
          document.body.append(menu);
        }
      },
      point: (x, y) => this.debugState()!.tileToScreen({ x, y }),
      walkable: (x, y) => this.debugState()!.walkable({ x, y }),
      dispose: () => {
        this.dispose();
        this.dispose();
      },
      refreshHiddenDrag: () => {
        // Arrange an in-progress drag without enabling the save API in this read-only fixture.
        (this as unknown as { dragId: string | null }).dragId = 'proof-blocker';
        (this as unknown as { furniture: FurnitureLayer }).furniture.setHidden(
          'proof-blocker',
          true,
        );
        useAreas.setState({ status: 'legacy', viewEpoch: crypto.randomUUID() });
        return this.children.list.some(
          (node) =>
            node instanceof Phaser.GameObjects.Image &&
            (node.getData('item') as Item | undefined)?.id === 'proof-blocker' &&
            node.visible,
        );
      },
    };
    document.getElementById('status')!.textContent =
      'Ready: real room scene, no backend or audio output';
  }
  update(time: number, dt: number) {
    super.update(time, dt);
    this.frames++;
  }
}
new Phaser.Game({
  type: Phaser.CANVAS,
  width: 512,
  height: 384,
  parent: 'room',
  pixelArt: true,
  roundPixels: true,
  audio: { noAudio: true },
  scene: MovementProof,
});
