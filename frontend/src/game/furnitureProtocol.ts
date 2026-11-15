/** Cooperative, ephemeral seat leases. No wall-clock comparisons or persistent poses. */
export type SeatTarget = {
  item: string;
  spot: string;
  area: string | null;
  epoch: string;
  placement: string;
};
export type SeatClaim = SeatTarget & {
  connection: string;
  user: string;
  seq: number;
  phase: 'approach' | 'posed';
};
export type SeatMember = {
  connection: string;
  user: string;
  version: number;
  active: boolean;
  area: string | null;
  epoch: string;
  claim?: SeatClaim | null;
};
export type SeatCommand = {
  v: 1;
  kind: 'request' | 'arrive' | 'cancel' | 'pulse' | 'hello';
  term: string;
  from: string;
  seq: number;
  target?: SeatTarget;
  claim?: SeatClaim;
};
export type SeatState = {
  v: 1;
  kind: 'state';
  term: string;
  from: string;
  revision: number;
  paused: boolean;
  claims: SeatClaim[];
  reply?: { connection: string; seq: number; error: string };
};
export type SeatMessage = SeatCommand | SeatState;
export type SeatSnapshot = {
  ready: boolean;
  reason: string | null;
  claims: SeatClaim[];
  local: SeatClaim | null;
  waiting: boolean;
  error: string | null;
  term: string;
};
type Lease = { claim: SeatClaim; expires: number; started: number };
const text = (v: unknown, max = 256): v is string =>
  typeof v === 'string' && v.length > 0 && v.length <= max;
const integer = (v: unknown): v is number => Number.isSafeInteger(v) && Number(v) >= 0;
const record = (v: unknown): v is Record<string, unknown> =>
  !!v && typeof v === 'object' && !Array.isArray(v);
export function seatTarget(value: unknown): value is SeatTarget {
  return (
    record(value) &&
    text(value.item) &&
    text(value.spot, 16) &&
    (value.area === null || text(value.area)) &&
    text(value.epoch) &&
    text(value.placement, 1024)
  );
}
export function seatClaim(value: unknown): value is SeatClaim {
  return (
    record(value) &&
    text(value.connection) &&
    text(value.user) &&
    integer(value.seq) &&
    (value.claim === undefined ||
      (value.kind === 'pulse' &&
        seatClaim(value.claim) &&
        value.claim.connection === value.from &&
        value.claim.seq === value.seq &&
        value.claim.phase === 'posed')) &&
    value.seq > 0 &&
    ['approach', 'posed'].includes(String(value.phase)) &&
    seatTarget(value)
  );
}
export function seatMessage(value: unknown): value is SeatMessage {
  if (!record(value) || value.v !== 1 || !text(value.term, 4096) || !text(value.from)) return false;
  if (value.kind === 'state')
    return (
      integer(value.revision) &&
      typeof value.paused === 'boolean' &&
      Array.isArray(value.claims) &&
      value.claims.length <= 2 &&
      value.claims.every(seatClaim) &&
      (value.reply === undefined ||
        (record(value.reply) &&
          text(value.reply.connection) &&
          integer(value.reply.seq) &&
          text(value.reply.error)))
    );
  return (
    ['request', 'arrive', 'cancel', 'pulse', 'hello'].includes(String(value.kind)) &&
    integer(value.seq) &&
    (value.kind !== 'request' || seatTarget(value.target))
  );
}

export class FurnitureCoordinator {
  private members: SeatMember[] = [];
  private term = '';
  private leader = '';
  private revision = -1;
  private leases = new Map<string, Lease>();
  private seen = new Map<string, { seq: number; cancelled: boolean }>();
  private awaiting = new Set<string>();
  private seq = 0;
  private active: number | null = null;
  private target: SeatTarget | null = null;
  private waitingAt: number | null = null;
  private waitingArrival = false;
  private approachAt: number | null = null;
  private error: string | null = null;
  private connected = false;
  private hasState = false;
  private paused = false;
  private reconcileUntil = 0;
  private lastLeader = 0;
  private lastSent = 0;
  private lastPulse = 0;
  private previous = '';
  private suspended = false;

  constructor(
    readonly id: string,
    readonly user: string,
    private options: {
      now: () => number;
      send: (message: SeatMessage) => void;
      valid: (claim: SeatClaim) => boolean;
      changed: (snapshot: SeatSnapshot) => void;
    },
  ) {}
  private now() {
    return this.options.now();
  }
  private eligible() {
    const users = this.members.map((m) => m.user);
    return (
      this.connected &&
      this.members.length <= 2 &&
      this.members.some((m) => m.connection === this.id) &&
      this.members.every((m) => m.version === 1) &&
      new Set(users).size === users.length
    );
  }
  private own() {
    return (
      [...this.leases.values()]
        .map((l) => l.claim)
        .find((c) => c.connection === this.id && c.seq === this.active) ?? null
    );
  }
  private valid(claim: SeatClaim) {
    const member = this.members.find((m) => m.connection === claim.connection);
    return (
      !!member &&
      member.user === claim.user &&
      member.area === claim.area &&
      member.epoch === claim.epoch &&
      this.options.valid(claim)
    );
  }
  snapshot(): SeatSnapshot {
    const compatible = this.members.every((m) => m.version === 1),
      unique = new Set(this.members.map((m) => m.user)).size === this.members.length;
    const ready = this.eligible() && this.hasState && !this.paused;
    return {
      ready,
      reason: ready
        ? null
        : !compatible
          ? 'Your partner needs to refresh the app before sharing furniture.'
          : !unique
            ? 'Close duplicate tabs for this account before using furniture.'
            : 'Connecting furniture interactions…',
      claims: [...this.leases.values()]
        .map((l) => l.claim)
        .sort((a, b) => a.connection.localeCompare(b.connection)),
      local: this.own(),
      waiting: this.waitingAt !== null,
      error: this.error,
      term: this.term,
    };
  }
  private emit() {
    const snapshot = this.snapshot(),
      serialised = JSON.stringify(snapshot);
    if (serialised !== this.previous) {
      this.previous = serialised;
      this.options.changed(snapshot);
    }
  }
  setConnected(connected: boolean) {
    if (!connected) {
      this.cancel();
      this.leases.clear();
      this.hasState = false;
      this.active = null;
      this.members = [];
      this.term = '';
      this.leader = '';
    }
    this.connected = connected;
    this.emit();
  }
  setMembers(members: SeatMember[]) {
    const active = [
      ...new Map(members.filter((m) => m.active).map((m) => [m.connection, m])).values(),
    ].sort((a, b) => a.connection.localeCompare(b.connection));
    const nextTerm = active.map((m) => `${m.connection}:${m.user}:${m.version}`).join('|');
    this.members = active;
    if (!this.eligible()) {
      // Reloading a partner may briefly expose both its old and new connection.
      // Pause grants, but do not eject the other, unambiguous settled holder.
      const preserve =
        this.connected &&
        active.some((m) => m.connection === this.id) &&
        active.every((m) => m.version === 1);
      for (const [id, lease] of this.leases)
        if (
          !preserve ||
          lease.claim.phase !== 'posed' ||
          !this.valid(lease.claim) ||
          active.filter((m) => m.user === lease.claim.user).length !== 1
        )
          this.leases.delete(id);
      if (!this.own()) this.active = null;
      this.waitingAt = null;
      this.approachAt = null;
      this.hasState = false;
      this.suspended = true;
      this.term = nextTerm;
      this.emit();
      return;
    }
    const wasSuspended = this.suspended;
    this.suspended = false;
    if (nextTerm === this.term && !wasSuspended) {
      this.revalidate();
      this.emit();
      return;
    }
    const oldLeader = this.leader,
      own = this.own();
    if (own?.phase !== 'posed') {
      this.active = null;
      this.waitingAt = null;
      this.approachAt = null;
    }
    this.term = nextTerm;
    this.leader = active[0].connection;
    this.revision = -1;
    this.lastLeader = this.now();
    this.hasState = this.id === this.leader;
    this.paused = false;
    this.seen.clear();
    this.awaiting.clear();
    const retained = [...this.leases.values()].filter(
      (l) => l.claim.phase === 'posed' && this.valid(l.claim),
    );
    this.leases.clear();
    for (const lease of retained) this.leases.set(lease.claim.connection, lease);
    if (this.id === this.leader) {
      if (oldLeader !== this.leader) {
        const candidates = [
          ...retained.map((l) => l.claim),
          ...active.flatMap((m) => (m.claim?.phase === 'posed' ? [m.claim] : [])),
        ];
        for (const claim of candidates.sort((a, b) => a.connection.localeCompare(b.connection))) {
          if (
            !this.valid(claim) ||
            [...this.leases.values()].some(
              (l) =>
                l.claim.item === claim.item &&
                l.claim.spot === claim.spot &&
                l.claim.connection !== claim.connection,
            )
          )
            continue;
          this.leases.set(claim.connection, {
            claim,
            expires: this.now() + (claim.connection === this.id ? 12000 : 3000),
            started: this.now(),
          });
          if (claim.connection !== this.id) this.awaiting.add(claim.connection);
        }
      }
      // Presence can lag behind a just-confirmed pose. Ask every peer for its
      // current hold, including peers whose last checkpoint contained no claim.
      for (const member of active)
        if (member.connection !== this.id) this.awaiting.add(member.connection);
      this.paused = this.awaiting.size > 0;
      this.reconcileUntil = this.now() + 3000;
      this.broadcast();
    } else if (this.own()?.phase !== 'posed') this.dispatch('hello', 0);
    if (this.own()?.phase === 'posed') this.dispatch('pulse', this.active!);
    this.emit();
  }
  request(target: SeatTarget): number | false {
    if (!this.snapshot().ready) return false;
    this.error = null;
    this.cancel();
    this.active = ++this.seq;
    this.target = target;
    this.waitingAt = this.now();
    this.waitingArrival = false;
    this.approachAt = null;
    const seq = this.active;
    this.dispatch('request', this.active, target);
    this.emit();
    return seq;
  }
  arrive() {
    const own = this.own();
    if (!own || own.phase !== 'approach' || this.waitingArrival) return;
    this.waitingAt = this.now();
    this.waitingArrival = true;
    this.dispatch('arrive', own.seq);
    this.emit();
  }
  cancel(expected?: SeatTarget, seqExpected?: number) {
    if (seqExpected !== undefined && seqExpected !== this.active) return;
    if (
      expected &&
      (!this.target ||
        !(['item', 'spot', 'area', 'epoch', 'placement'] as const).every(
          (key) => expected[key] === this.target?.[key],
        ))
    )
      return;
    const seq = this.active;
    this.active = null;
    this.target = null;
    this.waitingAt = null;
    this.waitingArrival = false;
    this.approachAt = null;
    if (seq !== null && this.connected && this.term) this.dispatch('cancel', seq);
    this.emit();
  }
  private dispatch(kind: SeatCommand['kind'], seq: number, target?: SeatTarget) {
    const message: SeatCommand = {
      v: 1,
      kind,
      term: this.term,
      from: this.id,
      seq,
      ...(target ? { target } : {}),
      ...(kind === 'pulse' && this.own()?.phase === 'posed' ? { claim: this.own()! } : {}),
    };
    if (this.leader === this.id) this.receive(message);
    else this.options.send(message);
  }
  private broadcast(reply?: SeatState['reply']) {
    this.revision++;
    this.lastSent = this.now();
    this.lastLeader = this.now();
    this.hasState = true;
    this.options.send({
      v: 1,
      kind: 'state',
      from: this.id,
      term: this.term,
      revision: this.revision,
      paused: this.paused,
      claims: [...this.leases.values()].map((l) => l.claim),
      ...(reply ? { reply } : {}),
    });
    this.emit();
  }
  receive(raw: unknown) {
    if (!this.eligible() || !seatMessage(raw) || raw.term !== this.term) return;
    if (raw.kind === 'state') {
      if (raw.from !== this.leader || raw.revision < this.revision || this.id === this.leader)
        return;
      if (
        raw.claims.some((c) => !this.valid(c)) ||
        new Set(raw.claims.map((c) => c.user)).size !== raw.claims.length ||
        new Set(raw.claims.map((c) => `${c.item}:${c.spot}`)).size !== raw.claims.length
      )
        return;
      const retained = raw.paused && this.own()?.phase === 'posed' ? this.own() : null;
      this.leases.clear();
      for (const claim of raw.claims)
        this.leases.set(claim.connection, {
          claim,
          expires: this.now() + 12000,
          started: this.now(),
        });
      if (retained && !this.leases.has(this.id) && this.valid(retained))
        this.leases.set(this.id, {
          claim: retained,
          expires: this.now() + 12000,
          started: this.now(),
        });
      this.revision = raw.revision;
      this.lastLeader = this.now();
      this.hasState = true;
      this.paused = raw.paused;
      if (raw.reply?.connection === this.id && raw.reply.seq === this.active) {
        this.error = raw.reply.error;
        this.active = null;
        this.waitingAt = null;
        this.waitingArrival = false;
      }
      const own = this.own();
      if (own) {
        if (own.phase === 'posed' || !this.waitingArrival) this.waitingAt = null;
        if (own.phase === 'approach' && this.approachAt === null) this.approachAt = this.now();
      }
      if (raw.paused && own?.phase === 'posed') this.dispatch('pulse', own.seq);
      if (raw.claims.some((c) => c.connection === this.id && c.seq !== this.active))
        for (const c of raw.claims.filter((c) => c.connection === this.id && c.seq !== this.active))
          this.dispatch('cancel', c.seq);
      this.emit();
      return;
    }
    if (this.leader !== this.id) return;
    const member = this.members.find((m) => m.connection === raw.from);
    if (!member) return;
    if (raw.kind === 'hello') {
      if (this.awaiting.delete(raw.from)) {
        this.leases.delete(raw.from);
        this.paused = this.awaiting.size > 0;
      }
      this.broadcast();
      return;
    }
    const latest = this.seen.get(raw.from);
    if (latest && raw.seq < latest.seq) return;
    let lease = this.leases.get(raw.from);
    if (
      raw.kind === 'pulse' &&
      raw.claim &&
      this.awaiting.has(raw.from) &&
      !latest?.cancelled &&
      this.valid(raw.claim) &&
      ![...this.leases.values()].some(
        (l) =>
          l.claim.connection !== raw.from &&
          l.claim.item === raw.claim!.item &&
          l.claim.spot === raw.claim!.spot,
      )
    ) {
      lease = { claim: raw.claim, expires: this.now() + 12000, started: this.now() };
      this.leases.set(raw.from, lease);
      this.seen.set(raw.from, { seq: raw.seq, cancelled: false });
    }
    if (raw.kind === 'cancel') {
      this.seen.set(raw.from, { seq: raw.seq, cancelled: true });
      if (lease && lease.claim.seq <= raw.seq) {
        this.leases.delete(raw.from);
        this.awaiting.delete(raw.from);
        this.paused = this.awaiting.size > 0;
        this.broadcast();
      }
      return;
    }
    if (raw.kind === 'request') {
      if (latest?.seq === raw.seq) {
        if (!latest.cancelled) this.broadcast();
        return;
      }
      this.seen.set(raw.from, { seq: raw.seq, cancelled: false });
      this.leases.delete(raw.from);
      const claim: SeatClaim = {
        ...raw.target!,
        connection: raw.from,
        user: member.user,
        seq: raw.seq,
        phase: 'approach',
      };
      let error = this.paused
        ? 'Furniture is reconnecting. Try again.'
        : !this.valid(claim)
          ? 'That furniture changed. Choose it again.'
          : [...this.leases.values()].some(
                (l) => l.claim.item === claim.item && l.claim.spot === claim.spot,
              )
            ? 'This spot is taken.'
            : null;
      if (!raw.seq) error = 'Choose that furniture again.';
      if (error) {
        this.seen.set(raw.from, { seq: raw.seq, cancelled: true });
        this.broadcast({ connection: raw.from, seq: raw.seq, error });
        if (raw.from === this.id) {
          this.error = error;
          this.active = null;
          this.waitingAt = null;
          this.emit();
        }
        return;
      }
      this.leases.set(raw.from, { claim, expires: this.now() + 10000, started: this.now() });
      if (raw.from === this.id) {
        this.waitingAt = null;
        this.approachAt = this.now();
      }
      this.broadcast();
      return;
    }
    if (!lease || lease.claim.seq !== raw.seq || !this.valid(lease.claim)) return;
    if (raw.kind === 'arrive') lease.claim = { ...lease.claim, phase: 'posed' };
    lease.expires = this.now() + (lease.claim.phase === 'posed' ? 12000 : 10000);
    if (this.awaiting.delete(raw.from)) {
      this.paused = this.awaiting.size > 0;
      this.broadcast();
    } else if (raw.kind === 'arrive') {
      if (raw.from === this.id) {
        this.waitingAt = null;
        this.waitingArrival = false;
      }
      this.broadcast();
    }
  }
  private revalidate() {
    let changed = false;
    for (const [id, lease] of this.leases)
      if (!this.valid(lease.claim)) {
        this.leases.delete(id);
        this.awaiting.delete(id);
        changed = true;
      }
    if (changed && this.id === this.leader) {
      this.paused = this.awaiting.size > 0;
      this.broadcast();
    }
  }
  tick() {
    if (!this.eligible()) return;
    const now = this.now();
    this.revalidate();
    if (this.waitingAt !== null && now - this.waitingAt > 2500) {
      this.cancel();
      this.error = 'Furniture did not respond. Try again.';
    }
    const own = this.own();
    if (own?.phase === 'approach' && this.approachAt !== null && now - this.approachAt > 30000) {
      this.cancel();
      this.error = "Can't reach this spot.";
    }
    if (own && now - this.lastPulse >= (own.phase === 'posed' ? 4000 : 2000)) {
      this.lastPulse = now;
      this.dispatch('pulse', own.seq);
    }
    if (this.id === this.leader) {
      let changed = false;
      for (const [id, lease] of this.leases)
        if (
          lease.expires <= now ||
          (lease.claim.phase === 'approach' && now - lease.started > 30000)
        ) {
          this.leases.delete(id);
          this.awaiting.delete(id);
          changed = true;
        }
      if (this.paused && now >= this.reconcileUntil) {
        for (const id of this.awaiting) this.leases.delete(id);
        this.awaiting.clear();
        this.paused = false;
        changed = true;
      }
      if (changed || now - this.lastSent >= 4000) this.broadcast();
    } else if (now - this.lastLeader > 12000) {
      this.leases.clear();
      this.active = null;
      this.waitingAt = null;
      this.hasState = false;
      this.paused = false;
    }
    if (!this.hasState && now - this.lastSent > 1000) {
      this.lastSent = now;
      this.dispatch('hello', 0);
    }
    this.emit();
  }
}
