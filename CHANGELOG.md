# Changelog

All notable changes to the plugin. Dates are ISO 8601. The plugin is an aid, not an audit: see the README.

## 0.2.0 — 2026-12-23

### Added
- `render_page.js --probes`: one command measures the rendered page and writes `probes.json` with screenshots:
  text contrast (3.2), focus indicator at every Tab stop (10.7, 12.8), horizontal scroll at 320 px (10.11),
  200 % zoom (10.4), text spacing (10.12), computed names, labels, landmarks and headings.
- `render_page.js --click` and `--storage-state`: pass a cookie banner, reuse a logged-in session.
- `pdf_check.py`: structural check of downloadable PDF files for criterion 13.3 (tagged, language, title,
  image-only scans, headings, figure alternatives), for files, URLs, or every document a page links to.
- `build_report.py bootstrap --probes` turns probe measurements into findings; `--fail-only`.
- `questionnaire.py`: questionnaire for the organisation, in French or English, for the 23 RAWeb criteria of topics
  14 to 17 (documentation, editing tools, support services, real-time communication), with a screening question
  per topic, the evidence to attach and the mapping of answers to statuses.
- Automated tests (`tests/`, standard library) and a GitHub Actions workflow.

### Changed
- The rendered DOM now marks elements hidden by style sheets (`data-a11y-hidden="css"`), and the scanner ignores
  them like `hidden` elements. This removes the main source of false alarms seen on real sites (hidden icon
  sprites, closed menus).
- `scan_html.py`: a decorative `<svg>` without `aria-hidden` inside a control that already has a name is reported
  under test 1.2.4, no longer under 1.1.5.
- `build_report.py bootstrap`: the same defect on several pages (same test, same element) is one finding that lists
  its pages, instead of one finding per page.
- `build_report.py build`: new report design (summary scoreboard, lighter tables, one card per non-conformity,
  points to verify in a compact table); French RAWeb and RGAA reports insert the SIP's recommendation per topic and
  explanation per criterion from the bundled wording file.
- `nvda_capture.js`: NVDA is now moved into the browser window before reading (window-title check, window switching,
  safe click, browse-mode reset), following the routine of Guidepup's Playwright integration; a capture stops with a
  clear message when the browser cannot be brought to the front.
- The skill description no longer suggests an iOS collector: iOS remains a guided manual pass.

### Fixed
- `android_audit.py` said the content of a web view is evaluated with the web criteria (RAWeb). RAAM 1.1 says web
  views under the publisher's responsibility conform to RAAM like the other screens; the message, the eval check
  and the walkthrough now say so (found by the eval re-run).
- `nvda_capture.js`: per-finding checks were skipped when a finding's `url` was a relative file name.

### Evaluation
- All four eval cases re-run on 0.2.0 with and without the skill; results and the three corrected checks are in
  `docs/evaluation.md`.

### Not verified
- The NVDA pass has still only run in mock mode; its first run on a Windows PC is pending.
- The Android collector has only run on captured files; a run against a device or emulator is pending.

## 0.1.0 — 2026-11-30

First version: criteria lookup for RAWeb 1.1, RGAA 4.1.2 and RAAM 1.1, static scanner, audit grid and rate,
contrast calculator, rendered DOM and annotated screenshots, illustrated HTML and PDF report, Android collector,
NVDA pass (mock-tested), the awareness page, documentation in English and French.
