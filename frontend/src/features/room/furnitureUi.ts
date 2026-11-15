import { create } from 'zustand';
export type FurnitureActivity = {
  key: string;
  epoch: string;
  item: string;
  name: string;
  status: 'waiting' | 'approaching' | 'posed';
};
export const useFurnitureUi = create<{ activity: FurnitureActivity | null }>(() => ({
  activity: null,
}));
