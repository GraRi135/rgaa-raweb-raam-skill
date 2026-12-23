// probes.js — in-page probes used by render_page.js (--probes, and the hidden-element marking of the DOM dump).
//
// Each export is a self-contained function that runs inside the page (page.evaluate). They read the RENDERED
// page: computed styles, real boxes, computed names. They are the runnable form of references/browser-probes.md.
// Every element they report carries a CSS `selector` (same scheme as scan_html.py) so it can become a finding.
'use strict';

// Shared helpers, injected once per page as window.__a11y.
const HELPERS = () => {
  if (window.__a11y) return;
  const cssPath = (el) => {
    const parts = [];
    for (let n = el; n && n.nodeType === 1 && n.tagName !== 'HTML'; n = n.parentElement) {
      if (n.id && /^[A-Za-z][\w-]*$/.test(n.id) && document.querySelectorAll('#' + CSS.escape(n.id)).length === 1) { parts.unshift('#' + n.id); break; }
      const tag = n.tagName.toLowerCase();
      const same = n.parentElement ? [...n.parentElement.children].filter(c => c.tagName === n.tagName) : [n];
      parts.unshift(same.length > 1 ? `${tag}:nth-of-type(${same.indexOf(n) + 1})` : tag);
    }
    return parts.join(' > ');
  };
  const startTag = (el) => { const h = el.outerHTML || ''; const i = h.indexOf('>'); return (i > 0 ? h.slice(0, i + 1) : h).replace(/\s+/g, ' ').slice(0, 160); };
  const text = (el, n = 60) => (el.innerText || el.value || el.getAttribute('aria-label') || '').replace(/\s+/g, ' ').trim().slice(0, n);
  // Hidden from everyone (and so from assistive technologies): display:none, visibility:hidden, the hidden attribute.
  const cssHidden = (el) => { for (let n = el; n && n.nodeType === 1; n = n.parentElement) { const c = getComputedStyle(n); if (c.display === 'none' || c.visibility === 'hidden' || c.visibility === 'collapse') return true; } return false; };
  // Visually hidden but still exposed (sr-only patterns): not "clipped content".
  const srOnly = (el) => { const r = el.getBoundingClientRect(); const c = getComputedStyle(el); return (r.width <= 2 && r.height <= 2) || c.clip === 'rect(0px, 0px, 0px, 0px)' || /inset\(\s*(50|100)%/.test(c.clipPath || ''); };
  window.__a11y = { cssPath, startTag, text, cssHidden, srOnly };
};

// Mark elements that CSS hides, so the static scanner (which cannot see style sheets) skips them.
// Only the top-most hidden element of a subtree is marked.
const MARK_HIDDEN = () => {
  let n = 0;
  const walk = (el) => {
    for (const c of el.children) {
      const cs = getComputedStyle(c);
      if (cs.display === 'none' || cs.visibility === 'hidden' || cs.visibility === 'collapse') {
        if (!c.hasAttribute('hidden') && !/^(script|style|template|noscript|head|meta|link|title|base)$/i.test(c.tagName)) { c.setAttribute('data-a11y-hidden', 'css'); n++; }
        continue;
      }
      walk(c);
    }
  };
  if (document.body) walk(document.body);
  return n;
};

// Structure, images, names, fields, contrast, widgets: everything that needs no interaction.
const STATIC = () => {
  const A = window.__a11y; const q = s => [...document.querySelectorAll(s)];
  const shown = e => e.offsetWidth > 0 && !A.cssHidden(e);
  const roleOf = e => e.getAttribute('role') || ({ HEADER: 'banner', NAV: 'navigation', MAIN: 'main', FOOTER: 'contentinfo', ASIDE: 'complementary', SEARCH: 'search' })[e.tagName] || e.tagName.toLowerCase();
  const summary = {
    lang: document.documentElement.lang || null, title: document.title,
    landmarks: q('header,nav,main,footer,aside,search,[role=banner],[role=navigation],[role=main],[role=contentinfo],[role=search],[role=complementary]').filter(shown)
      .map(e => ({ role: roleOf(e), name: e.getAttribute('aria-label') || e.getAttribute('aria-labelledby') || '', selector: A.cssPath(e) })),
    headings: q('h1,h2,h3,h4,h5,h6,[role=heading]').filter(shown).map(h => ({ level: +(h.getAttribute('aria-level') || h.tagName[1]), text: A.text(h, 80), selector: A.cssPath(h) })),
    firstLinks: q('a[href]').slice(0, 5).map(a => ({ text: A.text(a), href: a.getAttribute('href') })),
    langChanges: q('[lang]').filter(e => e !== document.documentElement && shown(e)).slice(0, 50).map(e => ({ lang: e.lang, text: A.text(e, 40), selector: A.cssPath(e) })),
  };
  const images = q('img, svg, [role=img], input[type=image], area, canvas').filter(e => !e.closest('svg svg') && shown(e)).map(e => ({
    tag: e.tagName.toLowerCase(), src: (e.currentSrc || e.getAttribute('src') || '').split('/').pop().slice(-60), alt: e.getAttribute('alt'),
    ariaLabel: e.getAttribute('aria-label'), labelledby: e.getAttribute('aria-labelledby'), role: e.getAttribute('role'), ariaHidden: e.getAttribute('aria-hidden'),
    svgTitle: e.tagName.toLowerCase() === 'svg' ? (e.querySelector(':scope > title')?.textContent || null) : undefined,
    inControl: !!e.closest('a,button,[role=button],[role=link]'), w: Math.round(e.getBoundingClientRect().width), h: Math.round(e.getBoundingClientRect().height), selector: A.cssPath(e), element: A.startTag(e) }));
  const nameOf = e => e.computedName ?? (e.getAttribute('aria-label') || (e.getAttribute('aria-labelledby') || '').split(' ').map(i => document.getElementById(i)?.innerText || '').join(' ').trim()
    || e.innerText.trim() || [...e.querySelectorAll('img[alt],svg title')].map(x => x.alt || x.textContent).join(' ').trim() || e.getAttribute('title') || '');
  const controls = q('a[href], button, [role=button], [role=link], input[type=submit], input[type=button], input[type=image], summary').filter(shown).map(e => ({
    tag: e.tagName.toLowerCase(), role: e.computedRole ?? e.getAttribute('role'), name: String(nameOf(e)).replace(/\s+/g, ' ').trim().slice(0, 80), visibleText: A.text(e),
    href: e.getAttribute('href'), target: e.getAttribute('target'), selector: A.cssPath(e), element: A.startTag(e) }));
  const fields = q('input:not([type=hidden]):not([type=submit]):not([type=button]):not([type=reset]):not([type=image]), select, textarea').filter(shown).map(f => ({
    tag: f.tagName.toLowerCase(), type: f.type, labels: [...(f.labels || [])].map(l => A.text(l)), ariaLabel: f.getAttribute('aria-label'), labelledby: f.getAttribute('aria-labelledby'),
    title: f.getAttribute('title'), placeholder: f.placeholder || null, name: f.computedName ?? null, required: f.required || f.getAttribute('aria-required') === 'true',
    describedby: f.getAttribute('aria-describedby'), autocomplete: f.getAttribute('autocomplete'), inGroup: !!f.closest('fieldset,[role=group],[role=radiogroup]'), selector: A.cssPath(f), element: A.startTag(f) }));
  // Contrast from computed styles (3.2). The viewport has been stretched to the page height, so the paint-stack check
  // (text sitting on an image) works for the whole page.
  const rgb = c => (c.match(/[\d.]+/g) || []).map(Number);
  const lum = c => { const [r, g, b] = rgb(c).slice(0, 3).map(v => v / 255).map(v => v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4); return 0.2126 * r + 0.7152 * g + 0.0722 * b; };
  const opaque = c => { const p = rgb(c); return p.length < 4 || p[3] >= 0.99; };
  const bgOf = e => { for (let n = e; n; n = n.parentElement) { const cs = getComputedStyle(n); if (cs.backgroundImage !== 'none') return null; const c = cs.backgroundColor; if (c && c !== 'transparent' && rgb(c).length >= 3 && (rgb(c)[3] === undefined || rgb(c)[3] > 0)) return opaque(c) ? c : null; } return 'rgb(255, 255, 255)'; };
  const unseen = e => { for (let n = e; n; n = n.parentElement) { const c = getComputedStyle(n); if (c.opacity === '0' || c.visibility === 'hidden' || c.display === 'none') return true; } return false; };
  const below = [], unresolved = []; const seen = new Set(); let measured = 0;
  const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  while (walker.nextNode()) {
    const t = walker.currentNode; const e = t.parentElement; if (!t.textContent.trim() || !e || !e.offsetWidth) continue;
    if (/^(SCRIPT|STYLE|NOSCRIPT|OPTION)$/.test(e.tagName) || unseen(e) || A.srOnly(e)) continue;
    const rb = e.getBoundingClientRect(); if (rb.width === 0 || rb.bottom < 0) continue;
    const cs = getComputedStyle(e); const fg = cs.color; const size = parseFloat(cs.fontSize); const bold = parseInt(cs.fontWeight, 10) >= 700; const large = size >= 24 || (bold && size >= 18.5);
    const b = opaque(fg) ? bgOf(e) : null;
    const cx = rb.x + rb.width / 2, cy = rb.y + rb.height / 2; let painted = null;
    if (cx >= 0 && cy >= 0 && cx < innerWidth && cy < innerHeight) painted = document.elementsFromPoint(cx, cy).find(n => !n.contains(e) && !e.contains(n) && (/^(IMG|VIDEO|CANVAS|PICTURE)$/.test(n.tagName) || getComputedStyle(n).backgroundImage !== 'none'));
    const sel = A.cssPath(e); const key = sel + '|' + fg; if (seen.has(key)) continue; seen.add(key);
    if (b === null || painted) { unresolved.push({ text: t.textContent.trim().slice(0, 40), fg, size, bold, over: painted ? painted.tagName.toLowerCase() : 'image or gradient background, or translucent colour', selector: sel }); continue; }
    measured++;
    const L1 = lum(fg), L2 = lum(b); const ratio = (Math.max(L1, L2) + 0.05) / (Math.min(L1, L2) + 0.05);
    if (ratio < (large ? 3 : 4.5)) below.push({ text: t.textContent.trim().slice(0, 40), fg, bg: b, ratio: +ratio.toFixed(2), needed: large ? 3 : 4.5, size, bold, selector: sel, element: A.startTag(e) });
  }
  const widgets = {
    dialogs: q('dialog,[role=dialog],[role=alertdialog]').map(d => ({ open: d.open ?? !d.hidden, name: d.getAttribute('aria-label') || d.getAttribute('aria-labelledby'), modal: d.getAttribute('aria-modal'), selector: A.cssPath(d) })),
    live: q('[aria-live],[role=status],[role=alert],[role=log]').map(e => ({ role: e.getAttribute('role'), live: e.getAttribute('aria-live'), text: A.text(e), selector: A.cssPath(e) })),
    expandables: q('[aria-expanded]').filter(shown).map(e => ({ text: A.text(e, 40), expanded: e.getAttribute('aria-expanded'), controls: e.getAttribute('aria-controls'), selector: A.cssPath(e) })),
  };
  return { summary, images, controls, fields, contrast: { measured, belowThreshold: below.slice(0, 80), unresolved: unresolved.slice(0, 40) }, widgets };
};

// Horizontal overflow (10.11 at 320 px, 10.4 at 200 %) and the elements that cause it.
const OVERFLOW = () => {
  const A = window.__a11y; const de = document.documentElement; const vw = de.clientWidth;
  const offenders = [];
  for (const e of document.body.querySelectorAll('*')) {
    if (A.cssHidden(e) || A.srOnly(e)) continue;
    const r = e.getBoundingClientRect(); if (r.width === 0 || r.height === 0) continue;
    if (r.right > vw + 1 && r.left < vw && ![...e.children].some(c => c.getBoundingClientRect().right > vw + 1)) offenders.push({ selector: A.cssPath(e), element: A.startTag(e), right: Math.round(r.right), width: Math.round(r.width) });
  }
  // Wide tables, code and maps may scroll inside their own container: that is allowed, and they are not offenders
  // when an ancestor scrolls horizontally.
  const scrolls = e => { for (let n = e.parentElement; n && n !== document.body; n = n.parentElement) { const o = getComputedStyle(n).overflowX; if (o === 'auto' || o === 'scroll') return true; } return false; };
  return { viewport: vw, scrollWidth: de.scrollWidth, overflowPx: Math.max(0, de.scrollWidth - vw), horizontalScroll: de.scrollWidth > vw + 1, offenders: offenders.filter(o => !scrolls(document.querySelector(o.selector) || document.body)).slice(0, 15) };
};

// Text cut off by its container (10.4 at 200 %, 10.12 with the WCAG text-spacing values).
const CLIPPED = () => {
  const A = window.__a11y; const out = [];
  for (const e of document.body.querySelectorAll('*')) {
    if (!e.childNodes.length || A.cssHidden(e) || A.srOnly(e)) continue;
    if (![...e.childNodes].some(n => n.nodeType === 3 && n.textContent.trim())) continue;
    const cs = getComputedStyle(e); const cutX = /hidden|clip/.test(cs.overflowX) && e.scrollWidth > e.clientWidth + 2; const cutY = /hidden|clip/.test(cs.overflowY) && e.scrollHeight > e.clientHeight + 2;
    if ((cutX && cs.textOverflow !== 'ellipsis') || cutY || (cutX && cs.textOverflow === 'ellipsis')) out.push({ selector: A.cssPath(e), text: A.text(e, 50), axis: cutX && cutY ? 'both' : cutX ? 'x' : 'y', ellipsis: cs.textOverflow === 'ellipsis' });
  }
  return out.slice(0, 40);
};

// Before the Tab pass: remember how each focusable element looks when it is NOT focused.
const FOCUS_BASELINE = () => {
  const sig = e => { const c = getComputedStyle(e); return [c.outlineStyle, c.outlineWidth, c.outlineColor, c.boxShadow, c.borderTopColor, c.borderBottomColor, c.borderBottomWidth, c.backgroundColor, c.color, c.textDecorationLine].join('|'); };
  window.__a11yFocus = { sig, base: new WeakMap() };
  for (const e of document.querySelectorAll('a[href],button,input,select,textarea,summary,[tabindex],[contenteditable=true],iframe,audio[controls],video[controls]')) window.__a11yFocus.base.set(e, sig(e));
  return true;
};
const FOCUS_STATE = () => {
  const A = window.__a11y; const F = window.__a11yFocus; const e = document.activeElement; if (!e || e === document.body) return null;
  const r = e.getBoundingClientRect(); const c = getComputedStyle(e); const now = F.sig(e); const before = F.base.get(e);
  const names = ['outline-style', 'outline-width', 'outline-color', 'box-shadow', 'border-top-color', 'border-bottom-color', 'border-bottom-width', 'background-color', 'color', 'text-decoration'];
  const changed = before === undefined ? null : now.split('|').map((v, i) => v !== before.split('|')[i] ? names[i] : null).filter(Boolean);
  const outlineVisible = c.outlineStyle !== 'none' && parseFloat(c.outlineWidth) > 0;
  return { selector: A.cssPath(e), element: A.startTag(e), tag: e.tagName.toLowerCase(), role: e.getAttribute('role'), text: A.text(e), x: Math.round(r.x), y: Math.round(r.y), w: Math.round(r.width), h: Math.round(r.height),
    visible: r.width > 0 && r.height > 0, outline: c.outlineStyle + ' ' + c.outlineWidth, changed, indicator: changed === null ? outlineVisible : (changed.length > 0 && (outlineVisible || changed.some(n => !/^outline/.test(n)))) };
};

module.exports = { HELPERS, MARK_HIDDEN, STATIC, OVERFLOW, CLIPPED, FOCUS_BASELINE, FOCUS_STATE,
  TEXT_SPACING_CSS: '* { line-height: 1.5 !important; letter-spacing: 0.12em !important; word-spacing: 0.16em !important; } p { margin-bottom: 2em !important; }' };
