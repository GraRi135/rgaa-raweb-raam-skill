#!/usr/bin/env node
// render_page.js — open a page in a real browser (Playwright / Chromium) and collect evidence the static
// scanner cannot produce.
//
//   node render_page.js URL > page.html                rendered DOM; elements hidden by CSS are marked
//                                                      (data-a11y-hidden) so scan_html.py skips them
//   node render_page.js URL --probes [--out dir]       run the rendered-page probes: structure, images, names,
//                                                      form labels, text contrast, focus visibility, reflow at
//                                                      320 px, 200 % zoom, text spacing → JSON (stdout, or dir/probes.json)
//   node render_page.js URL --tab-order                sequence of focused elements (12.8, 12.9)
//   node render_page.js URL --zoom 200 --screenshot z.png     page at 200 % (10.4)
//   node render_page.js URL --mobile --screenshot m.png       phone viewport
//   node render_page.js --annotate findings.json --out shots/ one clipped screenshot per finding
//   node render_page.js --print report.html --pdf report.pdf  print an HTML report to tagged A4 PDF
//
// Getting past a cookie banner or a login, for every mode that loads a page:
//   --click "SELECTOR[,SELECTOR]"   click these after load (accept or refuse the cookie banner, open a menu)
//   --storage-state state.json      start with saved cookies / localStorage (a Playwright storage state: log in
//                                   once with `npx playwright codegen --save-storage=state.json URL`)
// Other options: --wait ms (after load, default 1000), --width px, --height px, --margin px (annotate),
//                --raw (do not mark hidden elements in the DOM dump).
//
// Requires Playwright (npm i playwright, then npx playwright install chromium) or a pre-installed browser;
// set PLAYWRIGHT_CHROMIUM_PATH to a Chrome/Chromium binary if auto-detection fails.
'use strict';
const fs = require('fs');
const path = require('path');
const P = require('./probes.js');

const args = process.argv.slice(2);
const VALUE_OPTS = new Set(['--wait', '--width', '--height', '--zoom', '--screenshot', '--annotate', '--out', '--print', '--pdf', '--margin', '--click', '--storage-state']);
const opt = (name, def) => { const i = args.indexOf(name); return i >= 0 ? args[i + 1] : def; };
const flag = name => args.includes(name);
const url = args.find((a, i) => !a.startsWith('--') && !(i > 0 && VALUE_OPTS.has(args[i - 1])));
for (const k of ['--wait', '--width', '--height', '--zoom', '--margin']) {
  const v = opt(k, null);
  if (v !== null && (v === undefined || isNaN(+v))) { console.error(`${k} expects a number, got ${JSON.stringify(v)}`); process.exit(2); }
}
if (!url && !opt('--annotate') && !opt('--print')) {
  console.error('usage: render_page.js <url> [--probes [--out dir]] [--tab-order] [--zoom pct] [--mobile] [--screenshot file] [--click sel] [--storage-state file]\n' +
    '       render_page.js --annotate findings.json --out dir | --print report.html --pdf report.pdf');
  process.exit(2);
}
const WIDTH = +opt('--width', 1280), HEIGHT = +opt('--height', 900), WAIT = +opt('--wait', 1000);
const toUrl = (u, base) => /^[a-z][a-z0-9+.-]*:/i.test(u) ? u : 'file://' + path.resolve(base || process.cwd(), u);

async function launch(pw) {
  const o = {};
  if (process.env.PLAYWRIGHT_CHROMIUM_PATH) o.executablePath = process.env.PLAYWRIGHT_CHROMIUM_PATH;
  return pw.chromium.launch(o);
}
function contextOptions(extra) {
  const o = Object.assign({ viewport: { width: WIDTH, height: HEIGHT } }, extra || {});
  const state = opt('--storage-state', null);
  if (state) {
    if (!require('fs').existsSync(state)) { console.error(`--storage-state: file not found: ${state} (save one with Playwright: context.storageState({ path: 'state.json' }) after logging in)`); process.exit(2); }
    o.storageState = state;
  }
  return o;
}
// Load a page and apply the --click preparation (cookie banner, menu).
async function open(page, target, wait) {
  await page.goto(target, { waitUntil: 'networkidle', timeout: 60000 }).catch(e => console.error('goto:', e.message.split('\n')[0]));
  await page.waitForTimeout(wait === undefined ? WAIT : wait);
  for (const sel of String(opt('--click', '') || '').split(',').map(s => s.trim()).filter(Boolean)) {
    await page.click(sel, { timeout: 5000 }).catch(e => console.error(`--click ${sel}: ${e.message.split('\n')[0]}`));
    await page.waitForTimeout(400);
  }
  await page.evaluate(P.HELPERS);
}

// ---------------------------------------------------------------- annotate
// Draw a red outline around the element and a devtools-style badge with its start tag, then return the clip box.
const OVERLAY = ({ sel, badgeText }) => {
  const el = document.querySelector(sel); if (!el) return null;
  el.scrollIntoView({ block: 'center', inline: 'nearest' });
  const r = el.getBoundingClientRect(); if (r.width === 0 && r.height === 0) return { hidden: true };
  document.querySelectorAll('.__a11y_overlay').forEach(n => n.remove());
  const sx = window.scrollX, sy = window.scrollY;
  const box = document.createElement('div'); box.className = '__a11y_overlay';
  box.style.cssText = 'position:absolute;z-index:2147483646;pointer-events:none;border:3px solid #d0021b;box-shadow:0 0 0 2px #fff;border-radius:2px;left:' + (r.left + sx - 3) + 'px;top:' + (r.top + sy - 3) + 'px;width:' + (r.width + 3) + 'px;height:' + (r.height + 3) + 'px;';
  const badge = document.createElement('div'); badge.className = '__a11y_overlay'; badge.textContent = badgeText;
  badge.style.cssText = 'position:absolute;z-index:2147483647;pointer-events:none;font:12px/1.4 Menlo,Consolas,monospace;color:#fff;background:#1f1f1f;border:2px solid #d0021b;padding:2px 6px;max-width:' + Math.max(260, Math.min(640, r.width + 200)) + 'px;white-space:pre-wrap;word-break:break-all;left:' + Math.max(4, r.left + sx - 3) + 'px;top:0;';
  document.body.appendChild(box); document.body.appendChild(badge);
  // Place the badge entirely outside the outlined element: above it when there is room, else below it.
  const bh = badge.getBoundingClientRect().height;
  const above = (r.top + sy) > bh + 8;
  badge.style.top = (above ? (r.top + sy - bh - 6) : (r.top + sy + r.height + 8)) + 'px';
  const b = badge.getBoundingClientRect();
  const top = Math.min(r.top, b.top) + sy, left = Math.min(r.left, b.left) + sx, right = Math.max(r.right, b.right) + sx, bottom = Math.max(r.bottom, b.bottom) + sy;
  return { x: left, y: top, w: right - left, h: bottom - top, pageW: document.documentElement.scrollWidth, pageH: document.documentElement.scrollHeight };
};

async function annotate(pw) {
  const file = opt('--annotate'); const outDir = opt('--out', 'screenshots'); const margin = +opt('--margin', 60);
  fs.mkdirSync(outDir, { recursive: true });
  const data = JSON.parse(fs.readFileSync(file, 'utf8'));
  const findings = Array.isArray(data) ? data : (data.findings || []);
  const browser = await launch(pw);
  const ctx = await browser.newContext(contextOptions());
  const page = await ctx.newPage(); let current = null; let done = 0, skipped = 0;
  const list = v => (Array.isArray(v) ? v : [v]);
  for (const f of findings) {
    if (!f.url || !f.selector) { skipped++; continue; }
    try {
      // A "url" without a scheme is a local HTML file, relative to the findings file.
      const pageUrl = toUrl(f.url, path.dirname(path.resolve(file)));
      if (current !== pageUrl) { await open(page, pageUrl, +opt('--wait', 800)); current = pageUrl; }
      // Optional per-finding preparation: "hover", "click" (selector or list) and "focus" + "press" (default Enter)
      // open a menu, tab or accordion before the element is outlined; "wait" (ms, default 400) lets transitions finish.
      // The page is reloaded for the next finding so the preparation does not leak.
      const pause = f.wait != null ? +f.wait : 400; const notes = [];
      const step = async (what, fn) => { try { await fn(); } catch (e) { notes.push(`${what}: ${e.message.split('\n')[0]}`); } await page.waitForTimeout(pause); };
      if (f.hover) { for (const c of list(f.hover)) await step('hover failed on ' + c, () => page.hover(c, { timeout: 5000 })); current = null; }
      if (f.click) { for (const c of list(f.click)) await step('click failed on ' + c, () => page.click(c, { timeout: 5000 })); current = null; }
      if (f.focus) { await step('focus failed on ' + f.focus, () => page.focus(f.focus, { timeout: 5000 })); for (const k of list(f.press || 'Enter')) await step('press ' + k, () => page.keyboard.press(k)); current = null; }
      if (notes.length) f.screenshot_note = notes.join('; ');
      const m = f.margin != null ? +f.margin : margin;
      const badge = f.badge || (f.element ? String(f.element).slice(0, 160) : f.selector);
      const box = await page.evaluate(OVERLAY, { sel: f.selector, badgeText: badge });
      if (!box || box.hidden) { f.screenshot_note = box ? 'element not visible (hidden or zero size)' : 'selector not found on the rendered page'; skipped++; continue; }
      const x = Math.max(0, box.x - m), y = Math.max(0, box.y - m);
      const w = Math.min(box.pageW - x, box.w + 2 * m), h = Math.min(box.pageH - y, box.h + 2 * m);
      const name = (f.id || ('finding-' + (done + 1))).replace(/[^A-Za-z0-9_-]+/g, '-') + '.png';
      const target = path.resolve(outDir, name);
      await page.screenshot({ path: target, fullPage: true, clip: { x, y, width: Math.max(w, 40), height: Math.max(h, 40) } });
      f.screenshot = path.relative(path.dirname(path.resolve(file)), target); if (!notes.length) delete f.screenshot_note; done++;
      await page.evaluate(() => document.querySelectorAll('.__a11y_overlay').forEach(n => n.remove()));
    } catch (e) { f.screenshot_note = 'screenshot failed: ' + e.message.split('\n')[0]; skipped++; }
  }
  await browser.close();
  const outFile = /\.annotated\.json$/.test(file) ? file : file.replace(/\.json$/, '') + '.annotated.json';
  fs.writeFileSync(outFile, JSON.stringify(data, null, 1));
  console.log(`annotated ${done} finding(s), skipped ${skipped}; wrote ${outFile}`);
}

// ---------------------------------------------------------------- print
async function printPdf(pw) {
  const html = path.resolve(opt('--print')); const pdf = opt('--pdf', html.replace(/\.html?$/, '') + '.pdf');
  const browser = await launch(pw); const page = await browser.newPage();
  await page.goto('file://' + html, { waitUntil: 'load' }); await page.emulateMedia({ media: 'print' });
  await page.pdf({ path: pdf, format: 'A4', printBackground: true, tagged: true, outline: true, margin: { top: '18mm', bottom: '18mm', left: '16mm', right: '16mm' },
    displayHeaderFooter: true, headerTemplate: '<span></span>', footerTemplate: '<div style="font:9px sans-serif;width:100%;text-align:center;color:#555"><span class="pageNumber"></span> / <span class="totalPages"></span></div>' });
  await browser.close(); console.log('wrote ' + pdf);
}

// ---------------------------------------------------------------- tab order and focus visibility
async function tabPass(page, max) {
  await page.evaluate(P.FOCUS_BASELINE);
  const order = []; let repeats = 0, note = null;
  for (let i = 0; i < max; i++) {
    await page.keyboard.press('Tab');
    const info = await page.evaluate(P.FOCUS_STATE);
    if (!info) break;
    const sig = info.selector + '|' + info.x + '|' + info.y;
    // Composite controls (date inputs, media players) keep document.activeElement while Tab moves inside them.
    if (order.length && order[order.length - 1].__sig === sig) {
      if (++repeats >= 8) { note = 'focus stayed on the same element for 8 Tab presses: possible keyboard trap, check 12.9 by hand'; break; }
      continue;
    }
    repeats = 0;
    if (order.length && order[0].__sig === sig) break; // cycled back to the start
    if (order.length > 2 && order.some(o => o.__sig === sig)) { note = 'loop detected: possible keyboard trap or repeated focus'; break; }
    info.__sig = sig; order.push(info);
  }
  order.forEach(o => delete o.__sig);
  return { order, note };
}

// ---------------------------------------------------------------- probes
async function probes(pw, url) {
  const browser = await launch(pw); const errors = [];
  const outDir = opt('--out', null); if (outDir) fs.mkdirSync(outDir, { recursive: true });
  const shot = async (page, name) => { if (outDir) await page.screenshot({ path: path.join(outDir, name), fullPage: true }).catch(() => {}); };
  const result = { url, date: new Date().toISOString(), viewport: { width: WIDTH, height: HEIGHT } };

  // 1. Desktop: structure, images, names, fields, contrast. The viewport is stretched to the page height so the
  //    "text painted over an image" check covers the whole page.
  let ctx = await browser.newContext(contextOptions()); let page = await ctx.newPage();
  page.on('pageerror', e => errors.push(String(e).split('\n')[0]));
  await open(page, url);
  const pageH = await page.evaluate(() => Math.min(document.documentElement.scrollHeight, 15000));
  await page.setViewportSize({ width: WIDTH, height: Math.max(HEIGHT, pageH) });
  Object.assign(result, await page.evaluate(P.STATIC));
  await page.setViewportSize({ width: WIDTH, height: HEIGHT });

  // 2. Text spacing (10.12): apply the WCAG values and list text that becomes clipped.
  const clippedBefore = new Set((await page.evaluate(P.CLIPPED)).map(c => c.selector));
  await page.addStyleTag({ content: P.TEXT_SPACING_CSS });
  await page.waitForTimeout(150);
  result.textSpacing = { newlyClipped: (await page.evaluate(P.CLIPPED)).filter(c => !clippedBefore.has(c.selector)) };
  await shot(page, 'text-spacing.png');
  await ctx.close();

  // 3. Keyboard: tab order and focus visibility (12.8, 12.9, 10.7).
  ctx = await browser.newContext(contextOptions()); page = await ctx.newPage(); await open(page, url);
  const tab = await tabPass(page, 200);
  result.focus = { stops: tab.order.length, note: tab.note, order: tab.order, noVisibleIndicator: tab.order.filter(o => o.visible && !o.indicator), notVisibleWhenFocused: tab.order.filter(o => !o.visible) };
  await ctx.close();

  // 4. Reflow at 320 CSS px (10.11) and 200 % zoom, i.e. half the window width (10.4).
  for (const [key, width, name] of [['reflow320', 320, 'reflow-320.png'], ['zoom200', Math.round(WIDTH / 2), 'zoom-200.png']]) {
    ctx = await browser.newContext(contextOptions({ viewport: { width, height: 640 } })); page = await ctx.newPage(); await open(page, url);
    result[key] = Object.assign(await page.evaluate(P.OVERFLOW), { clipped: await page.evaluate(P.CLIPPED) });
    await shot(page, name);
    await ctx.close();
  }
  result.pageErrors = errors;
  await browser.close();

  const json = JSON.stringify(result, null, 1);
  if (outDir) { fs.writeFileSync(path.join(outDir, 'probes.json'), json); console.log('wrote ' + path.join(outDir, 'probes.json')); } else process.stdout.write(json + '\n');
  const c = result.contrast;
  console.error([
    `probes for ${url}`,
    `  structure: lang=${result.summary.lang || 'MISSING'}, ${result.summary.headings.length} heading(s), ${result.summary.landmarks.length} landmark(s)`,
    `  3.2 contrast: ${c.belowThreshold.length} text(s) below threshold of ${c.measured} measured, ${c.unresolved.length} over an image or gradient (measure on a screenshot)`,
    `  10.7 focus: ${result.focus.stops} tab stop(s), ${result.focus.noVisibleIndicator.length} without a visible change when focused${tab.note ? ' — ' + tab.note : ''}`,
    `  10.11 reflow at 320 px: ${result.reflow320.horizontalScroll ? 'horizontal scroll of ' + result.reflow320.overflowPx + ' px' : 'no horizontal scroll'}`,
    `  10.4 zoom 200 %: ${result.zoom200.horizontalScroll ? 'horizontal scroll of ' + result.zoom200.overflowPx + ' px' : 'no horizontal scroll'}, ${result.zoom200.clipped.length} clipped text block(s)`,
    `  10.12 text spacing: ${result.textSpacing.newlyClipped.length} text block(s) clipped with the WCAG spacing values`,
  ].join('\n'));
}

// ---------------------------------------------------------------- main
(async () => {
  let pw;
  try { pw = require('playwright'); } catch (e) { console.error('playwright is not installed: npm i playwright && npx playwright install chromium'); process.exit(3); }
  if (opt('--annotate')) return annotate(pw);
  if (opt('--print')) return printPdf(pw);
  const target = toUrl(url);
  if (flag('--probes')) return probes(pw, target).catch(e => { console.error(e.stack || e); process.exit(1); });
  const browser = await launch(pw);
  const ctx = await browser.newContext(flag('--mobile') ? contextOptions({ ...pw.devices['iPhone 13'] }) : contextOptions());
  const page = await ctx.newPage();
  const pageErrors = [];
  page.on('pageerror', e => pageErrors.push(String(e)));
  await open(page, target);
  const zoom = opt('--zoom', null);
  if (zoom) await page.evaluate(z => { document.documentElement.style.zoom = z + '%'; }, zoom);
  const shotFile = opt('--screenshot', null);
  if (shotFile) await page.screenshot({ path: shotFile, fullPage: true });
  if (flag('--tab-order')) {
    const tab = await tabPass(page, 300);
    const out = tab.order.map(o => ({ tag: o.tag, role: o.role, text: o.text, selector: o.selector, x: o.x, y: o.y, w: o.w, h: o.h, outline: o.outline, visible: o.visible, indicator: o.indicator }));
    if (tab.note) out.push(`(${tab.note})`);
    console.log(JSON.stringify({ url: target, tabOrder: out, pageErrors }, null, 1));
  } else {
    if (!flag('--raw')) await page.evaluate(P.MARK_HIDDEN);
    process.stdout.write(await page.evaluate(() => '<!DOCTYPE html>\n' + document.documentElement.outerHTML));
    if (pageErrors.length) console.error('page errors:', pageErrors.join('\n'));
  }
  await browser.close();
})();
