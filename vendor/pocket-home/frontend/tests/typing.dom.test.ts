import { afterEach, expect, it } from 'vitest';
import { isTyping } from '../src/lib/typing';

afterEach(() => {
  document.body.innerHTML = '';
});

function focus(html: string, selector: string) {
  document.body.innerHTML = html;
  (document.querySelector(selector) as HTMLElement).focus();
}

it('is false when nothing, or a button, has focus', () => {
  expect(isTyping()).toBe(false);
  focus('<button id="x">Go</button>', '#x');
  expect(isTyping()).toBe(false);
});

it.each([
  ['a text box', '<input id="x" type="text" />'],
  ['a search box', '<input id="x" type="search" />'],
  ['a slider (it uses the arrow keys)', '<input id="x" type="range" />'],
  ['a text area', '<textarea id="x"></textarea>'],
  ['a menu', '<select id="x"><option>a</option></select>'],
  ['an editable area', '<div id="x" contenteditable="true" tabindex="0"></div>'],
])('is true while %s has focus', (_name, html) => {
  focus(html, '#x');
  expect(isTyping()).toBe(true);
});
