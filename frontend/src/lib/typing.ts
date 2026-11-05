/**
 * True while a text field (or slider, menu or editable area) has the keyboard. The room's walking keys
 * (W, A, S, D, arrows) must not move the avatar then, and must never swallow what is being typed.
 */
export function isTyping(doc: Document = document): boolean {
  const el = doc.activeElement as HTMLElement | null;
  if (!el) return false;
  const editable = el.getAttribute('contenteditable');
  if (el.isContentEditable || (editable !== null && editable !== 'false')) return true;
  return el.tagName === 'INPUT' || el.tagName === 'TEXTAREA' || el.tagName === 'SELECT';
}
