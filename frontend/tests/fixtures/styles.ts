import { useAreas } from '../../src/data/areas';
import { useSession } from '../../src/data/session';

/** Add the real 0022 response shape to an already seeded component house. */
export function seedModernStyles() {
  const room = { ...useSession.getState().room!, area_theme_contract_version: 1 as const };
  const areas = useAreas.getState().areas.map((area) => ({
    ...area,
    wall_key: 'wall_default',
    floor_key: 'floor_default',
    theme_revision: 0,
  }));
  useSession.setState({ room });
  useAreas.setState({ areas });
  return { room, areas };
}
