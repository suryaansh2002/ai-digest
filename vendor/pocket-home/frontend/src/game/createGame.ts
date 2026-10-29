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
    scale: { mode: Phaser.Scale.RESIZE, width: parent.clientWidth || 256, height: parent.clientHeight || 192 },
    input: { touch: { capture: true } },
    scene: [],
  });
  game.scene.add('room', scene, true, data);
  if (import.meta.env.DEV) (window as unknown as { __roomScene?: RoomScene }).__roomScene = scene;
  return {
    scene,
    fps: () => game.loop.actualFps,
    destroy: () => {
      scene.dispose();
      game.destroy(true);
    },
  };
}
