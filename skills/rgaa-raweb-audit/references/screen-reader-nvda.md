# Screen-reader pass with the real NVDA (`nvda_capture.js`, `nvda_review.py`)

The RAWeb 1.1 and RGAA 4.1.2 reference environments pair NVDA with Firefox, Chrome and Edge (and JAWS with the same
browsers, VoiceOver with Safari, TalkBack and VoiceOver on mobile). Static analysis and rendered-DOM probes never
replace that: criteria about announcements and scripted components stay "not tested" until a screen reader has run.
This pass drives the real NVDA on a Windows PC, records what it says, and turns that into evidence the audit can quote.

Read this file when the user is on Windows with NVDA, or asks how to get screen-reader evidence.

## What it does and does not do

* `nvda_capture.js` starts NVDA (through Guidepup, an MIT screen-reader automation library), opens each page of the
  sample in Chrome (Firefox and Edge on request with `--browser`), **moves NVDA into the page** (see below), and
  records:
  1. the linear reading from the top of the document ("next" item by item, like a user discovering the page);
  2. the element lists NVDA exposes: headings, links, landmarks, form fields, graphics, tables, lists;
  3. for every finding of the page that has a `selector`, what NVDA announces when the element receives the focus
     (`reportCurrentFocus`) and when its line is read (`readLine`); a finding may carry an `expect` regular
     expression, and the capture says whether the expected announcement was heard.
* `nvda_review.py` reads the captures, flags announcement patterns that usually mean a non-conformity (with the
  criterion to check), lists the per-finding results, writes the evidence into `findings.json` (`--apply`) so the
  illustrated report shows it, and prints the grid statuses to consider.
* It does not click through scenarios (menus, dialogs, form submission). Those remain a manual pass with NVDA, or a
  future scenario file. It does not run JAWS, VoiceOver or TalkBack.
* It runs on Windows only. `--mock` runs anywhere and feeds the pipeline with phrases derived from the accessibility
  tree; the output is labelled "mock, not evidence" everywhere and must never be presented as screen-reader testing.

## How NVDA gets into the page

NVDA reads the window that has the operating-system focus. Right after the browser is launched from a terminal, that
is usually still the terminal, and a capture taken then would record the terminal. Before reading, the script
therefore does what Guidepup's own Playwright integration does:

1. asks NVDA for the title of the active window (NVDA+T) and compares it with the page title and the browser name;
2. if another window is in front, switches windows with Alt+Escape and asks again, up to ten times;
3. brings the page's tab to the front and clicks an empty spot of the page (a point that holds no link, control or
   media, so nothing is activated);
4. resets browse mode (Tab, NVDA+Space twice, Escape), clears the speech log and jumps to the top (Ctrl+Home).

If the browser cannot be brought to the front, the capture stops with a message instead of recording the wrong
window: close or minimise other windows and run again. The capture file records the entry (`entry.windowTitle`,
`entry.windowSwitches`). Between the element lists and before each per-finding check the script leaves focus mode
again, because focusing a form field switches NVDA to focus mode, in which the quick-navigation keys type letters.

## Setup on the Windows PC (once)

Guidepup drives its **own NVDA build** (NVDA 2026.3 with the Guidepup add-on for `@guidepup/guidepup` 0.40.0), which
it downloads into `%LOCALAPPDATA%\guidepup\`. No separate NVDA installation is needed, and an installed NVDA is left
alone: if it is running, the capture quits it and starts it again afterwards.

1. Install Node.js (LTS), Python 3 and Google Chrome.
2. In the folder you run the audit from (the script looks for the two packages there first, then in its own folder):
   `npm install @guidepup/guidepup@0.40.0 playwright`
3. In the same folder: `npx @guidepup/setup install`. This downloads the NVDA build that matches the installed
   Guidepup version. Run it again after upgrading Guidepup. (`npx @guidepup/setup setup` does nothing on Windows; it
   configures macOS and Linux only.)
4. `node <skill>/scripts/nvda_capture.js check` must end with `ready`. It verifies Node, Playwright, Guidepup, the
   presence of Guidepup's `nvda.exe`, and that Chrome launches. Firefox and Edge are optional.

Chrome is used through its installed channel, so no Playwright browser download is needed; `--browser firefox` needs
`npx playwright install firefox`, `--browser edge` needs Edge installed.

During a capture: keep the session unlocked, do not touch keyboard or mouse, let the browser window stay in front.
The transcripts are in the language of Guidepup's NVDA profile; the review script understands French and English
phrases.

## Running the pass

```bash
cd skills/rgaa-raweb-audit/scripts
node nvda_capture.js check
node nvda_capture.js --findings ../../audit/findings.json --out ../../audit/nvda            # every page of the sample, Chrome
node nvda_capture.js https://x.lu/contact --page P03 --findings findings.json --out nvda      # one page
python3 nvda_review.py ../../audit/nvda --findings ../../audit/findings.json --apply --lang fr > ../../audit/nvda-review.md
python3 build_report.py build ../../audit/findings.annotated.json --grid ../../audit/grille.csv --out rapport.html --pdf rapport.pdf --lang fr
```

Order: scan → bootstrap findings → annotate screenshots → NVDA capture → review `--apply` → build. If the screenshots
were annotated before the NVDA pass, run the review on `findings.annotated.json` (the builder reads that file).

Options: `--browser chrome|firefox|edge|chromium|all` (default: Chrome; `all` = Chrome, Firefox, Edge), `--max-items 400`,
`--wait 1500` after load, `--settle 250` after each command, `--lang fr|en` for the transcript labels.

## Reading the transcripts

The capture writes `<page>-<browser>.json` and `.md`. In the `.md`: the linear reading, each list, then one block per
finding with "on focus" and "line read" phrases. Typical signs, and the criterion to check:

| NVDA says (fr / en) | Check |
|---|---|
| « graphique logo-commune.png » / "graphic logo-commune.png" | 1.1 / 1.3: no alternative, the file name is read |
| « graphique » alone / "graphic" alone, or « lien » alone / "link" alone | 1.1 / 6.2: element without a name |
| « cliquable » / "clickable" before a text | 7.1 / 7.3: scripted control without a role; test the keyboard |
| « édition » / "edit" with no label before it | 11.1: field without an accessible label |
| « bouton » / "button" with nothing else | 11.9 / 7.1: button without a name |
| heading list with levels 1 → 3, or no heading | 9.1 |
| landmark list empty | 9.2 / 12.6: regions not exposed |
| « non sélectionné », « réduit » etc. missing on a custom widget | 7.1: state not exposed |
| nothing announced when a field errors, a dialog opens, content changes | 7.1 / 7.5 / 11.10: status messages and focus management |

A finding carrying `"expect": "regex"` is marked "expected announcement heard" or "NOT heard": write the expectation
in the language of NVDA on that PC (for example `"expect": "Rechercher"` on a search button that should carry that name).

## Counting rule (decided for this project)

* A failure under NVDA makes the criterion **NC** on that page; quote the announcement in the
  finding and keep the transcript as evidence.
* A success is recorded as **C under NVDA, JAWS and VoiceOver to confirm**; the rate stays marked provisional until a
  person runs those, because the standard requires the component to work with every assistive technology of the
  reference environment (and, for NVDA, also with Firefox; a Chrome-only pass is the project's chosen scope). The review script prints statuses to consider; the auditor sets them with `audit_grid.py set`.
* Mock captures change nothing in the grid.

## In the report

With `--apply`, each checked finding gets `finding["nvda"] = [{browser, screenReader, onFocus, lineRead, verdict}]`,
rendered by `build_report.py` as a "Lecteur d'écran (NVDA 2025.x, firefox 1xx)" line in the finding block, and the
test environment list gains "NVDA … + firefox …" entries. Say in the method paragraph which pages and browsers were
captured, and that JAWS, VoiceOver and TalkBack were not run (unless they were, by a person).

## Limits and troubleshooting

* Guidepup reads NVDA's speech; a locked session, a browser window behind another, or a modal dialog stops the capture
  (the script then records fewer lines and a note). Run again.
* Chrome needs `--force-renderer-accessibility` (the script passes it); Firefox exposes accessibility by default.
* Non-focusable elements are given a temporary `tabindex="-1"` to receive the focus for the "on focus" line, then the
  attribute is removed; the "line read" phrase is the browse-mode reading and is the one to quote for 1.x, 9.x, 10.x.
* Elements hidden, inside a closed menu or a dialog, are reported as not visible; open them in a manual pass.
* Phrases depend on NVDA's verbosity settings; the capture uses the profile shipped with Guidepup's NVDA build, so
  transcripts are comparable between machines. "NVDA is not installed" at start means step 3 was not run in the
  folder where Guidepup is installed.
* The linear reading stops when the same phrase repeats or at `--max-items`; very long pages need a higher cap.
* "The browser window could not be brought to the front (NVDA reports the window …)": another window kept the
  focus through ten window switches. Close or minimise the other windows, click the browser once, run again.
* A transcript that starts with the terminal's content, or with the browser's toolbar, means NVDA was not in the
  page: check `entry` in the capture file and report it, with the transcript, so the routine can be adjusted.

## After the first real run

The pass was developed without access to a Windows machine: the pipeline is tested with `--mock`, the NVDA commands
are the ones Guidepup documents, and nothing more can be claimed until a real capture exists. After a successful
run, copy one capture (`nvda/P01-chrome.json`, of a fictional or of your own page) into
`tests/fixtures/real-captures/nvda/` of the repository: the test suite then checks it, and the phrase patterns of
`nvda_review.py` can be tuned against what NVDA really says.
