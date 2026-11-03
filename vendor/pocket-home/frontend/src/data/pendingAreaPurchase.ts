import type { PendingAreaPurchase } from './types';

const key = (userId: string, houseId: string) => `pocket-home.area-purchase.${userId}.${houseId}`;

export function readPendingPurchase(userId: string, houseId: string): PendingAreaPurchase | null {
  try {
    const value = JSON.parse(
      localStorage.getItem(key(userId, houseId)) ?? 'null',
    ) as PendingAreaPurchase | null;
    if (
      !value ||
      value.userId !== userId ||
      value.houseId !== houseId ||
      value.body?.p_room !== houseId ||
      typeof value.body.p_request_id !== 'string' ||
      typeof value.body.p_name !== 'string' ||
      typeof value.body.p_template !== 'string' ||
      !Number.isInteger(value.body.p_expected_price) ||
      !Number.isInteger(value.body.p_expected_ordinal) ||
      !Number.isInteger(value.body.p_pricing_version) ||
      typeof value.body.p_house_type_key !== 'string' ||
      !Number.isInteger(value.body.p_house_type_version)
    )
      return null;
    return value;
  } catch {
    return null;
  }
}

/** Fail closed before spending if the request cannot survive a reload. */
export function persistPendingPurchase(pending: PendingAreaPurchase): boolean {
  try {
    const text = JSON.stringify(pending);
    localStorage.setItem(key(pending.userId, pending.houseId), text);
    return localStorage.getItem(key(pending.userId, pending.houseId)) === text;
  } catch {
    return false;
  }
}

export function removePendingPurchase(pending: PendingAreaPurchase) {
  try {
    if (
      readPendingPurchase(pending.userId, pending.houseId)?.body.p_request_id ===
      pending.body.p_request_id
    )
      localStorage.removeItem(key(pending.userId, pending.houseId));
  } catch {
    /* retry remains safe */
  }
}
