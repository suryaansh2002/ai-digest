// The maths behind the photo viewer's touch gestures. Kept free of the DOM so it can be tested: the
// component only feeds in pointer positions and applies what comes out.

export type Point = { x: number; y: number };
export type Size = { w: number; h: number };

export const MIN_SCALE = 1;
export const MAX_SCALE = 4;
/** Below this the image counts as "not zoomed" (floating point drift after pinching back). */
export const ZOOMED_ABOVE = 1.02;

export const distance = (a: Point, b: Point) => Math.hypot(a.x - b.x, a.y - b.y);
export const midpoint = (a: Point, b: Point): Point => ({ x: (a.x + b.x) / 2, y: (a.y + b.y) / 2 });
export const clamp = (value: number, min: number, max: number) => Math.min(max, Math.max(min, value));
export const isZoomed = (scale: number) => scale > ZOOMED_ABOVE;

/** New zoom while two fingers move: the scale follows how the distance between them changed. */
export function pinchScale(startScale: number, startDistance: number, distanceNow: number): number {
  if (startDistance <= 0) return startScale;
  return clamp((startScale * distanceNow) / startDistance, MIN_SCALE, MAX_SCALE);
}

/**
 * Keeps a zoomed image from being dragged away from the screen: the picture may only move as far as its
 * overflow beyond the viewing box. `content` is the picture's size at scale 1.
 */
export function clampPan(offset: Point, scale: number, box: Size, content: Size): Point {
  const overflowX = Math.max(0, (content.w * scale - box.w) / 2);
  const overflowY = Math.max(0, (content.h * scale - box.h) / 2);
  // `+ 0` turns a negative zero into 0.
  return { x: clamp(offset.x, -overflowX, overflowX) + 0, y: clamp(offset.y, -overflowY, overflowY) + 0 };
}

export type Tap = { t: number; x: number; y: number };
export const DOUBLE_TAP_MS = 300;
export const DOUBLE_TAP_PX = 32;

/** True when this tap follows the previous one closely enough, and close enough, to be a double tap. */
export function isDoubleTap(previous: Tap | null, now: Tap): boolean {
  if (!previous) return false;
  return now.t - previous.t <= DOUBLE_TAP_MS && Math.hypot(now.x - previous.x, now.y - previous.y) <= DOUBLE_TAP_PX;
}

/** A touch that barely moved and was short is a tap, not the start of a drag. */
export const TAP_MAX_MOVE_PX = 10;
export const TAP_MAX_MS = 300;
export const isTap = (moved: number, durationMs: number) => moved <= TAP_MAX_MOVE_PX && durationMs <= TAP_MAX_MS;

export const DISMISS_DISTANCE_PX = 110;

/** Dragging a not-zoomed photo down, mostly straight down, far enough, closes the viewer. */
export function shouldDismiss(dx: number, dy: number, scale: number): boolean {
  return !isZoomed(scale) && dy >= DISMISS_DISTANCE_PX && Math.abs(dy) > Math.abs(dx) * 1.5;
}

/** The backdrop fades as the photo is dragged down, but never disappears completely. */
export const dismissOpacity = (dy: number) => clamp(1 - Math.max(0, dy) / 400, 0.35, 1);

/** Whether a drag is mostly vertical: the viewer takes those, horizontal ones belong to the swipe between photos. */
export const isMostlyVertical = (dx: number, dy: number) => Math.abs(dy) > Math.abs(dx) * 1.2;

/** The size a photo takes when fitted inside a box without cropping (object-contain). */
export function fittedSize(natural: Size, box: Size): Size {
  if (natural.w <= 0 || natural.h <= 0) return box;
  const k = Math.min(box.w / natural.w, box.h / natural.h);
  return { w: natural.w * k, h: natural.h * k };
}

/** Scale used by the Zoom button (the same step a double pinch would reach comfortably). */
export const BUTTON_ZOOM = 2.5;
