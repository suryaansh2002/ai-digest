import { create } from 'zustand';

/**
 * Tapping your partner's avatar in the room shows a small bar with Wave. `actionViewEpoch` is the scene view in
 * which that tap happened, so a bar from another room or visit can never act here.
 */
export const usePartnerUi = create<{ actionViewEpoch: string | null }>(() => ({
  actionViewEpoch: null,
}));
export const showPartnerActions = (viewEpoch: string) =>
  usePartnerUi.setState({ actionViewEpoch: viewEpoch });
export const hidePartnerActions = () => usePartnerUi.setState({ actionViewEpoch: null });
