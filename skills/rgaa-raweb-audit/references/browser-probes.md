# Probes on the rendered page

The scanner reads markup. The probes read the **rendered** page: computed styles, real focus order, computed names.

## With a shell: one command

```bash
node scripts/render_page.js URL --probes --out p01/        # --click "#accept" for a cookie banner, --storage-state for a login
python3 scripts/build_report.py bootstrap p01.scan.json --url URL --page P01 --probes p01/probes.json > findings.json
```

`p01/probes.json` holds:

| Block | Content | Criteria |
|---|---|---|
| `summary` | lang, title, landmarks, headings, first links, language changes | 8.3, 8.5, 9.1, 9.2, 12.7, 8.7 |
| `images` | every image, SVG and canvas with alt, names, visibility and size | 1.1 to 1.3 |
| `controls`, `fields` | computed accessible name of links, buttons and widgets; label source of each field | 6.2, 7.1, 11.1, 11.9 |
| `contrast` | `measured`, `belowThreshold` (selector, text, colours, ratio, needed), `unresolved` (text over an image or gradient) | 3.2 |
| `focus` | `stops`, `order` (each Tab stop with selector and whether a visible change occurred), `noVisibleIndicator`, `notVisibleWhenFocused` | 10.7, 12.8, 7.3 |
| `reflow320` | viewport, overflow in pixels, `offenders` (widest elements), screenshot `reflow-320.png` | 10.11 |
| `zoom200` | horizontal scroll and `clipped` text at half the viewport width, screenshot `zoom-200.png` | 10.4 |
| `textSpacing` | text clipped only once the WCAG spacing values are applied, screenshot `text-spacing.png` | 10.12 |
| `widgets` | dialogs, live regions, expanded or popup controls | 7.1, 7.4, 7.5 |

`bootstrap --probes` turns the measured blocks into findings: contrast below the threshold and a horizontal scroll at
320 px as NC, the others as `to-verify`. Read `automation-map.md` for how far each one can be trusted. The code of the
probes is `scripts/probes.js`.

## Without a shell: the same probes as snippets

Short JavaScript snippets that return JSON evidence. They run anywhere a page can execute script: Claude in Chrome's
`javascript_tool`, the browser devtools console, or a bookmarklet. Each returns a plain object; keep the result as
evidence and quote elements from it in the report.

Always wrap in `JSON.stringify(...)` when the tool returns strings.

## 1. Page summary (8.x, 9.2, 12.7): lang, title, landmarks, headings, skip link

```js
(() => { const q = s => [...document.querySelectorAll(s)];
const role = e => e.getAttribute('role') || ({HEADER:'banner',NAV:'navigation',MAIN:'main',FOOTER:'contentinfo',ASIDE:'complementary',SEARCH:'search'})[e.tagName] || e.tagName.toLowerCase();
return { lang: document.documentElement.lang, title: document.title,
  landmarks: q('header,nav,main,footer,aside,search,[role=banner],[role=navigation],[role=main],[role=contentinfo],[role=search],[role=complementary]').map(e => ({role: role(e), name: e.getAttribute('aria-label') || e.getAttribute('aria-labelledby') || '', visible: e.offsetWidth > 0})),
  headings: q('h1,h2,h3,h4,h5,h6,[role=heading]').map(h => ({level: h.getAttribute('aria-level') || h.tagName[1], text: h.innerText.trim().slice(0, 80), visible: h.offsetWidth > 0})),
  firstLinks: q('a[href]').slice(0, 5).map(a => ({text: a.innerText.trim().slice(0, 60), href: a.getAttribute('href')})),
  langChanges: q('[lang]').filter(e => e !== document.documentElement).map(e => ({lang: e.lang, text: e.innerText.trim().slice(0, 40)})).slice(0, 50) }; })()
```

## 2. Images and SVG (1.1, 1.2, 1.3)

```js
(() => [...document.querySelectorAll('img, svg, [role=img], input[type=image], area, canvas')].map(e => ({
  tag: e.tagName.toLowerCase(), src: (e.currentSrc || e.getAttribute('src') || '').slice(-60), alt: e.getAttribute('alt'),
  ariaLabel: e.getAttribute('aria-label'), labelledby: e.getAttribute('aria-labelledby'), title: e.getAttribute('title'),
  role: e.getAttribute('role'), ariaHidden: e.getAttribute('aria-hidden'), svgTitle: e.tagName === 'svg' ? (e.querySelector('title')?.textContent || null) : undefined,
  inLink: !!e.closest('a,button'), visible: e.offsetWidth > 0 && getComputedStyle(e).visibility !== 'hidden', w: e.offsetWidth, h: e.offsetHeight })))()
```

## 3. Links and buttons with their computed accessible name (6.1, 6.2, 11.9, 7.1)

Chrome exposes `computedName` / `computedRole` on elements (Chrome 112+); fall back to a manual computation elsewhere.

```js
(() => { const name = e => e.computedName ?? (e.getAttribute('aria-label') || [...(e.getAttribute('aria-labelledby')||'').split(' ')].map(i => document.getElementById(i)?.innerText).join(' ').trim() || e.innerText.trim() || [...e.querySelectorAll('img[alt],svg title')].map(x => x.alt || x.textContent).join(' ').trim() || e.getAttribute('title') || '');
return [...document.querySelectorAll('a[href], button, [role=button], [role=link], input[type=submit], input[type=button], input[type=image], summary')].map(e => ({
  tag: e.tagName.toLowerCase(), role: e.computedRole ?? e.getAttribute('role'), name: name(e).slice(0, 80), visibleText: (e.innerText || e.value || '').trim().slice(0, 60),
  href: e.getAttribute('href'), target: e.getAttribute('target'), tabindex: e.getAttribute('tabindex'), visible: e.offsetWidth > 0 })).filter(x => x.visible); })()
```

Flag: empty `name` (6.2 / 11.9 / 7.1.3), a visible text not contained in the name (6.1.5 / 11.9.2), generic names, `href="#"` with click handlers (7.3).

## 4. Form fields and labels (11.1, 11.2, 11.10, 11.13)

```js
(() => [...document.querySelectorAll('input:not([type=hidden]):not([type=submit]):not([type=button]):not([type=reset]), select, textarea')].map(f => ({
  tag: f.tagName.toLowerCase(), type: f.type, id: f.id, name: f.name, labels: [...(f.labels || [])].map(l => l.innerText.trim().slice(0, 60)),
  ariaLabel: f.getAttribute('aria-label'), labelledby: f.getAttribute('aria-labelledby'), title: f.getAttribute('title'), placeholder: f.placeholder,
  computedName: f.computedName ?? null, required: f.required || f.getAttribute('aria-required') === 'true', invalid: f.getAttribute('aria-invalid'), describedby: f.getAttribute('aria-describedby'),
  autocomplete: f.getAttribute('autocomplete'), inFieldset: !!f.closest('fieldset,[role=group],[role=radiogroup]'), visible: f.offsetWidth > 0 })))()
```

## 5. Focus order and focus visibility (12.8, 12.9, 10.7)

Run, then press Tab repeatedly with the browser's keyboard tool and take a screenshot every few presses: the
script records what receives focus and whether its focus style differs from its blurred style.

```js
(() => { window.__focusLog = []; document.addEventListener('focusin', ev => { const e = ev.target; const r = e.getBoundingClientRect();
  const cs = getComputedStyle(e); window.__focusLog.push({ tag: e.tagName.toLowerCase(), text: (e.innerText || e.value || e.getAttribute('aria-label') || '').trim().slice(0, 50), x: Math.round(r.x), y: Math.round(r.y),
  outline: cs.outlineStyle + ' ' + cs.outlineWidth + ' ' + cs.outlineColor, boxShadow: cs.boxShadow, visible: r.width > 0 && r.height > 0 }); }, true); return 'focus logging started: press Tab, then read window.__focusLog'; })()
```

Read it later with `JSON.stringify(window.__focusLog)`. A sequence that jumps around the page, or an element whose
outline is `none 0px` with `boxShadow: none`, is evidence for 12.8 and 10.7; being unable to leave a component with
Tab or Escape is 12.9.

## 6. Text contrast from computed styles (3.2)

Samples every visible text node's colour against the nearest opaque ancestor background colour. Text over a
background image, or in an absolutely positioned block with no opaque ancestor (typical header over a hero), is
returned separately as unresolved: measure those on a screenshot. Confirm every low ratio with a contrast tool.

```js
(() => { const lum = c => { const [r,g,b] = c.match(/\d+(\.\d+)?/g).slice(0,3).map(v => v/255).map(v => v <= 0.03928 ? v/12.92 : ((v+0.055)/1.055)**2.4); return 0.2126*r+0.7152*g+0.0722*b; };
const bg = e => { for (let n = e; n; n = n.parentElement) { const cs = getComputedStyle(n); if (cs.backgroundImage !== 'none') return null; const c = cs.backgroundColor; if (c && !/rgba\(\d+, \d+, \d+, 0\)/.test(c) && c !== 'transparent') return c; } return null; };
const hiddenUp = e => { for (let n = e; n; n = n.parentElement) { const c = getComputedStyle(n); if (c.opacity === '0' || c.visibility === 'hidden' || c.display === 'none' || (c.overflow !== 'visible' && n.offsetHeight === 0) || (c.clipPath && c.clipPath !== 'none' && /inset\(\s*(50|100)%/.test(c.clipPath))) return true; } return false; };
const out = [], unresolved = []; const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT); // run at the top of the page, then scroll and run again: the paint-stack check only works inside the viewport
while (walker.nextNode()) { const t = walker.currentNode; if (!t.textContent.trim() || !t.parentElement || !t.parentElement.offsetWidth) continue; const e = t.parentElement; const cs = getComputedStyle(e);
  if (hiddenUp(e)) continue; const rb = e.getBoundingClientRect(); if (rb.right < 0 || rb.bottom < 0 || rb.width === 0) continue; const fg = cs.color, b = bg(e);
  const size = parseFloat(cs.fontSize), bold = parseInt(cs.fontWeight) >= 700; const large = size >= 24 || (bold && size >= 18.5);
  const cx = rb.x + rb.width / 2, cy = rb.y + rb.height / 2; let painted = null;
  if (cx >= 0 && cy >= 0 && cx < innerWidth && cy < innerHeight) { const stack = document.elementsFromPoint(cx, cy); painted = stack.find(n => !n.contains(e) && (/^(IMG|VIDEO|CANVAS|SVG|PICTURE)$/.test(n.tagName) || getComputedStyle(n).backgroundImage !== 'none')); }
  if (b === null || painted) { unresolved.push({text: t.textContent.trim().slice(0, 40), fg, size, bold, over: painted ? painted.tagName.toLowerCase() + (painted.className ? '.' + String(painted.className).slice(0, 30) : '') : 'no opaque ancestor'}); continue; }
  const L1 = lum(fg), L2 = lum(b); const ratio = (Math.max(L1,L2)+0.05)/(Math.min(L1,L2)+0.05); if (ratio < (large ? 3 : 4.5)) out.push({text: t.textContent.trim().slice(0, 40), fg, bg: b, ratio: +ratio.toFixed(2), size, bold}); }
return {belowThreshold: out.slice(0, 60), onImageOrUnresolved: unresolved.slice(0, 40), note: 'onImageOrUnresolved: text over a background image or with no opaque ancestor colour (absolutely positioned headers, heroes): measure on a screenshot with a contrast tool'}; })()
```

## 7. Reflow and zoom (10.4, 10.11)

With the browser at 320 px wide (or 400 % zoom): `({scrollWidth: document.documentElement.scrollWidth, clientWidth: document.documentElement.clientWidth, overflow: document.documentElement.scrollWidth > document.documentElement.clientWidth + 1})` — horizontal overflow is 10.11 evidence. Text at 200 %: compare `document.body.innerText.length` before and after zoom; clipped or overlapping text is checked on screenshots.

## 8. Content on hover or focus, dialogs, live regions (10.13, 7.1, 7.5)

```js
(() => ({ dialogs: [...document.querySelectorAll('dialog,[role=dialog],[role=alertdialog]')].map(d => ({open: d.open ?? !d.hidden, name: d.getAttribute('aria-label') || d.getAttribute('aria-labelledby'), modal: d.getAttribute('aria-modal')})),
  live: [...document.querySelectorAll('[aria-live],[role=status],[role=alert],[role=log]')].map(e => ({role: e.getAttribute('role'), live: e.getAttribute('aria-live'), text: e.innerText.trim().slice(0, 60)})),
  titles: [...document.querySelectorAll('[title]')].filter(e => e.offsetWidth > 0).length, expandables: [...document.querySelectorAll('[aria-expanded]')].map(e => ({text: e.innerText.trim().slice(0, 40), expanded: e.getAttribute('aria-expanded'), controls: e.getAttribute('aria-controls')})) }))()
```

## 9. Whole rendered DOM for the scanner

`'<!DOCTYPE html>\n' + document.documentElement.outerHTML` — save it to a file and run `scan_html.py` on it when a
shell is available. Pages behind a login or after a cookie banner can only be captured this way or through the
browser's own reading tools.
