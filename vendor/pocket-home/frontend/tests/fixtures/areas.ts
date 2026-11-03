import { useAreas } from '../../src/data/areas';
import type { Area, AreaTemplate, HouseRule, HouseType } from '../../src/data/types';
import { makeProfile, makeRoom } from './room';
import { jsonResponse } from '../support/http';

export const livingId = '00000000-0000-4000-8000-000000000010';
export function makeArea(overrides: Partial<Area> = {}): Area {
  return {
    id: livingId,
    room_id: makeRoom().id,
    template_key: 'living_room',
    name: 'Living room',
    starter_slot: 1,
    created_at: '2026-10-31T00:00:00Z',
    ...overrides,
  };
}
export function areaFixture() {
  const templates: AreaTemplate[] = ['living_room', 'kitchen', 'bedroom', 'bathroom'].map(
    (key, i) => ({
      key,
      name: ['Living room', 'Kitchen', 'Bedroom', 'Bathroom'][i],
      base_price: 200,
      pricing_version: 1,
      purchasable: true,
      display_order: i,
    }),
  );
  const areas = templates.map((t, i) =>
    makeArea({
      id: `00000000-0000-4000-8000-${String(10 + i).padStart(12, '0')}`,
      template_key: t.key,
      name: t.name,
    }),
  );
  const policy: HouseType = {
    key: 'starter_cottage',
    version: 1,
    name: 'Starter cottage',
    max_total_rooms: 6,
    published_at: '2026-10-31T00:00:00Z',
  };
  const rules: HouseRule[] = templates.map((t) => ({
    house_type_key: policy.key,
    house_type_version: 1,
    template_key: t.key,
    starter_count: 1,
    max_count: t.key === 'bedroom' ? 3 : t.key === 'bathroom' ? 2 : 1,
  }));
  return { areas, templates, policy, rules, activeAreaId: livingId, complete: true };
}
export function seedAreas() {
  useAreas.setState({
    ...areaFixture(),
    houseId: makeRoom().id,
    userId: makeProfile().id,
    livingAreaId: livingId,
    status: 'ready',
    scopeId: 'scope-1',
    viewEpoch: 'view-1',
    expansionEnabled: true,
  });
}
export function areaResponse(url: URL): Response | undefined {
  const a = areaFixture();
  if (url.pathname.endsWith('/areas')) return jsonResponse(a.areas);
  if (url.pathname.endsWith('/area_templates')) return jsonResponse(a.templates);
  if (url.pathname.endsWith('/house_types')) return jsonResponse(a.policy);
  if (url.pathname.endsWith('/house_type_rooms')) return jsonResponse(a.rules);
}
