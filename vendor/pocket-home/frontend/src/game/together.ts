import type { SeatClaim } from './furnitureProtocol';

/** What someone is doing on a piece of furniture: sitting on it or sleeping in it. */
export type RestKind = 'sit' | 'sleep';
export type Resting = { item: string; kind: RestKind; area: string | null };
/** I am on the same piece of furniture as my partner. */
export type Together = Resting & { partner: string };

/** Looks up what a piece of furniture offers at its current placement, or null if it no longer matches. */
export type ActionOf = (item: string, placement: string) => RestKind | null;

const posed = (claim: SeatClaim) => claim.phase === 'posed';

/** My own settled seat or bed: only a pose I have actually reached counts, never one I am walking towards. */
export function restingNow(claims: SeatClaim[], me: string, actionOf: ActionOf): Resting | null {
  const mine = claims.find((claim) => claim.user === me && posed(claim));
  if (!mine) return null;
  const kind = actionOf(mine.item, mine.placement);
  return kind ? { item: mine.item, kind, area: mine.area } : null;
}

/**
 * Me and another person both settled on the same piece of furniture (same item, same placement, same area), as
 * two different people. Sitting side by side on a sofa and sharing a double bed both count. Someone still
 * walking over, or a second tab of my own, never does.
 */
export function togetherNow(claims: SeatClaim[], me: string, actionOf: ActionOf): Together | null {
  const mine = claims.find((claim) => claim.user === me && posed(claim));
  const resting = restingNow(claims, me, actionOf);
  if (!mine || !resting) return null;
  const other = claims.find(
    (claim) =>
      claim.user !== me &&
      posed(claim) &&
      claim.item === mine.item &&
      claim.placement === mine.placement &&
      claim.area === mine.area,
  );
  return other ? { ...resting, partner: other.user } : null;
}

/** The result of asking the server for a cosy-time reward (migration 0028). */
export type CosyResult = {
  paid: number;
  reason: 'paid' | 'no_partner' | 'too_soon' | 'daily_cap';
  coins?: number;
  remaining: number;
};

export function cosyResult(value: unknown): CosyResult | null {
  if (!value || typeof value !== 'object') return null;
  const v = value as Record<string, unknown>;
  const reasons = ['paid', 'no_partner', 'too_soon', 'daily_cap'];
  if (typeof v.paid !== 'number' || !Number.isFinite(v.paid) || v.paid < 0) return null;
  if (typeof v.reason !== 'string' || !reasons.includes(v.reason)) return null;
  if (typeof v.remaining !== 'number' || !Number.isFinite(v.remaining)) return null;
  if (v.coins !== undefined && (typeof v.coins !== 'number' || !Number.isFinite(v.coins)))
    return null;
  return {
    paid: v.paid,
    reason: v.reason as CosyResult['reason'],
    coins: v.coins as number | undefined,
    remaining: v.remaining,
  };
}
