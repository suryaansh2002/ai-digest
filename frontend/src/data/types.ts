// Row shapes we read from Supabase (mirrors supabase/migrations/0001_init.sql).
export type Profile = {
  id: string;
  display_name: string;
  character_key: string;
  accent_color: string;
};

export type Room = {
  /** Missing before the additive interactive-object migration. */
  object_contract_version?: 1;
  /** Absent before 0022; partial/unknown modern contracts are invalid for styling. */
  area_theme_contract_version?: 1;
  id: string;
  name: string;
  invite_code: string;
  timezone: string;
  wall_key: string;
  floor_key: string;
  coins: number;
  streak_count: number;
  best_streak: number;
  last_streak_date: string | null;
  house_type_key: string;
  house_type_version: number;
  area_expansion_enabled: boolean;
  /** Both absent only on the pre-0021 schema. Never infer legacy from malformed values. */
  furniture_rotation_enabled?: boolean;
  furniture_contract_version?: 1 | 2;
};

export type Area = {
  /** These fields arrive together on servers with migration 0022. */
  wall_key?: string;
  floor_key?: string;
  theme_revision?: number;
  id: string;
  room_id: string;
  template_key: string;
  name: string;
  starter_slot: number | null;
  created_at: string;
};
export type AreaTemplate = {
  key: string;
  name: string;
  base_price: number;
  pricing_version: number;
  purchasable: boolean;
  display_order: number;
};
export type HouseType = {
  key: string;
  version: number;
  name: string;
  max_total_rooms: number;
  published_at: string | null;
};
export type HouseRule = {
  house_type_key: string;
  house_type_version: number;
  template_key: string;
  starter_count: number;
  max_count: number;
};
export type AreaQuote = {
  room_id: string;
  template_key: string;
  house_type_key: string;
  house_type_version: number;
  total_owned: number;
  template_owned: number;
  max_total_rooms: number;
  max_template_rooms: number | null;
  coins: number;
  pricing_version: number;
  price: number | null;
  purchase_ordinal: number | null;
  affordable: boolean;
  status: string;
};
export type AreaPurchaseBody = {
  p_room: string;
  p_template: string;
  p_name: string;
  p_request_id: string;
  p_expected_price: number;
  p_expected_ordinal: number;
  p_pricing_version: number;
  p_house_type_key: string;
  p_house_type_version: number;
};
export type PendingAreaPurchase = { userId: string; houseId: string; body: AreaPurchaseBody };
export type AreaReceipt = {
  id: string;
  room_id: string;
  area_id: string;
  actor_id: string;
  request_id: string;
  template_key: string;
  requested_name: string;
  coins_paid: number;
};
