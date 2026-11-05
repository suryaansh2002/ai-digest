import type Phaser from 'phaser';

const KEY = 'pet_play_ball';

/** Original pixel drawing; Phaser's built-in palette supplies outline, lime, yellow and white. */
export function petBallTexture(scene: Phaser.Scene): string {
  if (!scene.textures.exists(KEY)) {
    scene.textures.generate(KEY, {
      pixelWidth: 1,
      data: [
        '...CCCC...',
        '..C8888C..',
        '.C882288C.',
        'C88828888C',
        'C88828888C',
        'CBBB22BBBC',
        'CBBBB2BBBC',
        '.CBBB2BBC.',
        '..CBBBBC..',
        '...CCCC...',
      ],
    });
  }
  return KEY;
}

/** Original five-pixel sparkle, sharing the existing yellow/white palette. */
export function petSparkleTexture(scene: Phaser.Scene): string {
  const key = 'pet_catch_sparkle';
  if (!scene.textures.exists(key)) {
    scene.textures.generate(key, {
      pixelWidth: 1,
      data: ['..2..', '.282.', '28882', '.282.', '..2..'],
    });
  }
  return key;
}
