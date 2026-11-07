import Phaser from 'phaser';
import { bus } from '../bus';
import { characterKeys, characterLayout, characterSheet } from '../characters';
import {
  HEARTBEAT_MS,
  ROOM_COLS,
  ROOM_H,
  ROOM_ROWS,
  ROOM_W,
  TILE_SIZE,
  WALK_SPEED,
  WALL_ROWS,
} from '../config';
import { createAvatarAnims, spriteKey, Avatar } from '../entities/Avatar';
import { buildWalkGrid, isWalkable, pxToTile, tileCentre, type Tile } from '../grid';
import {
  dirFromVector,
  easeToward,
  shouldSendMove,
  stepToward,
  type MovePacket,
} from '../movement';
import { findPath } from '../pathfinding';
import { floorFrame, wallFrame } from '../themes';
import { useLive, type PresenceMeta } from '../../data/live';
import { itemBusy, updateItem, useItems, type Item } from '../../data/items';
import { cancelPlacing, toast, useEdit } from '../../features/decorate/editStore';
import { CATALOG_BY_KEY, type Rotation } from '../catalog';
import { FurnitureLayer, registerItemFrames } from '../entities/FurnitureLayer';
import { createPetAnims, PetsLayer } from '../entities/PetsLayer';
import { isPetHost, petMeta } from '../pets';
import { usePets } from '../../data/pets';
import { hidePetActions, showPetActions, stopThrow, usePetUi } from '../../features/pets/petUi';
import { interactWithPet } from '../../data/pets';
import { beginInteraction } from '../../lib/interaction';
import { captureAudioScope, playInteractionSound, resetAudioScope } from '../../lib/sound';
import { BALL_CLIPS } from '../../lib/audioClips';
import { registerPlacementGuard } from '../placementGuard';
import { useSettings } from '../../lib/settings';
import { isTyping } from '../../lib/typing';
import { FootstepTracker } from '../footsteps';
import { itemRotation, resolveOwnedItemPose, itemDragGrab } from '../itemPose';
import type { PetFx } from '../petsNet';
import { launchAt } from '../interactions';
import { blockedTiles, validatePlacement, type PlacedItem } from '../placement';
import { useAreas } from '../../data/areas';
import { useSession } from '../../data/session';
import { areaItems } from '../areaItems';
import { canMutateHouse } from '../../data/readiness';
import { acceptsAreaMove } from '../areaPresence';
import { loadItemSheets } from '../itemSheets';

export type RoomSceneData = {
  onReady?: () => void;
  me: PresenceMeta;
  wallKey: string;
  floorKey: string;
  areaId: string | null;
  viewEpoch: string;
  livingAreaId: string | null;
  legacy: boolean;
};

const ASSET_BASE = '/assets/limezu';

export class RoomScene extends Phaser.Scene {
  private cfg!: RoomSceneData;
  private grid = buildWalkGrid();
  private tiles: Phaser.GameObjects.Image[] = [];
  private mine!: Avatar;
  private theirs: Avatar | null = null;
  private theirTarget: MovePacket | null = null;
  private theirLastT = 0;
  private peerEpoch: string | undefined;
  private path: Tile[] = [];
  private pathIsLocal = false;
  private footsteps = new FootstepTracker();
  private footstepRequests = 0;
  private keys!: Record<
    'W' | 'A' | 'S' | 'D' | 'UP' | 'LEFT' | 'DOWN' | 'RIGHT',
    Phaser.Input.Keyboard.Key
  >;
  private lastSent: MovePacket | null = null;
  private lastSentAt = 0;
  private cleanups: Array<() => void> = [];
  private furniture!: FurnitureLayer;
  private pets!: PetsLayer;
  private dragId: string | null = null; // placed item being dragged
  private dragOrigin: Tile | null = null;
  private dragPose: { rotation: Rotation; flipped: boolean; version?: number } | null = null;
  private dragGrab: Tile = { x: 0, y: 0 }; // which tile of the item the finger grabbed
  private pointerDown = false;
  private disposed = false;

  constructor() {
    super('room');
  }

  init(data: RoomSceneData) {
    this.disposed = false;
    this.footsteps.reset();
    this.path = [];
    this.pathIsLocal = false;
    this.cfg = data;
  }

  preload() {
    for (const [species, m] of Object.entries(petMeta)) {
      this.load.spritesheet(`pet_${species}`, `/assets/pets/${species}.png`, {
        frameWidth: m.frameW,
        frameHeight: m.frameH,
      });
    }
    loadItemSheets(this);
    this.load.spritesheet('room_builder', `${ASSET_BASE}/room_builder.png`, {
      frameWidth: TILE_SIZE,
      frameHeight: TILE_SIZE,
    });
    for (const key of characterKeys) {
      const layout = characterLayout(key);
      for (const action of ['idle', 'run'] as const) {
        this.load.spritesheet(spriteKey(key, action), characterSheet(key, action), {
          frameWidth: layout.width,
          frameHeight: layout.height,
        });
      }
    }
  }

  create() {
    createAvatarAnims(this);
    registerItemFrames(this);
    createPetAnims(this);
    this.drawRoom(this.cfg.wallKey, this.cfg.floorKey);

    // Start on a tile that depends on the user id, so the two avatars don't spawn on top of each other.
    const slot = this.cfg.me.user_id.charCodeAt(0) % 2;
    const start = tileCentre({ x: slot ? 9 : 6, y: 7 });
    this.mine = new Avatar(
      this,
      start.x,
      start.y,
      this.cfg.me.character_key,
      this.cfg.me.display_name,
      this.cfg.me.accent_color,
    );

    const kb = this.input.keyboard!;
    // enableCapture is off: a captured key gets preventDefault page-wide, which swallowed W, A, S and D (and
    // the arrows) in every text field while the room was on screen. Walking only needs to read the keys.
    this.keys = kb.addKeys('W,A,S,D,UP,LEFT,DOWN,RIGHT', false) as typeof this.keys;
    this.furniture = new FurnitureLayer(this);
    this.pets = new PetsLayer(this);
    this.input.on('pointerdown', this.onPointerDown, this);
    this.input.on('pointermove', this.onPointerMove, this);
    this.input.on('pointerup', this.onPointerUp, this);
    this.input.on('pointerupoutside', this.onPointerUp, this);

    this.fit();
    this.scale.on('resize', this.fit, this);

    this.syncPartner(useLive.getState().partner);
    this.cleanups.push(
      usePetUi.subscribe((next, old) => {
        this.syncReadyBall();
        if (next.openPetId || next.actionPetId || next.throwFor) {
          this.path = [];
          this.pathIsLocal = false;
        }
        if (
          next.openPetId !== old.openPetId ||
          next.actionPetId !== old.actionPetId ||
          next.throwFor !== old.throwFor
        )
          this.footsteps.reset();
      }),
      useSettings.subscribe((settings, old) => {
        if (
          settings.sound !== old.sound ||
          settings.effectsVolume !== old.effectsVolume ||
          settings.footsteps !== old.footsteps
        )
          this.footsteps.reset();
      }),
      useLive.subscribe((s, prev) => {
        if (s.partner !== prev.partner) this.syncPartner(s.partner);
      }),
      bus.on('remoteMove', (p) => this.onRemoteMove(p)),
      bus.on('remotePets', (p) => this.pets.applyRemote(p)),
      bus.on('remotePetFx', (fx) => this.onPetFx(fx)),
      usePets.subscribe((s, prev) => {
        if (s.pets !== prev.pets) this.pets.sync(s.pets);
      }),
      useItems.subscribe((s, prev) => {
        if (s.items !== prev.items || s.pending !== prev.pending) this.onItemsChanged();
      }),
      useEdit.subscribe((s, prev) => {
        if (s.editing !== prev.editing || s.inventoryOpen !== prev.inventoryOpen)
          this.footsteps.reset();
        if (
          s.editing !== prev.editing ||
          s.selectedId !== prev.selectedId ||
          s.placingId !== prev.placingId ||
          s.draft !== prev.draft
        )
          this.onEditChanged();
      }),
      useAreas.subscribe((s, prev) => {
        if (s.activeAreaId !== prev.activeAreaId || s.viewEpoch !== prev.viewEpoch)
          this.setArea(s.activeAreaId, s.viewEpoch, s.livingAreaId, s.status === 'legacy');
      }),
    );
    this.cleanups.push(
      registerPlacementGuard((item) => {
        if (
          this.disposed ||
          item.area_id !== this.cfg.areaId ||
          item.tile_x === null ||
          item.tile_y === null
        )
          return { ok: false, reason: 'Choose a spot in the current room.' };
        return validatePlacement(
          this.placedItems(),
          {
            id: item.id,
            key: item.item_key,
            x: item.tile_x,
            y: item.tile_y,
            rotation: itemRotation(item),
          },
          this.avatarTiles(),
        );
      }),
    );
    this.onItemsChanged();
    const resetSteps = () => this.footsteps.reset();
    document.addEventListener('visibilitychange', resetSteps);
    this.cleanups.push(() => document.removeEventListener('visibilitychange', resetSteps));
    this.pets.sync(usePets.getState().pets);
    this.pets.setVisible(this.cfg.legacy || this.cfg.areaId === this.cfg.livingAreaId);
    this.cfg.onReady?.();
    this.events.once(Phaser.Scenes.Events.SHUTDOWN, () => this.dispose());
    this.events.once(Phaser.Scenes.Events.DESTROY, () => this.dispose());
  }

  /** Drops every outside listener. Safe to call more than once (game.destroy skips SHUTDOWN). */
  dispose() {
    if (this.disposed) return;
    this.disposed = true;
    this.cleanups.forEach((fn) => fn());
    this.cleanups = [];
    this.footsteps.reset();
    resetAudioScope();
    this.scale?.off('resize', this.fit, this);
    this.furniture?.destroy();
    this.pets?.destroy();
  }

  /** Dev/test hook (exposed on window in dev builds only): positions and tile -> screen mapping. */
  debugState() {
    if (!this.mine || !this.pets) return null; // scene still loading
    const cam = this.cameras.main;
    const toScreen = (t: Tile) => {
      const c = tileCentre(t);
      const rect = this.game.canvas.getBoundingClientRect();
      return {
        x: rect.left + (c.x - cam.worldView.x) * cam.zoom,
        y: rect.top + (c.y - cam.worldView.y) * cam.zoom,
      };
    };
    return {
      mine: this.mine.debug(),
      characterResources: {
        textures: this.textures.getTextureKeys().filter((key) => /^char_\d+_(idle|run)$/.test(key))
          .length,
        animations: characterKeys
          .flatMap((key) =>
            ['idle', 'run'].flatMap((action) =>
              ['right', 'up', 'left', 'down'].map((dir) => `${key}_${action}_${dir}`),
            ),
          )
          .filter((key) => this.anims.exists(key)).length,
      },
      footstepRequests: this.footstepRequests,
      readyBall: this.pets.debugReadyBall(),
      theirs: this.theirs && this.theirTarget ? this.theirs.debug() : null,
      tileToScreen: toScreen,
      pets: this.cfg.legacy || this.cfg.areaId === this.cfg.livingAreaId ? this.pets.debug() : [],
      simulatedPets: this.pets.debug(),
      petSimulationSeconds: this.pets.simulatedSeconds,
      areaId: this.cfg.areaId,
      visibleItemIds: this.visibleItems().map((item) => item.id),
      walkable: (tile: Tile) => isWalkable(this.grid, tile.x, tile.y),
      worldToScreen: (wx: number, wy: number) => {
        const rect = this.game.canvas.getBoundingClientRect();
        return {
          x: rect.left + (wx - cam.worldView.x) * cam.zoom,
          y: rect.top + (wy - cam.worldView.y) * cam.zoom,
        };
      },
    };
  }

  /** Called from React when the room's wall/floor change. */
  setThemes(wallKey: string, floorKey: string) {
    if (!this.sys.isActive()) return;
    this.cfg = { ...this.cfg, wallKey, floorKey };
    this.drawRoom(wallKey, floorKey);
  }

  setMe(me: PresenceMeta) {
    this.cfg = { ...this.cfg, me };
    this.mine?.setIdentity(me.character_key, me.display_name, me.accent_color);
  }

  private setArea(
    areaId: string | null,
    viewEpoch: string,
    livingAreaId: string | null,
    legacy: boolean,
  ) {
    if (!this.mine || this.disposed) return;
    hidePetActions();
    this.furniture.setHidden(this.dragId, false);
    this.dragId = null;
    this.dragOrigin = null;
    this.dragPose = null;
    this.pointerDown = false;
    this.path = [];
    this.pathIsLocal = false;
    this.footsteps.reset();
    this.furniture.hideGhost();
    this.furniture.select(null);
    this.cfg = { ...this.cfg, areaId, viewEpoch, livingAreaId, legacy };
    this.theirTarget = null;
    this.theirLastT = 0;
    this.theirs?.destroy();
    this.theirs = null;
    const start = tileCentre({ x: this.cfg.me.user_id.charCodeAt(0) % 2 ? 9 : 6, y: 7 });
    this.mine.x = start.x;
    this.mine.y = start.y;
    this.onItemsChanged();
    this.pets.setVisible(legacy || areaId === livingAreaId);
    this.syncPartner(useLive.getState().partner);
    this.sendMove(true);
  }

  private visibleItems() {
    return areaItems(useItems.getState().items, this.cfg.areaId, this.cfg.legacy);
  }

  private drawRoom(wallKey: string, floorKey: string) {
    this.tiles.forEach((t) => t.destroy());
    this.tiles = [];
    for (let y = 0; y < ROOM_ROWS; y++) {
      for (let x = 0; x < ROOM_COLS; x++) {
        const frame =
          y < WALL_ROWS ? wallFrame(wallKey, x, y, WALL_ROWS) : floorFrame(floorKey, x, y);
        this.tiles.push(
          this.add
            .image(x * TILE_SIZE, y * TILE_SIZE, 'room_builder', frame)
            .setOrigin(0)
            .setDepth(-1000),
        );
      }
    }
  }

  /** Scale the 16x12-tile room to fill the canvas (non-integer zoom is fine: nearest-neighbour). */
  private fit() {
    const { width, height } = this.scale;
    const cam = this.cameras.main;
    cam.setZoom(Math.max(0.5, Math.min(width / ROOM_W, height / ROOM_H)));
    cam.centerOn(ROOM_W / 2, ROOM_H / 2);
    cam.setRoundPixels(true);
  }

  // ---------------------------------------------------------------- input
  private worldTile(pointer: Phaser.Input.Pointer): Tile & { wx: number; wy: number } {
    const p = this.cameras.main.getWorldPoint(pointer.x, pointer.y);
    return { ...pxToTile(p.x, p.y), wx: p.x, wy: p.y };
  }

  private onPointerDown(pointer: Phaser.Input.Pointer) {
    if (this.disposed || usePetUi.getState().openPetId) return;
    this.pointerDown = true;
    if (useEdit.getState().editing) {
      if (canMutateHouse()) this.onEditDown(pointer);
    } else this.onTap(pointer);
  }

  private onPointerMove(pointer: Phaser.Input.Pointer) {
    if (!this.pointerDown || !useEdit.getState().editing) return;
    const t = this.worldTile(pointer);
    if (this.dragId) {
      const item = this.itemById(this.dragId);
      if (item)
        this.updateGhost(
          item.item_key,
          t.x - this.dragGrab.x,
          t.y - this.dragGrab.y,
          this.dragId,
          item.flipped,
          itemRotation(item),
        );
    } else if (useEdit.getState().placingId) {
      this.moveGhostTo(t);
    }
  }

  private onPointerUp() {
    this.pointerDown = false;
    if (!this.dragId) return;
    const id = this.dragId;
    const ghost = useEdit.getState().ghost;
    const origin = this.dragOrigin;
    const version = this.dragPose?.version;
    this.endDrag();
    if (ghost && origin && (ghost.x !== origin.x || ghost.y !== origin.y)) {
      if (ghost.ok) {
        const scope = captureAudioScope();
        const operationId = crypto.randomUUID();
        void updateItem(id, { tile_x: ghost.x, tile_y: ghost.y }, version).then((ok) => {
          if (this.disposed || scope !== captureAudioScope()) return;
          playInteractionSound(ok ? 'edit.move' : 'action.reject', { scope, operationId });
          if (!ok) toast("Couldn't move that. Try again.");
        });
      } else if (ghost.reason) {
        toast(ghost.reason);
        playInteractionSound('action.reject');
      }
    }
  }

  private onTap(pointer: Phaser.Input.Pointer) {
    const target = this.worldTile(pointer);
    const pet = this.pets.hit(target.wx, target.wy);
    if (pet) {
      this.petTapped(pet); // tapping a pet pats it instead of walking
      return;
    }
    const { throwFor, actionViewEpoch } = usePetUi.getState();
    if (
      throwFor &&
      actionViewEpoch === this.cfg.viewEpoch &&
      (this.cfg.legacy || this.cfg.areaId === this.cfg.livingAreaId) &&
      this.pets.has(throwFor)
    ) {
      if (isWalkable(this.grid, target.x, target.y))
        this.throwBall(throwFor, { x: target.x, y: target.y });
      else stopThrow();
      return;
    }
    hidePetActions();
    // Furniture that opens something (a card table opens Mini-games): the tap is for it, not for walking.
    const launch = launchAt(this.placedItems(), target);
    if (launch) {
      bus.emit('launch', { target: launch });
      return;
    }
    if (!isWalkable(this.grid, target.x, target.y)) return;
    const found = findPath(this.grid, pxToTile(this.mine.x, this.mine.y), target);
    if (found) {
      this.path = found.slice(1);
      this.pathIsLocal = true;
    } // first step is the tile we're on
  }

  // ---------------------------------------------------------------- pets

  /** You patted a pet: it reacts here and on your partner's phone, and the action bar offers more. */
  private petTapped(petId: string) {
    const from = { x: this.mine.x, y: this.mine.y };
    if (!this.pets.react(petId, from)) return;
    playInteractionSound('pet.pat');
    showPetActions(petId, this.cfg.viewEpoch);
    this.emitPetFx({ kind: 'pet', pet_id: petId, from });
    void interactWithPet(petId);
  }

  /** You threw a pet a ball: it shows on both phones and the pet runs to it. */
  private throwBall(petId: string, tile: Tile) {
    stopThrow();
    const caught = beginInteraction();
    const from = { x: this.mine.x, y: this.mine.y - TILE_SIZE / 2 };
    if (
      !this.pets.addBall(
        petId,
        tile,
        () => caught('pet.retrieve', BALL_CLIPS.retrieve),
        from,
        () => this.throwerPoint('me'),
      )
    ) {
      toast("Your pet can't reach that spot.");
      playInteractionSound('action.reject');
      return;
    }
    playInteractionSound('pet.throw');
    this.emitPetFx({ kind: 'ball', pet_id: petId, tile, from });
    void interactWithPet(petId);
  }

  private emitPetFx(fx: Pick<PetFx, 'kind' | 'pet_id' | 'tile' | 'from'>) {
    bus.emit('localPetFx', {
      ...fx,
      by: this.cfg.me.user_id,
      t: Date.now(),
      area_id: this.cfg.livingAreaId,
    });
  }

  /** Your partner patted a pet or threw it a ball. */
  private onPetFx(fx: PetFx) {
    if (fx.kind === 'pet') this.pets.react(fx.pet_id, fx.from);
    else if (fx.tile)
      this.pets.addBall(fx.pet_id, fx.tile, undefined, fx.from, () => this.throwerPoint('partner'));
  }

  /** Where a thrower is right now, for the pet bringing their ball back; null if they are not in the pets' room. */
  private throwerPoint(who: 'me' | 'partner'): { x: number; y: number } | null {
    if (!(this.cfg.legacy || this.cfg.areaId === this.cfg.livingAreaId)) return null;
    if (who === 'me') return { x: this.mine.x, y: this.mine.y };
    return this.theirs && this.theirTarget ? { x: this.theirs.x, y: this.theirs.y } : null;
  }

  // ---------------------------------------------------------------- edit mode
  private itemById(id: string | null): Item | undefined {
    return id
      ? useItems
          .getState()
          .items.find(
            (i) =>
              i.id === id && (!i.is_placed || this.visibleItems().some((item) => item.id === i.id)),
          )
      : undefined;
  }

  private placedItems(): PlacedItem[] {
    return this.visibleItems()
      .filter((i) => i.tile_x != null && i.tile_y != null)
      .map((i) => ({
        id: i.id,
        key: i.item_key,
        x: i.tile_x!,
        y: i.tile_y!,
        rotation: itemRotation(i),
      }));
  }

  private avatarTiles(): Tile[] {
    const tiles = [pxToTile(this.mine.x, this.mine.y)];
    if (this.theirs && this.theirTarget) tiles.push(pxToTile(this.theirs.x, this.theirs.y));
    return tiles;
  }

  private onEditDown(pointer: Phaser.Input.Pointer) {
    const edit = useEdit.getState();
    const t = this.worldTile(pointer);
    if (edit.placingId) {
      this.moveGhostTo(t);
      return;
    }
    const id = this.furniture.hit(t.wx, t.wy);
    useEdit.setState({ selectedId: id });
    const item = this.itemById(id);
    if (itemBusy(id)) return;
    if (item && id !== edit.selectedId) playInteractionSound('edit.select');
    if (item && item.tile_x != null && item.tile_y != null) {
      this.dragId = item.id;
      this.dragOrigin = { x: item.tile_x, y: item.tile_y };
      this.dragPose = {
        rotation: itemRotation(item),
        flipped: item.flipped,
        version: item.placement_version,
      };
      this.dragGrab = itemDragGrab(CATALOG_BY_KEY[item.item_key], itemRotation(item), {
        x: t.x - item.tile_x,
        y: t.y - item.tile_y,
      });
      this.updateGhost(
        item.item_key,
        item.tile_x,
        item.tile_y,
        item.id,
        item.flipped,
        itemRotation(item),
      );
      this.furniture.setHidden(item.id, true);
    }
  }

  private endDrag() {
    this.furniture.setHidden(this.dragId, false);
    this.dragId = null;
    this.dragOrigin = null;
    this.dragPose = null;
    this.furniture.hideGhost();
    useEdit.setState({ ghost: null });
    this.onItemsChanged();
  }

  /** Centre the ghost of the item being placed on the tapped tile. */
  private moveGhostTo(t: Tile) {
    const item = this.itemById(useEdit.getState().placingId);
    if (!item) return;
    const pose = { ...item, ...useEdit.getState().draft };
    const fp = resolveOwnedItemPose(CATALOG_BY_KEY[item.item_key], pose).footprint;
    this.updateGhost(
      item.item_key,
      t.x - Math.floor((fp.w - 1) / 2),
      t.y - Math.floor((fp.h - 1) / 2),
      undefined,
      pose.flipped,
      itemRotation(pose),
    );
  }

  private updateGhost(
    key: string,
    x: number,
    y: number,
    excludeId: string | undefined,
    flipped: boolean,
    rotation: Rotation,
  ) {
    const verdict = validatePlacement(
      this.placedItems(),
      { id: excludeId, key, x, y, rotation },
      this.avatarTiles(),
    );
    this.furniture.showGhost(key, x, y, verdict.ok, flipped, rotation);
    useEdit.setState({
      ghost: { x, y, ok: verdict.ok, reason: verdict.ok ? null : verdict.reason },
    });
  }

  private onEditChanged() {
    const { editing, selectedId, placingId } = useEdit.getState();
    if (!editing) {
      if (this.dragId) this.endDrag();
      this.furniture.hideGhost();
      this.furniture.select(null);
      return;
    }
    this.path = [];
    this.pathIsLocal = false;
    hidePetActions();
    this.furniture.select(this.itemById(selectedId) ?? null);
    if (placingId) {
      // Start the ghost on a free spot near the middle so it's visible straight away.
      const item = this.itemById(placingId);
      if (item) {
        const pose = { ...item, ...useEdit.getState().draft };
        const fp = resolveOwnedItemPose(CATALOG_BY_KEY[item.item_key], pose).footprint;
        const spot =
          useEdit.getState().ghost ??
          this.findFreeSpot(item.item_key, fp.w, fp.h, itemRotation(pose));
        this.updateGhost(
          item.item_key,
          spot.x,
          spot.y,
          undefined,
          pose.flipped,
          itemRotation(pose),
        );
      }
    } else if (!this.dragId) {
      this.furniture.hideGhost();
    }
  }

  private findFreeSpot(key: string, w: number, h: number, rotation: Rotation): Tile {
    const def = CATALOG_BY_KEY[key];
    const rows = def.placement === 'wall' ? [0, 1, 2] : [6, 7, 8, 5, 9, 4, 10, 3, 11];
    const placed = this.placedItems();
    for (const y of rows)
      for (const x of [6, 7, 5, 8, 4, 9, 3, 10, 2, 11, 1, 12, 0, 13]) {
        if (validatePlacement(placed, { key, x, y, rotation }, this.avatarTiles()).ok)
          return { x, y };
      }
    return { x: 6, y: def.placement === 'wall' ? 0 : 6 + Math.min(0, h - w) };
  }

  /** Items changed (ours, the partner's, or a re-sync): redraw, rebuild walls, and move avatars off new furniture. */
  private onItemsChanged() {
    const edit = useEdit.getState();
    if (edit.placingId && edit.draft && !itemBusy(edit.placingId)) {
      const item = this.itemById(edit.placingId);
      if (!item || item.is_placed || item.placement_version !== edit.draft.version) {
        cancelPlacing();
        // A confirmed local Place also clears the draft here; only announce external conflicts.
        if (!item?.is_placed) toast('That item changed. Choose it from inventory again.');
      }
    }
    const items = this.visibleItems();
    this.furniture.sync(items);
    this.grid = buildWalkGrid(ROOM_COLS, ROOM_ROWS, WALL_ROWS, blockedTiles(this.placedItems()));
    const livingItems = areaItems(useItems.getState().items, this.cfg.livingAreaId, this.cfg.legacy)
      .filter((i) => i.tile_x !== null && i.tile_y !== null)
      .map((i) => ({
        id: i.id,
        key: i.item_key,
        x: i.tile_x!,
        y: i.tile_y!,
        rotation: itemRotation(i),
      }));
    this.pets?.setGrid(buildWalkGrid(ROOM_COLS, ROOM_ROWS, WALL_ROWS, blockedTiles(livingItems)));
    const { editing, selectedId } = useEdit.getState();
    if (selectedId && !this.itemById(selectedId)) useEdit.setState({ selectedId: null });
    if (editing) this.furniture.select(this.itemById(selectedId) ?? null);
    if (this.dragId) {
      // Conflict rule: the partner moved/removed the thing we're dragging, so cancel gracefully.
      const item = this.itemById(this.dragId);
      const o = this.dragOrigin;
      const pose = this.dragPose;
      if (
        !item ||
        !item.is_placed ||
        (o && (item.tile_x !== o.x || item.tile_y !== o.y)) ||
        (pose &&
          (itemRotation(item) !== pose.rotation ||
            item.flipped !== pose.flipped ||
            (pose.version !== undefined && item.placement_version !== pose.version)))
      )
        this.endDrag();
    }
    if (this.path.some((t) => !isWalkable(this.grid, t.x, t.y))) {
      this.path = [];
      this.pathIsLocal = false;
      this.footsteps.reset();
    }
    this.keepAvatarOnFloor();
    this.mine?.refresh();
  }

  /** If we spawned on top of the partner, step to a nearby free tile so both are visible. */
  private stepAsideFrom(x: number, y: number) {
    const me = this.mine;
    if (Math.hypot(me.x - x, me.y - y) > 8 || this.path.length) return;
    const here = pxToTile(me.x, me.y);
    for (const [dx, dy] of [
      [2, 0],
      [-2, 0],
      [0, 2],
      [0, -2],
      [1, 1],
      [-1, 1],
      [1, -1],
      [-1, -1],
    ]) {
      if (isWalkable(this.grid, here.x + dx, here.y + dy)) {
        this.path = [{ x: here.x + dx, y: here.y + dy }];
        this.pathIsLocal = false;
        return;
      }
    }
  }

  /** If furniture now covers the tile we stand on, step to the nearest free tile. */
  private keepAvatarOnFloor() {
    const me = this.mine;
    if (!me) return;
    const here = pxToTile(me.x, me.y);
    if (isWalkable(this.grid, here.x, here.y)) return;
    for (let r = 1; r < 12; r++) {
      for (let dy = -r; dy <= r; dy++)
        for (let dx = -r; dx <= r; dx++) {
          if (isWalkable(this.grid, here.x + dx, here.y + dy)) {
            const c = tileCentre({ x: here.x + dx, y: here.y + dy });
            me.x = c.x;
            me.y = c.y;
            this.path = [];
            this.pathIsLocal = false;
            this.footsteps.reset();
            return;
          }
        }
    }
  }

  private syncPartner(meta: PresenceMeta | null) {
    if (this.disposed) return;
    const peerArea =
      meta?.area_id ??
      (!useSession.getState().room?.area_expansion_enabled ? this.cfg.livingAreaId : null);
    if (!meta || peerArea !== this.cfg.areaId) {
      // Partner went offline: remove their avatar.
      this.theirs?.destroy();
      this.theirs = null;
      this.theirTarget = null;
      return;
    }
    if (meta.view_epoch !== this.peerEpoch) {
      this.peerEpoch = meta.view_epoch;
      this.theirLastT = 0;
      this.theirTarget = null;
      this.theirs?.setVisible(false);
    }
    if (this.theirs) {
      this.theirs.setIdentity(meta.character_key, meta.display_name, meta.accent_color);
    } else {
      // Hidden until their first position packet arrives.
      this.theirs = new Avatar(
        this,
        -100,
        -100,
        meta.character_key,
        meta.display_name,
        meta.accent_color,
      );
      this.theirs.setVisible(false);
      this.theirLastT = 0;
      this.sendMove(true); // tell them where we are right away
    }
  }

  private onRemoteMove(p: MovePacket) {
    if (this.disposed) return;
    const partner = useLive.getState().partner;
    if (
      !this.theirs ||
      !acceptsAreaMove(p, {
        partner,
        activeAreaId: this.cfg.areaId,
        livingAreaId: this.cfg.livingAreaId,
        expansionEnabled: !!useSession.getState().room?.area_expansion_enabled,
        lastTimestamp: this.theirLastT,
      })
    )
      return;
    this.theirLastT = p.t;
    if (!this.theirTarget) {
      this.theirs.x = p.x;
      this.theirs.y = p.y;
      this.theirs.setVisible(true);
      this.stepAsideFrom(p.x, p.y);
    }
    this.theirTarget = p;
  }

  update(_time: number, deltaMs: number) {
    if (this.disposed) return;
    const dt = Math.min(deltaMs, 100) / 1000;
    this.updateMine(dt);
    this.updateTheirs(dt);
    this.updatePets(dt);
    this.sendMove(false);
  }

  private updatePets(dt: number) {
    this.syncReadyBall();
    const partnerId = useLive.getState().partner?.user_id ?? null;
    this.pets.update(dt, isPetHost(this.cfg.me.user_id, partnerId), this.cfg.me.user_id, (p) =>
      bus.emit('localPets', { ...p, area_id: this.cfg.livingAreaId }),
    );
  }

  private syncReadyBall() {
    const ui = usePetUi.getState();
    const here =
      this.cfg.legacy || (this.cfg.areaId !== null && this.cfg.areaId === this.cfg.livingAreaId);
    const armed =
      ui.throwFor &&
      ui.actionViewEpoch === this.cfg.viewEpoch &&
      here &&
      !ui.openPetId &&
      !useEdit.getState().editing &&
      this.pets?.has(ui.throwFor);
    this.pets?.prepareThrow(armed ? { x: this.mine.x, y: this.mine.y - TILE_SIZE / 2 } : null);
  }

  private updateMine(dt: number) {
    const k = this.keys;
    const inputBlocked =
      useEdit.getState().editing || !!usePetUi.getState().openPetId || isTyping();
    if (inputBlocked) {
      this.path = [];
      this.pathIsLocal = false;
    }
    const kx = inputBlocked
      ? 0
      : Number(k.D.isDown || k.RIGHT.isDown) - Number(k.A.isDown || k.LEFT.isDown);
    const ky = inputBlocked
      ? 0
      : Number(k.S.isDown || k.DOWN.isDown) - Number(k.W.isDown || k.UP.isDown);
    const me = this.mine;
    const deliberate = !!(kx || ky) || this.pathIsLocal;
    let dx = 0;
    let dy = 0;

    if (kx || ky) {
      // Keyboard takes over from tap-to-walk. Free movement, blocked tile by tile.
      this.path = [];
      const len = Math.hypot(kx, ky);
      const step = WALK_SPEED * dt;
      const nx = me.x + (kx / len) * step;
      const ny = me.y + (ky / len) * step;
      if (this.canStand(nx, me.y)) dx = nx - me.x;
      if (this.canStand(me.x + dx, ny)) dy = ny - me.y;
      me.x += dx;
      me.y += dy;
    } else if (this.path.length) {
      const goal = tileCentre(this.path[0]);
      const step = WALK_SPEED * dt;
      const nx = stepToward(me.x, goal.x, step);
      const ny = stepToward(me.y, goal.y, step);
      if (this.canStand(nx, me.y)) dx = nx - me.x;
      if (this.canStand(me.x + dx, ny)) dy = ny - me.y;
      me.x += dx;
      me.y += dy;
      if (me.x === goal.x && me.y === goal.y) this.path.shift();
      if (!dx && !dy) this.path = [];
    }

    me.anim = dx || dy ? 'run' : 'idle';
    me.dir = dirFromVector(dx, dy, me.dir);
    me.refresh();
    const settings = useSettings.getState();
    const petUi = usePetUi.getState();
    const audibleWalk =
      deliberate &&
      this.input.enabled &&
      !inputBlocked &&
      !useEdit.getState().inventoryOpen &&
      settings.sound &&
      settings.footsteps &&
      settings.effectsVolume > 0 &&
      !petUi.openPetId &&
      !petUi.actionPetId &&
      !petUi.throwFor &&
      document.visibilityState !== 'hidden' &&
      !document.querySelector('[role="dialog"], dialog[open]');
    if (this.footsteps.advance(dx, dy, dt, !!audibleWalk)) {
      this.footstepRequests++;
      playInteractionSound('avatar.step');
    }
    if (!this.path.length) this.pathIsLocal = false;
  }

  private canStand(x: number, y: number) {
    const t = pxToTile(x, y);
    return isWalkable(this.grid, t.x, t.y);
  }

  private updateTheirs(dt: number) {
    const them = this.theirs;
    const target = this.theirTarget;
    if (!them || !target) return;
    const ox = them.x;
    const oy = them.y;
    them.x = easeToward(them.x, target.x, dt);
    them.y = easeToward(them.y, target.y, dt);
    const moving = Math.hypot(target.x - them.x, target.y - them.y) > 0.6;
    them.anim = moving ? 'run' : 'idle';
    them.dir = moving ? dirFromVector(them.x - ox, them.y - oy, target.dir) : target.dir;
    them.refresh();
  }

  private sendMove(force: boolean) {
    const now = Date.now();
    const me = this.mine;
    const next = {
      x: Math.round(me.x * 10) / 10,
      y: Math.round(me.y * 10) / 10,
      dir: me.dir,
      anim: me.anim,
    };
    const changed = shouldSendMove(this.lastSent, next, now, this.lastSentAt);
    const heartbeat = now - this.lastSentAt >= HEARTBEAT_MS;
    if (!force && !changed && !heartbeat) return;
    const packet: MovePacket = {
      user_id: this.cfg.me.user_id,
      ...next,
      t: now,
      area_id: this.cfg.areaId,
      view_epoch: this.cfg.viewEpoch,
    };
    this.lastSent = packet;
    this.lastSentAt = now;
    bus.emit('localMove', packet);
  }
}
