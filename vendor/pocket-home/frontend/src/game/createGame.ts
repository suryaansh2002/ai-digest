import Phaser from 'phaser';
import { RoomScene, type RoomSceneData } from './scenes/RoomScene';

export type RoomGame = {
  scene: RoomScene;
  fps: () => number;
  destroy: () => void;
};

/** Boots Phaser inside `parent`. React owns everything around the canvas. */
export function createRoomGame(parent: HTMLElement, data: RoomSceneData): RoomGame {
  const scene = new RoomScene();
  const game = new Phaser.Game({
    type: Phaser.AUTO,
    parent,
    backgroundColor: '#2A2145',
    pixelArt: true, // nearest-neighbour everywhere
    roundPixels: true,
    antialias: false,
    scale: {
      mode: Phaser.Scale.RESIZE,
      width: parent.clientWidth || 256,
      height: parent.clientHeight || 192,
    },
    input: { touch: { capture: true } },
    // All sound uses the app's gesture-scoped engine; Phaser must not allocate another context.
    audio: { noAudio: true },
    scene: [],
  });
  game.scene.add('room', scene, true, data);
  // Mobile orientation events may run before layout. Observe the settled host size
  // and refresh even when Phaser has already recorded the new parent bounds.
  const observer = new ResizeObserver(() => {
    if (!game.isBooted) return;
    const { width, height } = parent.getBoundingClientRect();
    if (width > 0 && height > 0 && (game.scale.width !== width || game.scale.height !== height)) {
      game.scale.getParentBounds();
      game.scale.refresh();
    }
  });
  observer.observe(parent);
  if (import.meta.env.DEV) (window as unknown as { __roomScene?: RoomScene }).__roomScene = scene;
  return {
    scene,
    fps: () => game.loop.actualFps,
    destroy: () => {
      observer.disconnect();
      scene.dispose();
      game.destroy(true);
    },
  };
}
