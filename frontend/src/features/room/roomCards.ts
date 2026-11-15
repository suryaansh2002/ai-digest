import type { Area, AreaTemplate, Profile, Room } from '../../data/types';
import type { Item } from '../../data/items';
import type { AreaState } from '../../data/areas';
import type { Connection, PresenceMeta } from '../../data/live';
import { resolveAreaStyle } from '../../data/areaThemeContract';
import { CATALOG_BY_KEY } from '../../game/catalog';

export function roomCards(
  room: Room | null,
  areas: Area[],
  templates: AreaTemplate[],
  items: Item[],
) {
  const ordinals = new Map<string, number>();
  const furnishings = new Map<string, Item[]>();
  for (const item of items) {
    const entry = Object.hasOwn(CATALOG_BY_KEY, item.item_key)
      ? CATALOG_BY_KEY[item.item_key]
      : null;
    if (
      !item.is_placed ||
      !item.area_id ||
      item.room_id !== room?.id ||
      !entry ||
      (entry.kind !== 'furniture' && entry.kind !== 'decor')
    )
      continue;
    const placed = furnishings.get(item.area_id) ?? [];
    placed.push(item);
    furnishings.set(item.area_id, placed);
  }
  return areas.map((area) => {
    const number = (ordinals.get(area.template_key) ?? 0) + 1;
    ordinals.set(area.template_key, number);
    const label =
      templates.find((t) => t.key === area.template_key)?.name ??
      area.template_key.replaceAll('_', ' ');
    const placed = furnishings.get(area.id) ?? [];
    return {
      area,
      description: `${label} ${number}`,
      style: resolveAreaStyle(room, area),
      itemCount: placed.length,
      furniture: [...new Set(placed.map((item) => item.item_key).sort())].slice(0, 3),
    };
  });
}
export type RoomCardSummary = ReturnType<typeof roomCards>[number];

/** Presence describes a selected room only while the current channel is live. */
export function livePartnerRoom(context: {
  room: Room | null;
  profile: Profile | null;
  members: Profile[];
  fromSnapshot: boolean;
  online: boolean;
  connection: Connection;
  partner: PresenceMeta | null;
  areas: AreaState;
}): { areaId: string; name: string } | null {
  const { room, profile, members, fromSnapshot, online, connection, partner, areas } = context;
  if (
    !room ||
    !profile ||
    fromSnapshot ||
    !online ||
    connection !== 'connected' ||
    !partner ||
    partner.user_id === profile.id ||
    !members.some((m) => m.id === partner.user_id) ||
    typeof partner.area_id !== 'string' ||
    !partner.area_id ||
    areas.houseId !== room.id ||
    areas.userId !== profile.id ||
    areas.status !== 'ready' ||
    !areas.complete
  )
    return null;
  const target = areas.areas.find(
    (area) => area.id === partner.area_id && area.room_id === room.id,
  );
  if (!target || (!areas.expansionEnabled && target.id !== areas.livingAreaId)) return null;
  return { areaId: target.id, name: members.find((m) => m.id === partner.user_id)!.display_name };
}
