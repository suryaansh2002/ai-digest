// Single place for room-size constants. Never hard-code these elsewhere.
export const TILE_SIZE = 16;
export const ROOM_COLS = 16;
export const ROOM_ROWS = 12;
export const WALL_ROWS = 3; // top rows are the wall band; the rest is floor
export const ROOM_W = ROOM_COLS * TILE_SIZE;
export const ROOM_H = ROOM_ROWS * TILE_SIZE;

export const WALK_SPEED = 56; // px per second
export const MOVE_SEND_INTERVAL_MS = 100; // at most ~10 move packets per second
export const HEARTBEAT_MS = 2000; // re-send position even when idle so a joining partner sees us
