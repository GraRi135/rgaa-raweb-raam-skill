# Contributing

## Ways to help

* **Report a wrong finding.** Open an issue with the page or markup, the criterion the skill cited, and what the
  standard actually says. Wrong test numbers and false FAIL lines are the most valuable reports.
* **Add a check to the scanner** (`scripts/scan_html.py`, `scripts/android_audit.py`). Each check adds findings with
  a status (`fail` only when the markup itself violates the test, otherwise `review`), the criterion and test id from
  the bundled data, a message that says what to fix, and the element. Update `references/automation-map.md` so the
  table stays true.
* **Add an eval case.** A folder under `skills/rgaa-raweb-audit/evals/<case-name>/` with `prompt.md`, `case.yaml`,
  one grader file per assertion in `graders/`, and input files in `files/` (see the existing cases for the format).
  Fictional inputs only.
* **Improve the references.** They are read by Claude at run time; keep them factual, cite the standard, and explain
  why a rule exists rather than adding capitalised commands.

## Checks before a pull request

```bash
claude plugin validate .
python3 -m unittest discover -s tests -v
```

The test suite (`tests/test_tools.py`, standard library only) runs every tool on fictional fixtures: the scanner on a
well-built page (no FAIL allowed) and on a page of planted defects, the grid rules on edge cases, the report builder
(merging across pages, the built report scanned by the scanner itself), the PDF checker, the NVDA review on a mock
capture, the Android analyser on the example capture, and the bundled data counts. The rendered-page tests are
skipped when Node and Playwright are not installed. GitHub Actions runs the same command on every push
(`.github/workflows/ci.yml`).

When you add a check to the scanner, add a case to `tests/fixtures/defect-page.html` and make sure
`tests/fixtures/good-page.html` still produces no FAIL: a false alarm costs an auditor more time than a miss.
Real NVDA or Android captures of fictional or of your own pages can be dropped in
`tests/fixtures/real-captures/` (see its README): the suite then checks them too.

Add a line to `CHANGELOG.md` and bump `version` in `.claude-plugin/plugin.json` for anything users will notice.

Running the evals costs real model calls: `claude plugin eval . --allow-tools Write,Edit,Bash --scaffold` from the
skill folder runs every case with and without the skill.

## Licensing of contributions

Code and documentation are MIT. Do not add content from the standards or from SIP/DINUM publications outside the
mechanisms in `scripts/refresh_data.py` (or the documented hand copy of the SIP wording), so that `NOTICE.md` stays accurate. No real audit reports of identified
third-party sites in the repository.
