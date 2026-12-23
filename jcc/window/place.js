/* Where JARVIS's windows go. Plain sums on plain numbers (screen points), so they can be tested without a screen.
   The app window's rule is the one of jcc/placement.py place(), and it reads the same file (window.json). */
'use strict';

const USUAL = [1280, 860], SMALLEST = [480, 400], ROOM = 24;
const PANEL = { wide: 400, high: 88, tallest: 560, gap: 12 }, BAR = { wide: 640, line: 60, tallest: 460 };
const number = (value, low, high) => (typeof value === 'number' && value >= low && value <= high ? Math.round(value) : null);
const clamp = (value, low, high) => Math.min(Math.max(value, low), Math.max(low, high));

/* saved: what window.json holds. areas: the usable part of each screen, the main one first ({x, y, width, height}). */
function main(saved, areas) {
  saved = saved && typeof saved === 'object' ? saved : {};
  let width = number(saved.width, 200, 10000), height = number(saved.height, 200, 10000);
  let x = number(saved.x, -40000, 40000), y = number(saved.y, -40000, 40000);
  const known = ![width, height, x, y].includes(null), max = saved.max === true;
  let middle = max && Array.isArray(saved.on) && saved.on.length === 2 && saved.on.every(Number.isFinite) ? saved.on : null;
  if (!middle && known) middle = [x + width / 2, y + height / 2];
  const area = (middle && areas.find(a => middle[0] >= a.x && middle[0] < a.x + a.width && middle[1] >= a.y && middle[1] < a.y + a.height)) || areas[0];
  if (!known) {
    const small = area.width < USUAL[0] + 2 * ROOM || area.height < USUAL[1] + 2 * ROOM;
    width = Math.max(Math.min(SMALLEST[0], area.width), Math.min(USUAL[0], area.width - 2 * ROOM));
    height = Math.max(Math.min(SMALLEST[1], area.height), Math.min(USUAL[1], area.height - 2 * ROOM));
    return { x: area.x + Math.floor((area.width - width) / 2), y: area.y + Math.floor((area.height - height) / 2), width, height,
      max: max || (small && !Object.keys(saved).length) };
  }
  width = Math.min(Math.max(width, Math.min(SMALLEST[0], area.width)), area.width);
  height = Math.min(Math.max(height, Math.min(SMALLEST[1], area.height)), area.height);
  return { x: clamp(x, area.x, area.x + area.width - width), y: clamp(y, area.y, area.y + area.height - height), width, height, max };
}

/* The capsule: so far from the right and bottom edges of this screen, and wholly on it. It grows upwards. */
function panel(area, gap, high = PANEL.high) {
  const height = Math.min(clamp(Math.round(high) || PANEL.high, PANEL.high, PANEL.tallest), area.height);
  const [right, bottom] = Array.isArray(gap) && gap.length === 2 ? gap : [PANEL.gap, PANEL.gap];
  return { x: clamp(area.x + area.width - right - PANEL.wide, area.x, area.x + area.width - PANEL.wide),
    y: clamp(area.y + area.height - bottom - height, area.y, area.y + area.height - height), width: PANEL.wide, height };
}
/* ...and the other way round: how far from those edges it was let go. */
const gapOf = (area, box) => [Math.max(0, Math.round(area.x + area.width - box.x - box.width)), Math.max(0, Math.round(area.y + area.height - box.y - box.height))];

/* The Chat bar: in the middle of the screen, its top a little over a fifth of the way down. */
function bar(area, high = BAR.line) {
  const height = clamp(Math.round(high) || BAR.line, BAR.line, BAR.tallest), width = Math.min(BAR.wide, area.width);
  return { x: area.x + Math.floor((area.width - width) / 2), y: Math.min(area.y + Math.round(area.height * 0.22), Math.max(area.y, area.y + area.height - height)), width, height };
}

module.exports = { main, panel, gapOf, bar, PANEL, BAR };
