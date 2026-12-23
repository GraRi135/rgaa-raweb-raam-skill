# Real captures (optional)

The test suite runs on fictional fixtures and on a mock NVDA capture. Two collectors can only be proven on real
targets, which a CI machine does not have:

* **NVDA** (`nvda_capture.js`, Windows): copy one capture written by a real run, for example `nvda/P01-chrome.json`,
  into `tests/fixtures/real-captures/nvda/`. `tests/test_tools.py` then checks that the capture is not a mock, that
  the linear reading and the element lists are populated, and that `nvda_review.py` reads it without error.
* **Android** (`android_audit.py capture`, adb): copy one capture folder (`window_dump.xml`, `screen.png`,
  `meta.json`) into `tests/fixtures/real-captures/android/<screen>/`. The suite then runs `analyse` on it.

Only commit captures of fictional or of your own applications and pages: a capture contains the page's text.
