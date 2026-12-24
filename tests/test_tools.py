#!/usr/bin/env python3
"""Regression tests for the skill's tools. Standard library only.

    python3 -m unittest discover -s tests -v

Everything runs on fictional fixtures (tests/fixtures, examples/). Tests that need Node + Playwright are skipped
when they are not installed. Real NVDA or Android captures dropped in tests/fixtures/real-captures/ are picked up.
"""
import csv, glob, html, io, json, os, shutil, subprocess, sys, tempfile, unittest, zlib

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SKILL = os.path.join(ROOT, "skills", "rgaa-raweb-audit")
SCRIPTS = os.path.join(SKILL, "scripts")
DATA = os.path.join(SKILL, "references", "data")
FIX = os.path.join(ROOT, "tests", "fixtures")
EX = os.path.join(ROOT, "examples")
sys.path.insert(0, SCRIPTS)


def run(script, *args, check=True, stdin=None):
    cmd = (["node"] if script.endswith(".js") else [sys.executable]) + [os.path.join(SCRIPTS, script), *args]
    r = subprocess.run(cmd, capture_output=True, text=True, input=stdin, cwd=ROOT)
    if check and r.returncode != 0:
        raise AssertionError(f"{script} {' '.join(args)} exited {r.returncode}\n{r.stderr[-800:]}")
    return r


def scan(path, standard="raweb"):
    return json.loads(run("scan_html.py", path, "--standard", standard, "--json").stdout)


def fails(result):
    return {f["test"] for f in result["findings"] if f["status"] == "fail"}


def has_playwright():
    if not shutil.which("node"):
        return False
    r = subprocess.run(["node", "-e", "require('playwright')"], capture_output=True, cwd=SCRIPTS)
    return r.returncode == 0


PLAYWRIGHT = has_playwright()


class Data(unittest.TestCase):
    def test_counts(self):
        expected = {"raweb-1.1-fr.json": (17, 136), "raweb-1.1-en.json": (17, 136), "rgaa-4.1.2-fr.json": (13, 106),
                    "raam-1.1-fr.json": (15, 108), "raam-1.1-en.json": (15, 108)}
        for name, (topics, criteria) in expected.items():
            std = json.load(open(os.path.join(DATA, name), encoding="utf-8"))
            self.assertEqual(len(std["topics"]), topics, name)
            self.assertEqual(sum(len(t["criteria"]) for t in std["topics"]), criteria, name)

    def test_test_counts(self):
        for name, tests in (("raweb-1.1-fr.json", 304), ("rgaa-4.1.2-fr.json", 258)):
            std = json.load(open(os.path.join(DATA, name), encoding="utf-8"))
            self.assertEqual(sum(len(c.get("tests", [])) for t in std["topics"] for c in t["criteria"]), tests, name)

    def test_criteria_cli(self):
        out = run("criteria.py", "show", "9.2", "--standard", "raweb", "--tests").stdout
        self.assertIn("9.2", out)
        self.assertIn("9.2.1", out)
        self.assertIn("13.13", run("criteria.py", "list", "--standard", "raweb", "--topic", "13").stdout)

    def test_sip_wording_covers_known_criteria(self):
        d = json.load(open(os.path.join(DATA, "sip-report-wording-fr.json"), encoding="utf-8"))
        self.assertEqual(len(d["topics"]), 13)
        ids = {c for entries in d["solutions"].values() for e in entries for c in e["criterias"]}
        raweb = json.load(open(os.path.join(DATA, "raweb-1.1-fr.json"), encoding="utf-8"))
        known = {c["id"] for t in raweb["topics"] for c in t["criteria"]}
        self.assertTrue(ids <= known, ids - known)


class Questionnaire(unittest.TestCase):
    def test_covers_every_criterion_of_topics_14_to_17(self):
        raweb = json.load(open(os.path.join(DATA, "raweb-1.1-fr.json"), encoding="utf-8"))
        ids = [c["id"] for t in raweb["topics"] if t["number"] >= 14 for c in t["criteria"]]
        self.assertEqual(len(ids), 23)
        for lang in ("fr", "en"):
            out = run("questionnaire.py", "--lang", lang).stdout
            for cid in ids:
                self.assertIn(f"### {cid} [", out, f"{cid} missing in {lang}")
            self.assertEqual(out.count("### "), 23)
        self.assertEqual(run("questionnaire.py", "--topics", "16").stdout.count("### "), 3)
        self.assertEqual(run("questionnaire.py", "--topics", "3", check=False).returncode, 2)


class Scanner(unittest.TestCase):
    def test_well_built_page_has_no_likely_non_conformity(self):
        r = scan(os.path.join(FIX, "good-page.html"))
        self.assertEqual(fails(r), set(), [f for f in r["findings"] if f["status"] == "fail"])

    def test_defect_page_is_caught(self):
        got = fails(scan(os.path.join(FIX, "defect-page.html")))
        must = {"1.1.1", "2.1.1", "6.2.1", "8.3.1", "8.5.1", "9.1.2", "9.2.1", "10.1.1", "11.1.1", "11.9.1", "13.8.1"}
        self.assertTrue(must <= got, must - got)
        self.assertGreaterEqual(len(got), 20)

    def test_example_page(self):
        r = scan(os.path.join(EX, "commune-homepage-raweb", "input-index.html"))
        self.assertGreaterEqual(len([f for f in r["findings"] if f["status"] == "fail"]), 25)
        self.assertTrue(all("selector" in f for f in r["findings"]))

    def test_rgaa_numbering(self):
        r = scan(os.path.join(FIX, "defect-page.html"), "rgaa")
        self.assertIn("RGAA", r["standard"])
        ids = {f["criterion"] for f in r["findings"]}
        self.assertFalse({c for c in ids if c.split(".")[0] in ("14", "15", "16", "17")})

    def test_svg_in_named_control_is_decorative_image_not_missing_alternative(self):
        r = scan(os.path.join(FIX, "hidden-sprite.html"))
        by_test = {}
        for f in r["findings"]:
            if f["status"] == "fail":
                by_test.setdefault(f["test"], []).append(f)
        self.assertIn("1.2.4", by_test)
        self.assertTrue(any("Fermer" in f["message"] for f in by_test["1.2.4"]))

    def test_hidden_marker_silences_css_hidden_content(self):
        src = open(os.path.join(FIX, "hidden-sprite.html"), encoding="utf-8").read()
        raw = fails(scan(os.path.join(FIX, "hidden-sprite.html")))
        self.assertIn("1.1.1", raw)        # static scan cannot see the stylesheet
        marked = src.replace('class="is-hidden iconset"', 'class="is-hidden iconset" data-a11y-hidden="css"').replace('<div class="menu">', '<div class="menu" data-a11y-hidden="css">')
        with tempfile.NamedTemporaryFile("w", suffix=".html", delete=False, encoding="utf-8") as f:
            f.write(marked)
        try:
            self.assertEqual(fails(scan(f.name)), {"1.2.4"})
        finally:
            os.unlink(f.name)

    def test_explainer_has_no_likely_non_conformity(self):
        self.assertEqual(fails(scan(os.path.join(ROOT, "explainer", "index.html"))), set())


class Grid(unittest.TestCase):
    def test_edge_cases(self):
        import audit_grid
        pages, grid = audit_grid.read_grid(os.path.join(FIX, "grid-edge-cases.csv"))
        res = audit_grid.compute(pages, grid, {})
        site = res["site"]
        self.assertEqual(pages, ["P1", "P2", "P3"])
        self.assertEqual(site["rate"], 50.0)
        self.assertEqual(site["status"], "partial")
        self.assertEqual(sorted(site["non_compliant"]), ["1.2", "1.6"])   # NC on one page makes the criterion NC
        self.assertEqual(sorted(site["not_tested"]), ["1.4", "1.5", "1.7"])  # C + NT is not tested, not compliant
        self.assertEqual(site["not_applicable"], ["1.3"])
        self.assertEqual(res["pages"]["P1"]["rate"], 80.0)

    def test_example_grid(self):
        out = run("audit_grid.py", "compute", os.path.join(EX, "rgaa-grid-and-statement", "input-grille-audit.csv"), "--standard", "rgaa").stdout
        self.assertIn("RGAA 4.1.2", out)
        self.assertRegex(out, r"\d+[.,]\d+ %")

    def test_new_and_set(self):
        with tempfile.TemporaryDirectory() as d:
            pj = os.path.join(d, "pages.json"); g = os.path.join(d, "g.csv")
            json.dump([{"id": "P01", "title": "Accueil", "url": "https://fiktivbuerg.example/"}], open(pj, "w"))
            run("audit_grid.py", "new", "--standard", "raweb", "--pages-file", pj, "--out", g)
            rows = list(csv.reader(open(g, encoding="utf-8")))
            self.assertEqual(len(rows), 137)
            run("audit_grid.py", "set", g, "--page", rows[0][-1], "1.1=NC", "8.3=C")
            out = run("audit_grid.py", "compute", g, "--standard", "raweb").stdout
            self.assertIn("50.0 %", out)


class Contrast(unittest.TestCase):
    def test_ratios(self):
        import contrast
        self.assertAlmostEqual(contrast.ratio(contrast.parse("#000"), contrast.parse("#fff")), 21.0, places=1)
        self.assertAlmostEqual(contrast.ratio(contrast.parse("#767676"), contrast.parse("#ffffff")), 4.54, places=2)
        self.assertLess(contrast.ratio(contrast.parse("#777777"), contrast.parse("#ffffff")), 4.5)

    def test_cli(self):
        self.assertIn("PASS", run("contrast.py", "#767676", "#ffffff", "--size", "14").stdout)
        self.assertIn("FAIL", run("contrast.py", "#999999", "#ffffff", "--size", "14", check=False).stdout)


class Report(unittest.TestCase):
    def _bootstrap(self, d, page, src, append=None, extra=()):
        sj = os.path.join(d, page + ".scan.json")
        open(sj, "w", encoding="utf-8").write(run("scan_html.py", src, "--standard", "raweb", "--json").stdout)
        args = ["bootstrap", sj, "--url", "https://fiktivbuerg.example/" + page, "--page", page, *extra] + (["--append", append] if append else [])
        out = os.path.join(d, page + ".findings.json")
        open(out, "w", encoding="utf-8").write(run("build_report.py", *args).stdout)
        return out

    def test_same_defect_on_two_pages_is_one_finding(self):
        src = os.path.join(EX, "commune-homepage-raweb", "input-index.html")
        with tempfile.TemporaryDirectory() as d:
            one = json.load(open(self._bootstrap(d, "P01", src), encoding="utf-8"))
            two = json.load(open(self._bootstrap(d, "P02", src, append=os.path.join(d, "P01.findings.json")), encoding="utf-8"))
            self.assertEqual(len(two["findings"]), len(one["findings"]))
            self.assertTrue(all(f["pages"] == ["P01", "P02"] for f in two["findings"]))
            self.assertEqual([p["id"] for p in two["sample"]], ["P01", "P02"])
            ids = [f["id"] for f in two["findings"]]
            self.assertEqual(len(ids), len(set(ids)))

    def test_fail_only(self):
        src = os.path.join(EX, "commune-homepage-raweb", "input-index.html")
        with tempfile.TemporaryDirectory() as d:
            doc = json.load(open(self._bootstrap(d, "P01", src, extra=("--fail-only",)), encoding="utf-8"))
            self.assertTrue(doc["findings"])
            self.assertEqual({f["status"] for f in doc["findings"]}, {"NC"})

    def test_probe_findings(self):
        import build_report
        probes = {"contrast": {"belowThreshold": [{"selector": "p.intro", "text": "Bonjour", "ratio": 2.9, "fg": "#999999", "bg": "#ffffff", "size": 14, "bold": False, "needed": 4.5}], "unresolved": []},
                  "focus": {"noVisibleIndicator": [{"selector": "a.more", "element": "<a class=\"more\">", "outline": "none"}], "notVisibleWhenFocused": []},
                  "reflow320": {"horizontalScroll": True, "overflowPx": 244, "offenders": [{"selector": "table", "element": "<table>"}]},
                  "zoom200": {"horizontalScroll": False, "clipped": []}, "textSpacing": {"newlyClipped": []}}
        got = {(f["test"], f["status"]) for f in build_report.probe_findings(probes, "P01", "u")}
        self.assertEqual(got, {("3.2.1", "NC"), ("10.7.1", "to-verify"), ("10.11.1", "NC")})

    def test_build_is_accessible_and_inserts_sip_wording(self):
        ex = os.path.join(EX, "commune-homepage-raweb")
        with tempfile.TemporaryDirectory() as d:
            out = os.path.join(d, "r.html")
            run("build_report.py", "build", os.path.join(ex, "findings.json"), "--grid", os.path.join(ex, "grille.csv"), "--out", out, "--lang", "fr")
            page = html.unescape(open(out, encoding="utf-8").read())
            self.assertIn('<html lang="fr">', page)
            self.assertIn("Avertissement", page)
            self.assertIn("Pourquoi c'est important", page)      # SIP explanation of the criterion
            self.assertIn("Recommandation", page)                 # SIP topic recommendation
            self.assertIn("20,5", page)                           # decimal comma in French
            self.assertNotIn("http://", page.replace("http://www.w3.org", ""))
            self.assertEqual(fails(scan(out)), set())
            plain = os.path.join(d, "plain.html")
            run("build_report.py", "build", os.path.join(ex, "findings.json"), "--out", plain, "--lang", "fr", "--no-guidance")
            self.assertNotIn("Pourquoi c'est important", html.unescape(open(plain, encoding="utf-8").read()))

    def test_to_verify_findings_go_to_the_table_not_to_cards(self):
        with tempfile.TemporaryDirectory() as d:
            f = os.path.join(d, "f.json")
            json.dump({"standard": "raweb", "site": "Commune de Fiktivbuerg (fictif)", "findings": [
                {"id": "F001", "criterion": "1.1", "test": "1.1.1", "status": "NC", "pages": ["P01"], "problem": "Image sans alternative."},
                {"id": "F002", "criterion": "6.1", "test": "6.1.1", "status": "to-verify", "pages": ["P01"], "problem": "Intitulé de lien à vérifier."}]}, open(f, "w", encoding="utf-8"))
            out = os.path.join(d, "r.html")
            msg = run("build_report.py", "build", f, "--out", out).stdout
            self.assertIn("1 finding card(s), 1 point(s) to verify", msg)
            page = open(out, encoding="utf-8").read()
            self.assertEqual(page.count('<article class="finding'), 1)
            self.assertIn("Intitulé de lien à vérifier.", page)


def tiny_pdf(tagged=False, font=True, lang=None, title=None, compress=False):
    """A minimal, structurally valid enough PDF for the checker (not for a viewer)."""
    cat = b"<< /Type /Catalog /Pages 2 0 R" + (b" /MarkInfo << /Marked true >> /StructTreeRoot 5 0 R" if tagged else b"") + (b" /Lang (" + lang.encode() + b")" if lang else b"") + b" >>"
    objs = [cat, b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
            b"<< /Type /Page /Parent 2 0 R" + (b" /Resources << /Font << /F1 4 0 R >> >>" if font else b" /Resources << /XObject << /Im1 6 0 R >> >>") + b" >>",
            b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>" if font else b"<< /Type /XObject /Subtype /Image /Width 1 /Height 1 >>",
            b"<< /Type /StructTreeRoot /K [ << /S /H1 >> << /S /Figure /Alt (Blason) >> ] >>"]
    if title:
        objs.append(b"<< /Title (" + title.encode("latin-1") + b") >>")
    out = io.BytesIO(); out.write(b"%PDF-1.7\n")
    for i, body in enumerate(objs, 1):
        if compress and i == 5:
            z = zlib.compress(b"<< /S /H1 >> << /S /Figure /Alt (Blason) >> /Type /StructTreeRoot /MarkInfo << /Marked true >>")
            out.write(b"%d 0 obj\n<< /Filter /FlateDecode /Length %d >>\nstream\n" % (i, len(z)) + z + b"\nendstream\nendobj\n")
        else:
            out.write(b"%d 0 obj\n" % i + body + b"\nendobj\n")
    out.write(b"trailer\n<< /Root 1 0 R" + (b" /Info %d 0 R" % len(objs) if title else b"") + b" >>\n%%EOF\n")
    return out.getvalue()


class Pdf(unittest.TestCase):
    def test_verdicts(self):
        import pdf_check
        t = pdf_check.analyse(tiny_pdf(tagged=True, lang="fr-LU", title="Reglement communal"), "t.pdf")
        self.assertEqual(t["verdict"], "tagged, to verify")
        self.assertEqual((t["language"], t["title"], t["pages"]), ("fr-LU", "Reglement communal", 1))
        self.assertEqual((t["headings"], t["figures"], t["figures_with_alt"]), (1, 1, 1))
        u = pdf_check.analyse(tiny_pdf(tagged=False), "u.pdf")
        self.assertEqual(u["verdict"], "not accessible")
        self.assertTrue(u["text"])
        s = pdf_check.analyse(tiny_pdf(tagged=False, font=False), "s.pdf")
        self.assertEqual(s["verdict"], "not accessible")
        self.assertFalse(s["text"])
        self.assertTrue(any("image-only" in n for n in s["notes"]))
        self.assertIn("error", pdf_check.analyse(b"<html>not a pdf</html>", "x.pdf"))

    def test_generated_report_pdf_is_tagged(self):
        import pdf_check
        path = os.path.join(EX, "commune-homepage-raweb", "rapport-illustre.pdf")
        r = pdf_check.analyse(open(path, "rb").read(), path)
        self.assertTrue(r["tagged"])
        self.assertEqual(r["language"], "fr")
        self.assertTrue(r["title"])
        self.assertEqual(r["figures"], r["figures_with_alt"])

    def test_links_mode_lists_documents(self):
        with tempfile.TemporaryDirectory() as d:
            open(os.path.join(d, "a.pdf"), "wb").write(tiny_pdf(tagged=False))
            page = os.path.join(d, "p.html")
            open(page, "w", encoding="utf-8").write('<a href="a.pdf">Règlement (PDF)</a> <a href="b.docx">Formulaire</a> <a href="/contact">Contact</a>')
            r = subprocess.run([sys.executable, os.path.join(SCRIPTS, "pdf_check.py"), "--links", page, "--json"], capture_output=True, text=True, cwd=d)
            out = json.loads(r.stdout)
            self.assertEqual(len(out["pdf"]), 1)
            self.assertEqual(out["pdf"][0]["verdict"], "not accessible")
            self.assertEqual([o["file"] for o in out["other_documents"]], ["b.docx"])


class Nvda(unittest.TestCase):
    def test_review_of_mock_capture(self):
        out = run("nvda_review.py", os.path.join(FIX, "nvda-mock"), "--lang", "fr").stdout
        self.assertIn("pas une preuve", out)                # a mock is never presented as evidence
        self.assertIn("6.2", out)

    def test_apply_writes_evidence(self):
        with tempfile.TemporaryDirectory() as d:
            f = os.path.join(d, "findings.json")
            shutil.copy(os.path.join(EX, "commune-homepage-raweb", "findings.json"), f)
            run("nvda_review.py", os.path.join(FIX, "nvda-mock"), "--findings", f, "--apply", "--lang", "fr")
            doc = json.load(open(f, encoding="utf-8"))
            with_ev = [x for x in doc["findings"] if x.get("nvda")]
            self.assertTrue(with_ev)
            self.assertTrue(all(ev.get("mock") for x in with_ev for ev in x["nvda"]))

    def test_capture_script_parses_and_documents_entry_routine(self):
        if not shutil.which("node"):
            self.skipTest("node not installed")
        self.assertEqual(subprocess.run(["node", "--check", os.path.join(SCRIPTS, "nvda_capture.js")]).returncode, 0)
        src = open(os.path.join(SCRIPTS, "nvda_capture.js"), encoding="utf-8").read()
        for needle in ("reportTitle", "WindowsModifiers.Alt", "toggleBetweenBrowseAndFocusMode", "exitFocusMode"):
            self.assertIn(needle, src)

    def test_real_captures_when_present(self):
        files = glob.glob(os.path.join(FIX, "real-captures", "nvda", "*.json"))
        if not files:
            self.skipTest("no real NVDA capture in tests/fixtures/real-captures/nvda (needs a Windows run)")
        for p in files:
            rec = json.load(open(p, encoding="utf-8"))
            self.assertFalse(rec.get("mock"), p)
            self.assertGreater(len(rec["linear"]), 5, p)
            self.assertTrue(any(rec["lists"].values()), p)
        run("nvda_review.py", os.path.join(FIX, "real-captures", "nvda"))


class Android(unittest.TestCase):
    def test_analyse_example_capture(self):
        d = json.loads(run("android_audit.py", "analyse", os.path.join(EX, "android-screen-raam", "input-capture", "accueil"), "--json").stdout)
        ids = {f["criterion"] for f in d["findings"]}
        self.assertTrue({"5.1", "2.2", "9.2"} <= ids, ids)
        # RAAM 1.1, note on web views: publisher content follows RAAM like the other screens, not the web standard
        web = [f["message"] for f in d["findings"] if "WebView" in f["message"]]
        self.assertTrue(web and all("conform to RAAM" in m and "RAWeb" not in m for m in web), web)

    def test_real_captures_when_present(self):
        dirs = [os.path.dirname(p) for p in glob.glob(os.path.join(FIX, "real-captures", "android", "*", "window_dump.xml"))]
        if not dirs:
            self.skipTest("no real Android capture in tests/fixtures/real-captures/android (needs adb and a device)")
        for d in dirs:
            json.loads(run("android_audit.py", "analyse", d, "--json").stdout)


@unittest.skipUnless(PLAYWRIGHT, "Node + Playwright not installed")
class Rendered(unittest.TestCase):
    def test_rendered_dom_marks_css_hidden_elements(self):
        dom = run("render_page.js", os.path.join(FIX, "hidden-sprite.html")).stdout
        self.assertEqual(dom.count('data-a11y-hidden="css"'), 2)
        with tempfile.NamedTemporaryFile("w", suffix=".html", delete=False, encoding="utf-8") as f:
            f.write(dom)
        try:
            self.assertEqual(fails(scan(f.name)), {"1.2.4"})
        finally:
            os.unlink(f.name)

    def test_probes(self):
        with tempfile.TemporaryDirectory() as d:
            run("render_page.js", os.path.join(EX, "commune-homepage-raweb", "input-index.html"), "--probes", "--out", d)
            p = json.load(open(os.path.join(d, "probes.json"), encoding="utf-8"))
            for k in ("summary", "contrast", "focus", "reflow320", "zoom200", "textSpacing"):
                self.assertIn(k, p)
            self.assertTrue(p["reflow320"]["horizontalScroll"])
            self.assertGreater(p["focus"]["stops"], 10)
            self.assertTrue(os.path.exists(os.path.join(d, "reflow-320.png")))

    def test_built_report_passes_its_own_probes(self):
        ex = os.path.join(EX, "commune-homepage-raweb")
        with tempfile.TemporaryDirectory() as d:
            out = os.path.join(d, "r.html")
            run("build_report.py", "build", os.path.join(ex, "findings.json"), "--grid", os.path.join(ex, "grille.csv"), "--out", out, "--lang", "fr")
            run("render_page.js", out, "--probes", "--out", d)
            p = json.load(open(os.path.join(d, "probes.json"), encoding="utf-8"))
            self.assertEqual(p["contrast"]["belowThreshold"], [])
            self.assertFalse(p["reflow320"]["horizontalScroll"], p["reflow320"])
            self.assertFalse(p["zoom200"]["horizontalScroll"])
            self.assertEqual(p["focus"]["noVisibleIndicator"], [])

    def test_click_option_and_missing_storage_state(self):
        with tempfile.TemporaryDirectory() as d:
            page = os.path.join(d, "banner.html")
            open(page, "w", encoding="utf-8").write(
                '<!DOCTYPE html><html lang="fr"><head><title>Bandeau</title><style>.gone{display:none}</style></head><body>'
                '<div id="cookies"><button id="accept" onclick="this.parentNode.className=\'gone\'">Accepter</button></div>'
                '<main><h1>Titre</h1></main></body></html>')
            self.assertNotIn("data-a11y-hidden", run("render_page.js", page).stdout)
            self.assertIn('class="gone" data-a11y-hidden="css"', run("render_page.js", page, "--click", "#accept").stdout)
            r = run("render_page.js", page, "--storage-state", os.path.join(d, "missing.json"), check=False)
            self.assertEqual(r.returncode, 2)
            self.assertIn("file not found", r.stderr)

    def test_tab_order(self):
        out = json.loads(run("render_page.js", os.path.join(FIX, "good-page.html"), "--tab-order").stdout)
        stops = out["tabOrder"]
        self.assertGreater(len(stops), 5)
        self.assertTrue(all("selector" in s and "indicator" in s for s in stops))


class Plugin(unittest.TestCase):
    def test_metadata(self):
        plugin = json.load(open(os.path.join(ROOT, ".claude-plugin", "plugin.json"), encoding="utf-8"))
        self.assertRegex(plugin["version"], r"^\d+\.\d+\.\d+$")
        changelog = open(os.path.join(ROOT, "CHANGELOG.md"), encoding="utf-8").read()
        self.assertIn(plugin["version"], changelog)
        head = open(os.path.join(SKILL, "SKILL.md"), encoding="utf-8").read().split("---")[1]
        desc = " ".join(head.split("description:", 1)[1].replace(">-", "", 1).split())   # YAML folded scalar
        self.assertLessEqual(len(desc), 1024)
        self.assertNotIn("iOS app", desc)      # no iOS collector: iOS is a guided manual pass

    def test_every_script_is_listed_in_the_skill(self):
        skill = open(os.path.join(SKILL, "SKILL.md"), encoding="utf-8").read()
        for path in glob.glob(os.path.join(SCRIPTS, "*.py")) + glob.glob(os.path.join(SCRIPTS, "*.js")):
            name = os.path.basename(path)
            if name == "probes.js":       # loaded by render_page.js, not called directly
                continue
            self.assertIn(name, skill, f"{name} is not mentioned in SKILL.md")

    def test_python_compiles(self):
        import py_compile
        for path in glob.glob(os.path.join(SCRIPTS, "*.py")):
            py_compile.compile(path, doraise=True)


if __name__ == "__main__":
    unittest.main(verbosity=2)
