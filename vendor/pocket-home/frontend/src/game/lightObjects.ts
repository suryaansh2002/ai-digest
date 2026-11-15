/** Reviewed #22 anchors in native sprite pixels. Only these seven objects ship in Phase 3. */
export const LIGHT_OBJECTS: Readonly<
  Record<
    string,
    {
      kind: 'lamp' | 'fireplace';
      anchor: readonly [number, number];
      color: number;
      radius: number;
    }
  >
> = {
  lamp_cream: { kind: 'lamp', anchor: [9, 8], color: 0xffe0a0, radius: 23 },
  lamp_blue: { kind: 'lamp', anchor: [8, 9], color: 0xb7dbff, radius: 22 },
  kitchen_tripod_lamp: { kind: 'lamp', anchor: [8, 9], color: 0xffe4ad, radius: 24 },
  lamp_study_tall: { kind: 'lamp', anchor: [8, 9], color: 0xffdf9d, radius: 24 },
  lamp_study_compact: { kind: 'lamp', anchor: [8, 7], color: 0xffe8b6, radius: 20 },
  lamp_wide_shade: { kind: 'lamp', anchor: [8, 9], color: 0xffe4a4, radius: 25 },
  fireplace: { kind: 'fireplace', anchor: [16, 25], color: 0xffbb7f, radius: 28 },
};
export const isLightObject = (key: string) => Object.hasOwn(LIGHT_OBJECTS, key);
