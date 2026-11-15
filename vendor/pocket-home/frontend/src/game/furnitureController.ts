import {
  requestFurniturePose,
  confirmFurniturePose,
  releaseFurniturePose,
  useFurniturePoses,
} from '../data/furniturePoses';
import { useLive } from '../data/live';
import { itemBusy, type Item } from '../data/items';
import { furnitureGeometry, type FurnitureGeometry, type FurnitureSpot } from './furnitureSpots';
import type { Avatar } from './entities/Avatar';
import type { SeatClaim, SeatTarget } from './furnitureProtocol';
import { findPath } from './pathfinding';
import { isWalkable, pxToTile, tileCentre, type Tile } from './grid';
import { useFurnitureUi } from '../features/room/furnitureUi';
import { CATALOG_BY_KEY } from './catalog';

type Attempt = {
  key: string;
  connection: string | null;
  seq?: number;
  target: SeatTarget;
  approach: Tile;
  started: boolean;
  arriving: boolean;
};
export class FurnitureInteractionController {
  private attempt: Attempt | null = null;
  private stopped = false;
  private off: () => void;
  constructor(
    private options: {
      mine: Avatar;
      partner: () => Avatar | null;
      items: () => Item[];
      grid: () => number[][];
      epoch: () => string;
      area: () => string | null;
      walk: (path: Tile[]) => void;
      pathEmpty: () => boolean;
      stopWalk: () => void;
      safeFloor: () => void;
      message: (text: string) => void;
    },
  ) {
    this.off = useFurniturePoses.subscribe(() => this.changed());
  }
  private geometry(id: string) {
    const item = this.options.items().find((i) => i.id === id);
    return item && !itemBusy(id) ? furnitureGeometry(item) : null;
  }
  private matches(claim: SeatClaim) {
    return (
      this.attempt &&
      claim.item === this.attempt.target.item &&
      claim.spot === this.attempt.target.spot &&
      claim.placement === this.attempt.target.placement &&
      (this.attempt.seq === undefined || claim.seq === this.attempt.seq) &&
      claim.epoch === this.options.epoch()
    );
  }
  private choose(geometry: FurnitureGeometry, point?: { x: number; y: number }) {
    const claimed = useFurniturePoses.getState().claims;
    const candidates: { spot: FurnitureSpot; approach: Tile; path: Tile[]; distance: number }[] =
      [];
    for (const spot of geometry.spots) {
      if (
        claimed.some(
          (c) =>
            c.item === geometry.item.id &&
            c.spot === spot.id &&
            c.connection !== useFurniturePoses.getState().connection,
        )
      )
        continue;
      for (const approach of spot.approaches) {
        if (!isWalkable(this.options.grid(), approach.x, approach.y)) continue;
        const path = findPath(
          this.options.grid(),
          pxToTile(this.options.mine.x, this.options.mine.y),
          approach,
        );
        if (!path) continue;
        candidates.push({
          spot,
          approach,
          path,
          distance: point ? Math.hypot(spot.x - point.x, spot.y - point.y) : path.length * 16,
        });
        break; // Prefer this spot's primary approach; alternatives are for blocked routes.
      }
    }
    return candidates.sort(
      (a, b) =>
        a.distance - b.distance ||
        a.path.length - b.path.length ||
        a.spot.id.localeCompare(b.spot.id),
    )[0];
  }
  request(itemId: string, point?: { x: number; y: number }) {
    this.cancel(true);
    const live = useFurniturePoses.getState();
    if (!live.ready) {
      this.options.message(live.reason ?? 'Reconnect before using furniture.');
      return;
    }
    const geometry = this.geometry(itemId);
    if (!geometry) {
      this.options.message("This furniture view doesn't have a usable spot yet.");
      return;
    }
    const chosen = this.choose(geometry, point);
    if (!chosen) {
      this.options.message(
        geometry.spots.every((s) => live.claims.some((c) => c.item === itemId && c.spot === s.id))
          ? 'This spot is taken.'
          : "Can't reach this spot.",
      );
      return;
    }
    if (!this.options.mine.canUseFurniture(chosen.spot.pose)) {
      this.options.message('Refresh the app to load the furniture poses.');
      return;
    }
    this.attempt = {
      key: crypto.randomUUID(),
      connection: live.connection,
      target: {
        item: itemId,
        spot: chosen.spot.id,
        area: this.options.area(),
        epoch: this.options.epoch(),
        placement: geometry.fingerprint,
      },
      approach: chosen.approach,
      started: false,
      arriving: false,
    };
    this.activity('waiting');
    const seq = requestFurniturePose(this.attempt.target);
    if (seq === false) {
      this.cancel(true);
      this.options.message('Furniture is reconnecting. Try again.');
    } else if (this.attempt) {
      this.attempt.seq = seq;
      this.changed();
    }
  }
  private activity(status: 'waiting' | 'approaching' | 'posed') {
    if (!this.attempt) return;
    const name =
      CATALOG_BY_KEY[this.geometry(this.attempt.target.item)?.item.item_key ?? '']?.name ??
      'Furniture';
    const previous = useFurnitureUi.getState().activity;
    if (
      previous?.key !== this.attempt.key ||
      previous?.epoch !== this.options.epoch() ||
      previous.item !== this.attempt.target.item ||
      previous.status !== status
    )
      useFurnitureUi.setState({
        activity: {
          key: this.attempt.key,
          epoch: this.options.epoch(),
          item: this.attempt.target.item,
          name,
          status,
        },
      });
  }
  private changed() {
    if (this.stopped || !this.attempt) return;
    const live = useFurniturePoses.getState(),
      claim = live.local;
    if (claim && this.matches(claim)) {
      this.attempt.seq = claim.seq;
      if (claim.phase === 'approach' && !this.attempt.started) {
        const path = findPath(
          this.options.grid(),
          pxToTile(this.options.mine.x, this.options.mine.y),
          this.attempt.approach,
        );
        if (!path) {
          this.cancel(true);
          this.options.message("Can't reach this spot.");
          return;
        }
        this.attempt.started = true;
        // Already standing in the approach tile (for example just after standing up, off-centre): there are no
        // steps left, but the avatar must still walk to the tile's centre or the arrival check would give up.
        this.options.walk(path.length > 1 ? path.slice(1) : [this.attempt.approach]);
        this.activity('approaching');
      } else if (claim.phase === 'posed') {
        this.options.stopWalk();
        const geometry = this.geometry(claim.item);
        const spot = geometry?.spots.find((s) => s.id === claim.spot);
        if (!geometry || !spot) {
          this.cancel(true);
          return;
        }
        this.options.mine.setFurniturePose(this.target(geometry, spot));
        this.activity('posed');
      }
    } else if (!live.waiting && (!live.ready || live.error || this.attempt.started)) {
      const error = live.error;
      this.cancel(true);
      if (error) this.options.message(error);
    }
  }
  private target(geometry: FurnitureGeometry, spot: FurnitureSpot) {
    return {
      item: geometry.item.id,
      placement: geometry.fingerprint,
      spot: spot.id,
      label: spot.pose,
      action: geometry.action,
      x: spot.x,
      y: spot.y,
      flipped: geometry.item.flipped,
      ...(spot.angle ? { angle: spot.angle } : {}),
      depth: geometry.y + geometry.height + 0.1 + spot.y * 0.001,
      labelLift: spot.id === 'B' && ['up', 'down'].includes(spot.facing) ? 8 : 0,
    };
  }
  update() {
    if (this.stopped) return;
    if (this.attempt) {
      const geometry = this.geometry(this.attempt.target.item);
      if (
        this.attempt.target.epoch !== this.options.epoch() ||
        !geometry ||
        geometry.fingerprint !== this.attempt.target.placement ||
        !isWalkable(this.options.grid(), this.attempt.approach.x, this.attempt.approach.y)
      ) {
        this.cancel(true);
      } else if (
        this.attempt.started &&
        !this.attempt.arriving &&
        useFurniturePoses.getState().local?.phase === 'approach'
      ) {
        const goal = tileCentre(this.attempt.approach);
        if (Math.hypot(this.options.mine.x - goal.x, this.options.mine.y - goal.y) < 0.5) {
          this.attempt.arriving = true;
          confirmFurniturePose();
        } else if (this.options.pathEmpty()) {
          this.cancel(true);
          this.options.message("Can't reach this spot.");
        }
      }
    }
    const peer = useLive.getState().partner,
      avatar = this.options.partner();
    if (!avatar) return;
    const claim = useFurniturePoses
      .getState()
      .claims.find(
        (c) =>
          c.user === peer?.user_id &&
          c.phase === 'posed' &&
          c.area === this.options.area() &&
          c.epoch === peer.view_epoch,
      );
    const geometry = claim ? this.geometry(claim.item) : null,
      spot = geometry?.spots.find((s) => s.id === claim?.spot);
    if (claim && geometry && spot && geometry.fingerprint === claim.placement) {
      if (avatar.x < 0 || avatar.y < 0) {
        const approach = spot.approaches.find((t) => isWalkable(this.options.grid(), t.x, t.y));
        if (approach) {
          const p = tileCentre(approach);
          avatar.x = p.x;
          avatar.y = p.y;
        }
      }
      avatar.setVisible(true);
      avatar.setFurniturePose(this.target(geometry, spot));
      avatar.refresh();
    } else {
      avatar.setFurniturePose(null);
      avatar.refresh();
    }
  }
  cancel(immediate = false) {
    const attempt = this.attempt;
    this.attempt = null;
    if (attempt) {
      this.options.stopWalk();
      releaseFurniturePose(attempt.target, attempt.seq, attempt.connection);
    }
    this.options.mine.setFurniturePose(null, immediate);
    this.options.safeFloor();
    if (attempt && useFurnitureUi.getState().activity?.key === attempt.key)
      useFurnitureUi.setState({ activity: null });
  }
  dispose() {
    if (this.stopped) return;
    this.cancel(true);
    this.stopped = true;
    this.off();
  }
}
