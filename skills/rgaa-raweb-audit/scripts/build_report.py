#!/usr/bin/env python3
"""Build an accessible, self-contained HTML audit report (and optionally a PDF) from a findings file.

  build_report.py bootstrap p01.scan.json --url https://x.lu/ --page P01 --title "Accueil" [--probes p01/probes.json]
                  [--append findings.json] [--fail-only] > findings.json
      Turn scan_html.py --json output (and render_page.js --probes output) into findings entries. The same defect on
      several pages (same test, same element) becomes ONE finding that lists its pages.
  node render_page.js --annotate findings.json --out shots/        # screenshots (web); android_audit.py annotate (apps)
  build_report.py build findings.annotated.json --out rapport.html [--grid grille.csv] [--pdf rapport.pdf] [--lang fr]

What `build` writes: notice, summary (rate, status, counts), scope and sample, results per page, opinion, technical
annex by topic and criterion with one card per non-conformity, then what remains to verify or test. In French
reports on RAWeb or RGAA, each topic opens with the SIP's recommendation and each criterion with the SIP's
explanation of why it matters (references/data/sip-report-wording-fr.json), so a finding only needs its own facts.
Findings whose status is "to-verify" are listed in a compact table, not as cards.

The findings file schema is documented in references/report-builder.md. Images are embedded as data URIs so the
HTML is one file; --pdf prints it to a tagged A4 PDF through render_page.js (needs Node and Playwright).
"""
import argparse, base64, datetime, html, json, os, re, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "..", "references", "data")
sys.path.insert(0, HERE)

L = {
    "fr": {
        "report": "Rapport d'audit d'accessibilité", "notice_h": "Avertissement", "summary": "Synthèse", "scope": "Périmètre et méthode",
        "sample": "Échantillon", "env": "Environnement de test", "results": "Résultats par page", "per_page": "Critères applicables, conformes et non testés, et taux, pour chaque page", "opinion": "Avis",
        "annex": "Annexe technique", "remaining": "Reste à vérifier et à tester", "page": "Page", "title": "Titre", "url": "Adresse",
        "standard": "Référentiel", "date": "Date", "auditor": "Auditeur", "site": "Site", "method": "Méthode",
        "rate": "Taux de conformité", "provisional": "provisoire", "level": "Niveau général", "counts": "Critères du référentiel",
        "C": "conformes", "NC": "non conformes", "NA": "non applicables", "NT": "non testés",
        "statuses": {"full": "totalement conforme", "partial": "partiellement conforme", "none": "non conforme"},
        "blocking": "Les non-conformités les plus bloquantes pour les utilisateurs concernent :",
        "finding": "Constat", "criterion": "Critère", "test": "Test", "pages": "Pages", "element": "Élément concerné",
        "problem": "Problème", "impact": "Impact", "fix": "Correction", "priority": "Priorité", "applicable": "Applicables",
        "rate_col": "Taux", "figure": "Capture d'écran annotée : l'élément concerné est entouré en rouge", "sr": "Lecteur d'écran",
        "mock": "simulation, pas une preuve", "shot_alt": "Capture d'écran du constat", "no_shot": "Pas de capture pour ce constat",
        "toc": "Sommaire", "skip": "Aller au contenu", "generated": "Rapport généré le", "stmt": "Déclaration d'accessibilité",
        "topic": "Thématique", "how": "Comment tester", "no_findings": "Aucune non-conformité relevée.", "reco": "Recommandation",
        "why": "Pourquoi c'est important", "to_verify": "Points relevés automatiquement, à vérifier par l'auditeur",
        "not_tested": "Critères non testés", "what": "Point à vérifier", "level_col": "Niveau", "findings_n": "non-conformité(s) détaillée(s)",
        "guidance_src": "Recommandations et explications des critères : Service information et presse (simplA11yGenReport, licence MIT).",
        "notice": "Ce rapport a été produit avec une aide automatisée (analyse du code et du DOM rendu). Il peut comporter des erreurs ou des omissions. Il ne remplace ni un audit de conformité réalisé par un auditeur sur l'échantillon complet avec les technologies d'assistance de l'environnement de test, ni des tests avec des utilisateurs en situation de handicap. Les taux indiqués sont provisoires tant que chaque critère applicable n'a pas été testé par une personne ; l'absence de constat sur un critère signifie « non testé », pas « conforme ».",
    },
    "en": {
        "report": "Accessibility audit report", "notice_h": "Notice", "summary": "Summary", "scope": "Scope and method",
        "sample": "Sample", "env": "Test environment", "results": "Results per page", "per_page": "Applicable, compliant and untested criteria, and rate, for each page", "opinion": "Opinion",
        "annex": "Technical annex", "remaining": "Still to verify and to test", "page": "Page", "title": "Title", "url": "Address",
        "standard": "Standard", "date": "Date", "auditor": "Auditor", "site": "Site", "method": "Method",
        "rate": "Compliance rate", "provisional": "provisional", "level": "Overall level", "counts": "Criteria of the standard",
        "C": "compliant", "NC": "non-compliant", "NA": "not applicable", "NT": "not tested",
        "statuses": {"full": "fully compliant", "partial": "partially compliant", "none": "non-compliant"},
        "blocking": "The most blocking non-conformities for users concern:",
        "finding": "Finding", "criterion": "Criterion", "test": "Test", "pages": "Pages", "element": "Element concerned",
        "problem": "Problem", "impact": "Impact", "fix": "Fix", "priority": "Priority", "applicable": "Applicable",
        "rate_col": "Rate", "figure": "Annotated screenshot: the element concerned is outlined in red", "sr": "Screen reader",
        "mock": "mock, not evidence", "shot_alt": "Screenshot of finding", "no_shot": "No screenshot for this finding",
        "toc": "Contents", "skip": "Skip to content", "generated": "Report generated on", "stmt": "Accessibility statement",
        "topic": "Topic", "how": "How to test", "no_findings": "No non-conformity recorded.", "reco": "Recommendation",
        "why": "Why it matters", "to_verify": "Points raised automatically, to be verified by the auditor",
        "not_tested": "Criteria not tested", "what": "Point to verify", "level_col": "Level", "findings_n": "detailed non-conformities",
        "guidance_src": "",
        "notice": "This report was produced with an automated aid (analysis of the code and of the rendered DOM). It may contain errors or omissions. It does not replace a conformity audit carried out by an auditor on the full sample with the assistive technologies of the test environment, nor testing with disabled users. Rates are provisional until every applicable criterion has been tested by a person; the absence of a finding on a criterion means not tested, not compliant.",
    },
}
STD_NAMES = {"raweb": "RAWeb 1.1", "rgaa": "RGAA 4.1.2", "raam": "RAAM 1.1"}


# ---------------------------------------------------------------- small helpers
def esc(s):
    return html.escape(str(s if s is not None else ""), quote=True)


def key(cid):
    try:
        return tuple(int(x) for x in str(cid).split("."))
    except ValueError:
        return (999,)


def load_std(standard, lang):
    name = {"raweb": f"raweb-1.1-{lang}.json", "rgaa": "rgaa-4.1.2-fr.json", "raam": f"raam-1.1-{lang}.json"}[standard]
    std = json.load(open(os.path.join(DATA, name), encoding="utf-8"))
    crit, topics = {}, {}
    for t in std["topics"]:
        topics[t["number"]] = t["title"]
        for c in t["criteria"]:
            crit[c["id"]] = {"level": c["level"], "title": re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", c["title"]), "topic": t["number"]}
    return crit, topics


def load_guidance():
    """SIP wording: {topic number: recommendation}, {criterion id: (entry key, title, explanation)}."""
    try:
        d = json.load(open(os.path.join(DATA, "sip-report-wording-fr.json"), encoding="utf-8"))
    except (OSError, ValueError):
        return {}, {}
    topics = {int(t["num"]): t.get("desc", "") for t in d.get("topics", [])}
    crit = {}
    for tn, entries in d.get("solutions", {}).items():
        for i, e in enumerate(entries):
            for c in e.get("criterias", []):
                crit.setdefault(c, (f"{tn}-{i}", e.get("title", ""), e.get("desc", "")))
    return topics, crit


def data_uri(path):
    ext = os.path.splitext(path)[1].lower().lstrip(".") or "png"
    mime = {"png": "image/png", "jpg": "image/jpeg", "jpeg": "image/jpeg", "gif": "image/gif", "webp": "image/webp", "svg": "image/svg+xml"}.get(ext, "image/png")
    return f"data:{mime};base64," + base64.b64encode(open(path, "rb").read()).decode()


def md_inline(s, links=False):
    """Inline formatting: backticks to <code>, line breaks kept, optional [text](url) links; a line starting with
    {lang=xx} is wrapped in <span lang="xx"> so a language change is marked (criterion 8.7)."""
    out = []
    for line in str(s).split("\n"):
        m = re.match(r"^\{lang=([A-Za-z]{2,3}(?:-[A-Za-z0-9]{2,8})?)\}\s*(.*)$", line)
        body = esc(m.group(2) if m else line)
        body = re.sub(r"`([^`]+)`", r"<code>\1</code>", body)
        if links:
            body = re.sub(r"\[([^\]]+)\]\((https?://[^)\s]+)\)", r'<a href="\2">\1</a>', body)
        out.append(f'<span lang="{esc(m.group(1))}">{body}</span>' if m else body)
    return "<br>".join(x for x in out if x.strip() or len(out) == 1)


def paragraphs(s, cls=""):
    """Text field → one <p> per paragraph (blank line separated); single line breaks are kept."""
    blocks = [b for b in re.split(r"\n\s*\n", str(s).strip()) if b.strip()]
    c = f' class="{cls}"' if cls else ""
    return "".join(f"<p{c}>{md_inline(b)}</p>" for b in blocks)


def looks_like_code(s):
    t = str(s).strip()
    return t.startswith("<") and ">" in t and "`" not in t


def fmt_rate(x, lang):
    """Rates are printed with a decimal comma in French reports."""
    s = str(x)
    return s.replace(".", ",") if str(lang).lower().startswith("fr") else s


def priority_class(p):
    t = str(p or "").strip().lower()
    if t.startswith(("bloq", "block", "crit", "high")):
        return "high"
    if t.startswith(("maj", "med")):
        return "medium"
    if t.startswith(("min", "low")):
        return "low"
    return ""


# ---------------------------------------------------------------- bootstrap
def finding_key(f):
    """Identity of a defect across pages: test + selector; without a selector, test + element text; for page-level
    findings (no element at all), test + message with the numbers removed."""
    test = f.get("test") or f.get("criterion")
    if f.get("selector"):
        return (test, f["selector"], "")
    if f.get("element"):
        return (test, "", re.sub(r"\s+", " ", f["element"])[:120])
    return (test, "", "msg:" + re.sub(r"\d+", "#", f.get("problem") or "")[:160])


def add_finding(base, index, new, page):
    """Add a finding, or add the page to an identical one (same test and element) recorded on another page."""
    k = finding_key(new)
    if k in index:
        old = index[k]
        if page not in old["pages"]:
            old["pages"].append(page)
        return False
    new["id"] = f"F{len(base['findings']) + 1:03d}"
    base["findings"].append(new); index[k] = new
    return True


def probe_findings(p, page, url):
    """Findings from render_page.js --probes output: measured on the rendered page."""
    out = []
    mk = lambda crit, test, status, problem, sel=None, el=None: out.append({"criterion": crit, "test": test, "status": status, "pages": [page], "url": url,
                                                                            "selector": sel, "element": el, "problem": problem, "impact": "", "fix": "", "priority": "", "source": "probes"})
    for c in (p.get("contrast") or {}).get("belowThreshold", []):
        mk("3.2", "3.2.1" if c.get("needed") == 4.5 else "3.2.2", "NC", f'Text "{c.get("text", "")}": contrast {c.get("ratio")}:1 ({c.get("fg")} on {c.get("bg")}, {c.get("size")}px{" bold" if c.get("bold") else ""}), {c.get("needed")}:1 needed.', c.get("selector"), c.get("element"))
    for c in (p.get("contrast") or {}).get("unresolved", [])[:10]:
        mk("3.2", "3.2.1", "to-verify", f'Text "{c.get("text", "")}" sits over {c.get("over")}: measure the contrast on a screenshot.', c.get("selector"))
    for f in (p.get("focus") or {}).get("noVisibleIndicator", []):
        mk("10.7", "10.7.1", "to-verify", f'No visible change when this element receives the keyboard focus (outline: {f.get("outline")}).', f.get("selector"), f.get("element"))
    for f in (p.get("focus") or {}).get("notVisibleWhenFocused", []):
        mk("12.8", "12.8.1", "to-verify", "This element receives the keyboard focus while it is not visible (zero size or off-screen).", f.get("selector"), f.get("element"))
    r = p.get("reflow320") or {}
    if r.get("horizontalScroll"):
        offs = r.get("offenders") or [{}]
        mk("10.11", "10.11.1", "NC", f'At 320 px wide the page scrolls horizontally by {r.get("overflowPx")} px; widest element: {offs[0].get("element", "not identified")}.', offs[0].get("selector"), offs[0].get("element"))
    z = p.get("zoom200") or {}
    if z.get("horizontalScroll"):
        offs = z.get("offenders") or [{}]
        mk("10.4", "10.4.1", "to-verify", f'At 200 % zoom the page scrolls horizontally by {z.get("overflowPx")} px: check that no text is lost.', offs[0].get("selector"), offs[0].get("element"))
    for c in z.get("clipped", [])[:10]:
        if not c.get("ellipsis"):
            mk("10.4", "10.4.1", "to-verify", f'Text "{c.get("text", "")}" is cut off by its container at 200 % zoom.', c.get("selector"))
    for c in (p.get("textSpacing") or {}).get("newlyClipped", [])[:10]:
        mk("10.12", "10.12.1", "to-verify", f'Text "{c.get("text", "")}" is cut off when the WCAG text-spacing values are applied.', c.get("selector"))
    return out


def cmd_bootstrap(a):
    scan = json.load(open(a.scan, encoding="utf-8"))
    base = json.load(open(a.append, encoding="utf-8")) if a.append and os.path.exists(a.append) else {"findings": []}
    base.setdefault("findings", []); base.setdefault("sample", [])
    base.setdefault("standard", "raweb" if "RAWeb" in scan.get("standard", "") else "rgaa")
    if not any(p.get("id") == a.page for p in base["sample"]):
        base["sample"].append({"id": a.page, "title": a.title or a.page, "url": a.url})
    index = {finding_key(f): f for f in base["findings"]}
    added = merged = 0
    candidates = []
    for f in scan.get("findings", []):
        if f.get("status") not in ("fail", "review") or f.get("criterion") in ("0.0", "0"):
            continue
        candidates.append({"criterion": f["criterion"], "test": f.get("test"), "status": "NC" if f["status"] == "fail" else "to-verify", "pages": [a.page], "url": a.url,
                           "selector": f.get("selector"), "element": f.get("element"), "line": f.get("line"), "problem": f["message"], "impact": "", "fix": "", "priority": ""})
    if a.probes:
        candidates += probe_findings(json.load(open(a.probes, encoding="utf-8")), a.page, a.url)
    for c in candidates:
        if a.fail_only and c["status"] != "NC":
            continue
        if add_finding(base, index, c, a.page):
            added += 1
        else:
            merged += 1
    json.dump(base, sys.stdout, ensure_ascii=False, indent=1); print()
    print(f"{a.page}: {added} new finding(s), {merged} already recorded on another page (page added to them); {len(base['findings'])} in total", file=sys.stderr)


# ---------------------------------------------------------------- build: sections
def rate_class(rate):
    try:
        r = float(rate)
    except (TypeError, ValueError):
        return ""
    return "ok" if r >= 100 else "mid" if r >= 50 else "low"


def per_page_table(grid_path, lang, T):
    try:
        import audit_grid
        pages, grid = audit_grid.read_grid(grid_path)
        res = audit_grid.compute(pages, grid, {})
    except Exception as e:  # the report must still build without the grid
        return f"<p>{esc(T['results'])}: {esc(str(e))}</p>", None
    rows = []
    for p, r in res["pages"].items():
        rate = r["rate"]
        bar = f'<span class="bar {rate_class(rate)}" aria-hidden="true"><span style="width:{max(0, min(100, float(rate))):.0f}%"></span></span>' if rate is not None else ""
        rows.append(f'<tr><th scope="row">{esc(p)}</th><td class="num">{r["applicable"]}</td><td class="num">{r["compliant"]}</td><td class="num">{r["not_tested"]}</td>'
                    f'<td class="num rate">{esc(fmt_rate(rate, lang)) + " %" if rate is not None else "–"}{bar}</td></tr>')
    cap = lambda k: esc(T[k][:1].upper() + T[k][1:])
    table = (f'<table class="data"><caption>{esc(T["per_page"])}</caption><thead><tr><th scope="col">{esc(T["page"])}</th><th scope="col" class="num">{cap("applicable")}</th>'
             f'<th scope="col" class="num">{cap("C")}</th><th scope="col" class="num">{cap("NT")}</th><th scope="col" class="num">{esc(T["rate_col"])}</th></tr></thead><tbody>{"".join(rows)}</tbody></table>')
    return table, res["site"]


def section_summary(T, lang, summary):
    h = [f'<section aria-labelledby="summary"><h2 id="summary"><span class="num-h">1</span>{esc(T["summary"])}</h2>']
    c = summary.get("counts") or {}
    has_rate = summary.get("rate") is not None
    if has_rate or c:
        h.append('<div class="scoreboard">')
        if has_rate:
            st_key = summary.get("status"); st = T["statuses"].get(st_key, st_key or "")
            prov = f' <span class="prov">({esc(T["provisional"])})</span>' if summary.get("provisional") else ""
            h.append(f'<div class="score {rate_class(summary["rate"])}"><p class="score-label">{esc(T["rate"])}{prov}</p>'
                     f'<p class="score-value">{esc(fmt_rate(summary["rate"], lang))}&nbsp;%</p>'
                     + (f'<p class="score-status"><span class="pill st-{esc(st_key or "none")}">{esc(st)}</span></p>' if st else "") + "</div>")
        if c:
            tiles = "".join(f'<div class="stat s-{k.lower()}"><dt>{esc(T[k])}</dt><dd>{esc(c.get(k, 0))}</dd></div>' for k in ("C", "NC", "NA", "NT"))
            total = sum(int(c.get(k, 0) or 0) for k in ("C", "NC", "NT")) or 1
            seg = "".join(f'<span class="seg s-{k.lower()}" style="width:{100 * int(c.get(k, 0) or 0) / total:.2f}%"></span>' for k in ("C", "NC", "NT"))
            h.append(f'<div class="stats-wrap"><p class="stats-title" id="counts-h">{esc(T["counts"])}</p><dl class="stats" aria-labelledby="counts-h">{tiles}</dl><div class="stack" aria-hidden="true">{seg}</div></div>')
        h.append("</div>")
    if summary.get("level"):
        h.append(f'<p class="level">{esc(T["level"])} : <strong>{esc(summary["level"])}</strong></p>')
    if summary.get("text"):
        h.append(paragraphs(summary["text"]))
    h.append("</section>")
    return "".join(h)


def section_scope(T, doc):
    h = [f'<section aria-labelledby="scope"><h2 id="scope"><span class="num-h">2</span>{esc(T["scope"])}</h2>']
    if doc.get("method"):
        h.append(paragraphs(doc["method"]))
    if doc.get("sample"):
        rows = "".join(f'<tr><th scope="row">{esc(p.get("id", ""))}</th><td>{esc(p.get("title", ""))}</td><td class="url">'
                       + (f'<a href="{esc(p["url"])}">{esc(p["url"])}</a>' if str(p.get("url", "")).startswith("http") else esc(p.get("url", ""))) + "</td></tr>" for p in doc["sample"])
        h.append(f'<table class="data"><caption>{esc(T["sample"])}</caption><thead><tr><th scope="col">N°</th><th scope="col">{esc(T["title"])}</th><th scope="col">{esc(T["url"])}</th></tr></thead><tbody>{rows}</tbody></table>')
    if doc.get("statement"):
        h.append(f'<h3>{esc(T["stmt"])}</h3>{paragraphs(doc["statement"])}')
    if doc.get("environment"):
        h.append(f'<h3>{esc(T["env"])}</h3><ul>' + "".join(f"<li>{md_inline(e)}</li>" for e in doc["environment"]) + "</ul>")
    h.append("</section>")
    return "".join(h)


def finding_card(T, f, base_dir):
    fid = esc(f.get("id", "")); pc = priority_class(f.get("priority"))
    chips = [f'<span class="pill st-nc">{esc(f.get("status") or "NC")}</span>']
    if f.get("priority"):
        chips.append(f'<span class="pill prio-{pc or "none"}">{esc(T["priority"])} : {esc(f["priority"])}</span>')
    if f.get("pages"):
        chips.append(f'<span class="pages"><span class="lbl">{esc(T["pages"])}</span> {esc(", ".join(f["pages"]))}</span>')
    h = [f'<article class="finding{" p-" + pc if pc else ""}" aria-labelledby="f-{fid}">',
         f'<h5 id="f-{fid}"><span class="fid">{fid}</span>{esc(T["finding"])}' + (f' · {esc(T["test"])} {esc(f["test"])}' if f.get("test") else "") + "</h5>",
         f'<p class="chips">{" ".join(chips)}</p>', '<dl class="facts">']
    if f.get("element"):
        h.append(f'<dt>{esc(T["element"])}</dt><dd><pre class="code"><code>{esc(f["element"])}</code></pre></dd>')
    for k in ("problem", "impact", "fix"):
        if f.get(k):
            body = f'<pre class="code"><code>{esc(f[k])}</code></pre>' if k == "fix" and looks_like_code(f[k]) else paragraphs(f[k])
            h.append(f'<dt>{esc(T[k])}</dt><dd>{body}</dd>')
    for ev in f.get("nvda") or []:
        heard = " / ".join(f"« {esc(x)} »" for x in (ev.get("onFocus"), ev.get("lineRead")) if x)
        tag = f' <span class="pill prio-none">{esc(T["mock"])}</span>' if ev.get("mock") else ""
        h.append(f'<dt>{esc(T["sr"])} <span class="sub">{esc(ev.get("screenReader") or "NVDA")}, {esc(ev.get("browser") or "")}</span></dt><dd><p>{heard or "–"}'
                 + (f" — {esc(ev['verdict'])}" if ev.get("verdict") else "") + tag + "</p></dd>")
    h.append("</dl>")
    shot = f.get("screenshot")
    if shot:
        sp = shot if os.path.isabs(shot) else os.path.join(base_dir, shot)
        if os.path.exists(sp):
            cap = f.get("caption") or T["figure"]
            alt = f.get("screenshot_alt") or f"{T['shot_alt']} {f.get('id', '')}".strip()
            h.append(f'<figure role="figure" aria-label="{esc(cap)}"><img src="{data_uri(sp)}" alt="{esc(alt)}"><figcaption>{esc(cap)}</figcaption></figure>')
    elif f.get("screenshot_note"):
        h.append(f'<p class="note">{esc(T["no_shot"])} ({esc(f["screenshot_note"])}).</p>')
    h.append("</article>")
    return "".join(h)


def section_annex(T, cards, crit, topics, base_dir, g_topics, g_crit):
    h = [f'<section aria-labelledby="annex"><h2 id="annex"><span class="num-h">5</span>{esc(T["annex"])}</h2>']
    if not cards:
        h.append(f'<p>{esc(T["no_findings"])}</p></section>')
        return "".join(h)
    by_topic = {}
    for f in cards:
        tn = crit.get(f.get("criterion"), {}).get("topic") or int(str(f.get("criterion", "0")).split(".")[0] or 0)
        by_topic.setdefault(tn, {}).setdefault(f.get("criterion"), []).append(f)
    shown = set()
    for tn in sorted(by_topic):
        h.append(f'<section class="topic" aria-labelledby="topic-{tn}"><h3 id="topic-{tn}"><span class="topic-n">{esc(T["topic"])} {tn}</span>{esc(topics.get(tn, ""))}</h3>')
        if g_topics.get(tn):
            h.append(f'<p class="reco"><strong>{esc(T["reco"])}.</strong> {md_inline(g_topics[tn], links=True)}</p>')
        for cid in sorted(by_topic[tn], key=key):
            info = crit.get(cid, {})
            h.append(f'<h4 id="crit-{esc(cid).replace(".", "-")}"><span class="cid">{esc(cid)}</span><span class="ctitle">{esc(info.get("title", ""))}</span>'
                     f'<span class="lvl">{esc(T["level_col"])} {esc(info.get("level", "?"))}</span></h4>')
            g = g_crit.get(cid)
            if g and g[0] not in shown:
                shown.add(g[0])
                h.append(f'<div class="why"><p class="why-h">{esc(T["why"])}' + (f" : {esc(g[1])}" if g[1] else "") + f'</p><p>{md_inline(g[2], links=True)}</p></div>')
            h += [finding_card(T, f, base_dir) for f in by_topic[tn][cid]]
        h.append("</section>")
    h.append("</section>")
    return "".join(h)


def section_remaining(T, doc, to_verify, crit):
    h = [f'<section aria-labelledby="remaining"><h2 id="remaining"><span class="num-h">6</span>{esc(T["remaining"])}</h2>']
    if doc.get("not_tested"):
        rows = "".join(f"<tr><td>{md_inline(n.get('criteria', ''))}</td><td>{md_inline(n.get('how', ''))}</td></tr>" for n in doc["not_tested"])
        h.append(f'<table class="data"><caption>{esc(T["not_tested"])}</caption><thead><tr><th scope="col">{esc(T["criterion"])}</th><th scope="col">{esc(T["how"])}</th></tr></thead><tbody>{rows}</tbody></table>')
    if to_verify:
        rows = "".join(f'<tr><th scope="row">{esc(f.get("test") or f.get("criterion") or "")}</th><td>{esc(", ".join(f.get("pages") or []))}</td>'
                       f'<td>{md_inline(f.get("problem", ""))}' + (f'<br><code>{esc(str(f["element"])[:140])}</code>' if f.get("element") else "") + "</td></tr>"
                       for f in sorted(to_verify, key=lambda f: key(f.get("test") or f.get("criterion") or "")))
        h.append(f'<table class="data small"><caption>{esc(T["to_verify"])} ({len(to_verify)})</caption><thead><tr><th scope="col">{esc(T["test"])}</th><th scope="col">{esc(T["pages"])}</th><th scope="col">{esc(T["what"])}</th></tr></thead><tbody>{rows}</tbody></table>')
    if not doc.get("not_tested") and not to_verify:
        h.append("<p>–</p>")
    h.append("</section>")
    return "".join(h)


def cmd_build(a):
    doc = json.load(open(a.findings, encoding="utf-8"))
    lang = a.lang or doc.get("lang") or "fr"
    fr = lang.lower().startswith("fr")
    T = L["fr"] if fr else L["en"]
    standard = doc.get("standard", "raweb")
    crit, topics = load_std(standard, "fr" if fr else "en")
    g_topics, g_crit = load_guidance() if (fr and standard in ("raweb", "rgaa") and not a.no_guidance) else ({}, {})
    base_dir = os.path.dirname(os.path.abspath(a.findings))
    findings = doc.get("findings", [])
    cards = [f for f in findings if str(f.get("status", "NC")).lower() not in ("to-verify", "to verify", "à vérifier", "review")]
    to_verify = [f for f in findings if f not in cards]
    site = doc.get("site", "")
    title = doc.get("title") or " — ".join(x for x in (T["report"], site, STD_NAMES.get(standard, standard)) if x)
    summary = dict(doc.get("summary", {})); opinion = doc.get("opinion", {})
    grid_html, site_res = per_page_table(a.grid, lang, T) if a.grid else ("", None)
    if site_res and site_res.get("rate") is not None:
        summary.setdefault("rate", site_res["rate"]); summary.setdefault("status", site_res["status"]); summary.setdefault("provisional", bool(site_res["not_tested"]))
        summary.setdefault("counts", {"C": len(site_res["compliant"]), "NC": len(site_res["non_compliant"]), "NA": len(site_res["not_applicable"]), "NT": len(site_res["not_tested"])})

    meta = [(T["standard"], STD_NAMES.get(standard, standard))]
    if site:
        meta.append((T["site"], site))
    if doc.get("date"):
        meta.append((T["date"], doc["date"]))
    if doc.get("auditor"):
        meta.append((T["auditor"], doc["auditor"]))
    secs = [("summary", T["summary"]), ("scope", T["scope"]), ("results", T["results"]), ("opinion", T["opinion"]), ("annex", T["annex"]), ("remaining", T["remaining"])]
    parts = [
        f'<!DOCTYPE html><html lang="{esc(lang)}"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>{esc(title)}</title><style>{CSS}</style></head><body>',
        f'<a class="skip" href="#main">{esc(T["skip"])}</a>',
        f'<header class="doc-head"><p class="eyebrow">{esc(T["report"])}</p><h1>{esc(title)}</h1><dl class="meta">' + "".join(f"<div><dt>{esc(k)}</dt><dd>{esc(v)}</dd></div>" for k, v in meta) + "</dl></header>",
        f'<main id="main"><section class="notice" aria-labelledby="notice"><h2 id="notice">{esc(T["notice_h"])}</h2><p>{esc(doc.get("notice") or T["notice"])}</p></section>',
        f'<nav class="toc" aria-labelledby="toc"><h2 id="toc">{esc(T["toc"])}</h2><ol>' + "".join(f'<li><a href="#{i}">{esc(n)}</a></li>' for i, n in secs) + "</ol></nav>",
        section_summary(T, lang, summary),
        section_scope(T, doc),
        f'<section aria-labelledby="results"><h2 id="results"><span class="num-h">3</span>{esc(T["results"])}</h2>{grid_html}' + (paragraphs(doc["results_text"]) if doc.get("results_text") else ("" if grid_html else "<p>–</p>")) + "</section>",
        f'<section aria-labelledby="opinion"><h2 id="opinion"><span class="num-h">4</span>{esc(T["opinion"])}</h2>' + (paragraphs(opinion["text"]) if opinion.get("text") else "")
        + (f'<p>{esc(T["blocking"])}</p><ul class="blocking">' + "".join(f"<li>{md_inline(b)}</li>" for b in opinion["blocking"]) + "</ul>" if opinion.get("blocking") else "")
        + ("" if opinion.get("text") or opinion.get("blocking") else "<p>–</p>") + "</section>",
        section_annex(T, cards, crit, topics, base_dir, g_topics, g_crit),
        section_remaining(T, doc, to_verify, crit),
        f'</main><footer><p>{esc(T["generated"])} {datetime.date.today().isoformat()} · rgaa-raweb-audit' + (f' · {esc(T["guidance_src"])}' if g_crit and T["guidance_src"] else "") + "</p></footer></body></html>",
    ]
    out = a.out or os.path.splitext(a.findings)[0] + ".html"
    open(out, "w", encoding="utf-8").write("".join(parts))
    print(f"wrote {out} ({os.path.getsize(out) // 1024} KB, {len(cards)} finding card(s), {len(to_verify)} point(s) to verify)")
    if a.pdf:
        r = subprocess.run(["node", os.path.join(HERE, "render_page.js"), "--print", out, "--pdf", a.pdf], capture_output=True, text=True)
        print(r.stdout.strip() or r.stderr.strip())


CSS = """
:root{--ink:#1b2430;--muted:#566173;--line:#dfe4ec;--soft:#f5f7fa;--accent:#1d4f91;--accent-soft:#e9f0fa;
--ok:#17693b;--ok-soft:#e4f3ea;--bad:#a82a1f;--bad-soft:#fbe9e7;--mid:#8a5300;--mid-soft:#fdf0d8;--na:#566173;--na-soft:#eef1f5}
*{box-sizing:border-box}
html{font:16px/1.55 system-ui,-apple-system,"Segoe UI",Roboto,"Helvetica Neue",Arial,sans-serif;color:var(--ink);background:#fff}
body{margin:0;padding:0 20px}
main,.doc-head,footer{max-width:880px;margin:0 auto}
.skip{position:absolute;left:-9999px}.skip:focus{position:static;display:inline-block;margin:8px 0;padding:8px 12px;background:var(--accent);color:#fff}
a{color:var(--accent);text-underline-offset:.15em}a:focus-visible{outline:3px solid var(--accent);outline-offset:2px;border-radius:2px}
h1,h2,h3,h4,h5{line-height:1.25;margin:0}p{margin:.6em 0}ul,ol{margin:.6em 0;padding-left:1.3em}li{margin:.25em 0}
.doc-head{padding:44px 0 22px;border-bottom:1px solid var(--line)}
.eyebrow{margin:0 0 .5em;font-size:.8rem;font-weight:700;letter-spacing:.09em;text-transform:uppercase;color:var(--accent)}
h1{font-size:1.85rem;font-weight:750;letter-spacing:-.01em;max-width:30ch}
.meta{display:flex;flex-wrap:wrap;gap:6px 28px;margin:18px 0 0}.meta div{min-width:0}.meta dt{font-size:.74rem;font-weight:600;letter-spacing:.06em;text-transform:uppercase;color:var(--muted)}.meta dd{margin:0;font-size:.95rem}
.notice{margin:22px 0 0;padding:12px 16px;background:var(--mid-soft);border-left:4px solid var(--mid);border-radius:0 6px 6px 0;font-size:.92rem}
.notice h2{font-size:.8rem;letter-spacing:.07em;text-transform:uppercase;color:var(--mid);margin:0 0 .2em;padding:0;border:0}.notice p{margin:0}
.toc{margin:20px 0 0;font-size:.92rem}.toc h2{font-size:.8rem;letter-spacing:.07em;text-transform:uppercase;color:var(--muted);margin:0 0 .3em;padding:0;border:0}
.toc ol{list-style:none;padding:0;margin:0;display:flex;flex-wrap:wrap;gap:4px 18px;counter-reset:t}.toc li{counter-increment:t;margin:0}.toc li::before{content:counter(t) ". ";color:var(--muted)}
main>section{margin-top:44px}
main>section>h2{font-size:1.35rem;font-weight:700;padding-bottom:10px;border-bottom:2px solid var(--ink);margin-bottom:16px;display:flex;align-items:baseline;gap:12px}
.num-h{font-size:.85rem;font-weight:700;color:#fff;background:var(--ink);border-radius:4px;padding:2px 8px}
h3{font-size:1.08rem;font-weight:700;margin:1.6em 0 .5em}
.scoreboard{display:grid;grid-template-columns:minmax(200px,260px) 1fr;gap:18px;margin:4px 0 14px}
.score{border:1px solid var(--line);border-radius:10px;padding:16px 18px;background:var(--soft)}
.score-label{margin:0;font-size:.78rem;font-weight:600;letter-spacing:.05em;text-transform:uppercase;color:var(--muted)}.prov{text-transform:none;letter-spacing:0;font-weight:500}
.score-value{margin:.1em 0 .15em;font-size:2.7rem;font-weight:750;line-height:1.1;font-variant-numeric:tabular-nums}.score.ok .score-value{color:var(--ok)}.score.mid .score-value{color:var(--mid)}.score.low .score-value{color:var(--bad)}
.score-status{margin:0}
.stats-wrap{border:1px solid var(--line);border-radius:10px;padding:16px 18px}
.stats-title{margin:0 0 8px;font-size:.78rem;font-weight:600;letter-spacing:.05em;text-transform:uppercase;color:var(--muted)}
.stats{display:grid;grid-template-columns:repeat(4,1fr);gap:10px;margin:0}.stat{min-width:0}
.stat dt{font-size:.82rem;color:var(--muted);order:2}.stat{display:flex;flex-direction:column}.stat dd{margin:0;font-size:1.7rem;font-weight:700;line-height:1.15;font-variant-numeric:tabular-nums;order:1}
.stat.s-c dd{color:var(--ok)}.stat.s-nc dd{color:var(--bad)}.stat.s-nt dd{color:var(--mid)}.stat.s-na dd{color:var(--na)}
.stack{display:flex;height:8px;border-radius:4px;overflow:hidden;background:var(--na-soft);margin-top:12px}.seg.s-c{background:var(--ok)}.seg.s-nc{background:var(--bad)}.seg.s-nt{background:#d9a441}
.level{margin:.2em 0 1em}
.pill{display:inline-block;font-size:.78rem;font-weight:650;line-height:1.5;padding:1px 10px;border-radius:999px;border:1px solid transparent;white-space:nowrap}
.st-full{background:var(--ok-soft);color:var(--ok);border-color:#b9dfc8}.st-partial{background:var(--mid-soft);color:var(--mid);border-color:#f0d49a}.st-none,.st-nc{background:var(--bad-soft);color:var(--bad);border-color:#f1c1bb}
.prio-high{background:var(--bad);color:#fff}.prio-medium{background:var(--mid-soft);color:var(--mid);border-color:#f0d49a}.prio-low,.prio-none{background:var(--na-soft);color:var(--na);border-color:var(--line)}
table.data{border-collapse:collapse;width:100%;margin:1em 0 1.2em;font-size:.93rem}
table.data caption{text-align:left;font-size:.78rem;font-weight:600;letter-spacing:.05em;text-transform:uppercase;color:var(--muted);padding-bottom:6px}
table.data th,table.data td{padding:8px 10px;text-align:left;vertical-align:top;border-bottom:1px solid var(--line)}
table.data thead th{font-size:.8rem;font-weight:600;color:var(--muted);border-bottom:2px solid var(--line);white-space:nowrap}
table.data tbody th{font-weight:600}table.data .num{text-align:right;font-variant-numeric:tabular-nums}table.data .url{word-break:break-all;font-size:.88rem}
table.data.small{font-size:.86rem}table.data.small td,table.data.small th{padding:6px 8px}
.rate{white-space:nowrap}.bar{display:inline-block;vertical-align:middle;width:72px;height:6px;margin-left:10px;border-radius:3px;background:var(--na-soft);overflow:hidden}.bar span{display:block;height:100%;background:var(--mid)}.bar.ok span{background:var(--ok)}.bar.low span{background:var(--bad)}
.blocking{padding-left:1.2em}.blocking li{margin:.4em 0}
.topic{margin-top:34px}
.topic>h3{font-size:1.15rem;margin:0 0 .5em;padding:10px 14px;background:var(--soft);border-radius:8px;display:flex;flex-wrap:wrap;align-items:baseline;gap:4px 12px}
.topic-n{font-size:.76rem;font-weight:700;letter-spacing:.07em;text-transform:uppercase;color:var(--accent)}
.reco{font-size:.92rem;color:var(--muted);margin:.5em 0 0}
h4{display:flex;flex-wrap:wrap;align-items:baseline;gap:6px 10px;font-size:1rem;font-weight:650;margin:26px 0 8px}
.cid{font-size:.85rem;font-weight:700;color:var(--accent);background:var(--accent-soft);border-radius:4px;padding:1px 8px;font-variant-numeric:tabular-nums}.ctitle{flex:1 1 20ch;min-width:0}
.lvl{font-size:.74rem;font-weight:600;color:var(--muted);border:1px solid var(--line);border-radius:4px;padding:0 6px;white-space:nowrap}
.why{font-size:.9rem;color:var(--muted);border-left:3px solid var(--line);padding:2px 0 2px 12px;margin:0 0 12px}.why p{margin:.25em 0}.why-h{font-weight:650;color:var(--ink)}
.finding{border:1px solid var(--line);border-radius:10px;padding:14px 18px 16px;margin:12px 0 16px;background:#fff}
.finding.p-high{border-left:4px solid var(--bad)}.finding.p-medium{border-left:4px solid #d9a441}.finding.p-low{border-left:4px solid #aab3c2}
h5{font-size:.95rem;font-weight:650;display:flex;align-items:baseline;gap:10px}
.fid{font:700 .8rem ui-monospace,Menlo,Consolas,monospace;color:#fff;background:var(--ink);border-radius:4px;padding:1px 7px}
.chips{display:flex;flex-wrap:wrap;align-items:center;gap:6px 8px;margin:8px 0 10px}.pages{font-size:.84rem;color:var(--muted)}.lbl{font-weight:600}
.facts{margin:0}.facts dt{font-size:.74rem;font-weight:700;letter-spacing:.06em;text-transform:uppercase;color:var(--muted);margin-top:12px}.facts dt .sub{text-transform:none;letter-spacing:0;font-weight:500}
.facts dd{margin:3px 0 0}.facts dd p{margin:.2em 0}
code{font:.88em ui-monospace,Menlo,Consolas,monospace;background:var(--soft);border-radius:3px;padding:.05em .3em;word-break:break-word}
pre.code{margin:0;padding:8px 10px;background:var(--soft);border:1px solid var(--line);border-radius:6px;white-space:pre-wrap;word-break:break-word;font-size:.86rem;line-height:1.45}pre.code code{background:none;padding:0;font-size:1em}
figure{margin:14px 0 0}figure img{display:block;max-width:100%;height:auto;border:1px solid var(--line);border-radius:6px}figcaption{font-size:.82rem;color:var(--muted);margin-top:5px}
.note{font-size:.86rem;color:var(--muted)}
footer{margin:48px auto 28px;padding-top:14px;border-top:1px solid var(--line);color:var(--muted);font-size:.82rem}
@media (max-width:640px){body{padding:0 14px}.scoreboard{grid-template-columns:1fr}.stats{grid-template-columns:repeat(2,1fr)}h1{font-size:1.5rem}
table.data{font-size:.82rem}table.data th,table.data td{padding:6px 4px;overflow-wrap:anywhere}table.data thead th,.rate{white-space:normal}.bar{display:none}.finding{padding:12px 12px 14px}}
@media print{html{font-size:10.5pt}body{padding:0}.skip,.toc{display:none}.doc-head{padding-top:0}main>section{margin-top:26px}
h2,h3,h4,h5{break-after:avoid;page-break-after:avoid}.scoreboard,figure,.why,tr{break-inside:avoid;page-break-inside:avoid}
figure img{max-height:88mm;width:auto}.facts dt{break-after:avoid}a{color:inherit;text-decoration:none}.finding{padding:10px 14px 12px}}
"""


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("bootstrap", help="findings from scan_html.py --json (and render_page.js --probes) output")
    b.add_argument("scan"); b.add_argument("--url", required=True); b.add_argument("--page", default="P01"); b.add_argument("--title")
    b.add_argument("--append", help="existing findings file to extend (identical findings are merged across pages)")
    b.add_argument("--probes", help="probes.json written by render_page.js --probes for the same page")
    b.add_argument("--fail-only", action="store_true", help="keep only likely non-conformities, drop the points to verify")
    c = sub.add_parser("build", help="HTML (and PDF) report from a findings file")
    c.add_argument("findings"); c.add_argument("--out"); c.add_argument("--grid"); c.add_argument("--pdf"); c.add_argument("--lang")
    c.add_argument("--no-guidance", action="store_true", help="do not insert the SIP recommendation and explanation texts")
    a = ap.parse_args()
    {"bootstrap": cmd_bootstrap, "build": cmd_build}[a.cmd](a)


if __name__ == "__main__":
    main()
