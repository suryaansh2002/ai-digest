/** Lets any screen ask the app shell to switch tab (the shell owns which tab is showing). */
export const OPEN_TAB_EVENT = 'pocket:open-tab';

export function openTab(tab: string) {
  window.dispatchEvent(new CustomEvent(OPEN_TAB_EVENT, { detail: tab }));
}
