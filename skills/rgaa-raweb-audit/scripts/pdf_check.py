#!/usr/bin/env python3
"""pdf_check.py — first-level accessibility checks of downloadable PDF files (RGAA / RAWeb 13.3, RAAM 12.x).

  python3 pdf_check.py report.pdf other.pdf            # local files
  python3 pdf_check.py https://example.lu/doc.pdf      # a URL
  python3 pdf_check.py --links page.html --base https://example.lu/   # every document linked from a page
  python3 pdf_check.py doc.pdf --json

For each PDF it reports what can be read from the file structure, without any dependency:
  tagged          the document declares a structure tree (/MarkInfo /Marked true and /StructTreeRoot)
  language        /Lang in the catalog
  title           document title (XMP dc:title or the Info dictionary), and whether the viewer shows it
  text            fonts are present; "no" means an image-only document (a scan): nothing can be read aloud
  headings, figures with / without alternative (when tagged), bookmarks, form fields, encryption, page count

Verdict for criterion 13.3 ("does each downloadable office document have an accessible version?"):
  * untagged or image-only  → not accessible: NC unless an accessible alternative (HTML page, tagged version) is offered
  * tagged                  → necessary, NOT sufficient: reading order, heading levels, alternatives, tables and
                              forms still have to be checked in a PDF checker (PAC, Acrobat) and with a screen reader
Other office formats (docx, odt, xlsx, pptx…) found with --links are listed but not inspected.
This is a structural read, not a PDF/UA validation; an encrypted file hides its strings and is reported as such.
"""
import argparse, json, os, re, sys, urllib.parse, urllib.request, zlib
from html.parser import HTMLParser

DOC_EXT = (".pdf", ".doc", ".docx", ".odt", ".rtf", ".xls", ".xlsx", ".ods", ".ppt", ".pptx", ".odp", ".epub")


def decode_pdf_string(raw):
    """Literal or hex PDF string body → text (UTF-16BE with BOM, else PDFDocEncoding ≈ latin-1)."""
    if raw.startswith(b"\xfe\xff"):
        return raw[2:].decode("utf-16-be", errors="replace")
    return raw.decode("latin-1", errors="replace")


def literal(body):
    """Un-escape a PDF literal string body (between the outer parentheses)."""
    out = bytearray(); i = 0
    while i < len(body):
        c = body[i]
        if c == 0x5C and i + 1 < len(body):
            n = body[i + 1]
            if n in b"nrtbf":
                out.append({ord("n"): 10, ord("r"): 13, ord("t"): 9, ord("b"): 8, ord("f"): 12}[n]); i += 2
            elif 48 <= n <= 55:
                j = i + 1; k = 0
                while j < len(body) and k < 3 and 48 <= body[j] <= 55:
                    j += 1; k += 1
                out.append(int(body[i + 1:j], 8) & 255); i = j
            elif n in (10, 13):
                i += 2
            else:
                out.append(n); i += 2
        else:
            out.append(c); i += 1
    return bytes(out)


def find_string(data, key):
    """Value of /Key (literal) or /Key <hex> in a dictionary fragment."""
    m = re.search(rb"/" + key + rb"\s*\(((?:\\.|[^\\()])*)\)", data, re.S)
    if m:
        return decode_pdf_string(literal(m.group(1))).strip()
    m = re.search(rb"/" + key + rb"\s*<([0-9A-Fa-f\s]+)>", data)
    if m:
        try:
            return decode_pdf_string(bytes.fromhex(re.sub(rb"\s", b"", m.group(1)).decode())).strip()
        except ValueError:
            return None
    return None


def inflate_streams(data):
    """Return (objects, extra): objects maps object number → bytes (top-level and inside object streams);
    extra is the text that the raw file does not show: objects unpacked from object streams and other inflated
    streams (structure trees and XMP are often compressed)."""
    objects = {}; extra = []
    for m in re.finditer(rb"(\d+)\s+(\d+)\s+obj\b(.*?)\bendobj", data, re.S):
        num = int(m.group(1)); body = m.group(3); objects[num] = body
        sm = re.search(rb"stream\r?\n", body)
        if not sm:
            continue
        head = body[:sm.start()]; raw = body[sm.end():]
        end = raw.rfind(b"endstream")
        raw = raw[:end] if end >= 0 else raw
        if b"/FlateDecode" not in head or b"/Subtype/Image" in head.replace(b" ", b"") or len(raw) > 30_000_000:
            continue
        try:
            inflated = zlib.decompressobj().decompress(raw.strip(b"\r\n"), 60_000_000)
        except zlib.error:
            continue
        if re.search(rb"/Type\s*/ObjStm", head):
            nm = re.search(rb"/N\s+(\d+)", head); fm = re.search(rb"/First\s+(\d+)", head)
            if nm and fm:
                first = int(fm.group(1)); pairs = inflated[:first].split()
                offs = [(int(pairs[i]), int(pairs[i + 1])) for i in range(0, min(len(pairs), 2 * int(nm.group(1))) - 1, 2)]
                for idx, (onum, off) in enumerate(offs):
                    stop = offs[idx + 1][1] if idx + 1 < len(offs) else len(inflated) - first
                    objects[onum] = inflated[first + off:first + stop]
                extra.append(inflated[first:])
        elif re.search(rb"/Type\s*/XRef", head):
            continue
        else:
            extra.append(inflated[:2_000_000])
    return objects, b"\n".join(extra)


def analyse(data, name):
    res = {"file": name, "size_kb": round(len(data) / 1024)}
    if not data.lstrip()[:5].startswith(b"%PDF-"):
        res["error"] = "not a PDF file"; return res
    res["pdf_version"] = data.lstrip()[5:8].decode("latin-1", "replace")
    objects, extra = inflate_streams(data)
    everything = data + b"\n" + extra          # each object once: as written in the file, or unpacked
    res["encrypted"] = bool(re.search(rb"/Encrypt\s+\d+\s+\d+\s+R|/Encrypt\s*<<", everything))
    catalog = next((b for b in objects.values() if re.search(rb"/Type\s*/Catalog\b", b)), b"")
    res["tagged"] = bool(re.search(rb"/MarkInfo\s*<<[^>]*/Marked\s+true", everything)) and b"/StructTreeRoot" in everything
    res["struct_tree"] = b"/StructTreeRoot" in everything
    res["language"] = find_string(catalog, rb"Lang") or find_string(everything, rb"Lang")
    # title: XMP first (dc:title), then the Info dictionary referenced by the trailer
    title = None
    xm = re.search(rb"<dc:title>.*?<rdf:li[^>]*>(.*?)</rdf:li>", everything, re.S)
    if xm and xm.group(1).strip():
        title = xm.group(1).decode("utf-8", "replace").strip()
    if not title:
        im = re.search(rb"/Info\s+(\d+)\s+\d+\s+R", everything)
        if im and int(im.group(1)) in objects:
            title = find_string(objects[int(im.group(1))], rb"Title")
    res["title"] = title or None
    res["display_doc_title"] = bool(re.search(rb"/DisplayDocTitle\s+true", everything))
    pages = len(re.findall(rb"/Type\s*/Page\b(?!s)", everything))
    cm = re.findall(rb"/Type\s*/Pages\b[^>]*?/Count\s+(\d+)|/Count\s+(\d+)[^>]*?/Type\s*/Pages\b", everything, re.S)
    counts = [int(a or b) for a, b in cm]
    res["pages"] = max(counts) if counts else pages
    res["fonts"] = bool(re.search(rb"/Type\s*/Font\b|/BaseFont\b", everything))
    res["images"] = len(re.findall(rb"/Subtype\s*/Image\b", everything))
    res["text"] = res["fonts"]
    res["bookmarks"] = bool(re.search(rb"/Outlines\s+\d+\s+\d+\s+R", catalog or everything))
    res["form_fields"] = bool(re.search(rb"/AcroForm\b", catalog or everything))
    if res["struct_tree"]:
        res["headings"] = len(re.findall(rb"/S\s*/H[1-6]?\b", everything))
        figs = [m.start() for m in re.finditer(rb"/S\s*/Figure\b", everything)]
        res["figures"] = len(figs)
        res["figures_with_alt"] = sum(1 for p in figs if b"/Alt" in everything[max(0, p - 400):p + 400])
        res["tables"] = len(re.findall(rb"/S\s*/Table\b", everything))
    # verdict
    notes = []
    if res["encrypted"]:
        notes.append("encrypted: metadata and tags may be unreadable here; check that assistive technologies are not locked out")
    if not res["text"]:
        level = "not accessible"; notes.append("no font in the file: image-only document (scan); nothing can be read aloud or searched")
    elif not res["tagged"]:
        level = "not accessible"; notes.append("not tagged: no headings, reading order, alternatives or table structure for assistive technologies")
    else:
        level = "tagged, to verify"
        notes.append("tagged: check reading order, heading levels, alternatives, tables and forms in a PDF checker and with a screen reader")
    if res["text"] and not res["language"]:
        notes.append("no document language (/Lang): the screen reader voice may be wrong (8.3 equivalent)")
    if not res["title"]:
        notes.append("no document title in the metadata")
    elif res["tagged"] and not res["display_doc_title"]:
        notes.append("title present but the viewer is not told to show it (DisplayDocTitle)")
    if res.get("figures") and res["figures_with_alt"] < res["figures"]:
        notes.append(f"{res['figures'] - res['figures_with_alt']} of {res['figures']} figure tag(s) seem to have no alternative text")
    if res["tagged"] and res["pages"] > 3 and not res.get("headings"):
        notes.append("no heading tags in a multi-page document")
    if res["pages"] > 20 and not res["bookmarks"]:
        notes.append("long document without bookmarks")
    res["verdict"] = level; res["notes"] = notes
    return res


class Links(HTMLParser):
    def __init__(self):
        super().__init__(); self.links = []; self._cur = None

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "a" and a.get("href"):
            self._cur = {"href": a["href"], "text": ""}

    def handle_data(self, data):
        if self._cur is not None:
            self._cur["text"] += data

    def handle_endtag(self, tag):
        if tag == "a" and self._cur is not None:
            self._cur["text"] = " ".join(self._cur["text"].split()); self.links.append(self._cur); self._cur = None


def fetch(src):
    if re.match(r"^https?://", src):
        req = urllib.request.Request(src, headers={"User-Agent": "Mozilla/5.0 (accessibility-audit pdf check)"})
        with urllib.request.urlopen(req, timeout=60) as r:
            return r.read(80_000_000)
    with open(src, "rb") as f:
        return f.read()


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("sources", nargs="*", help="PDF files or URLs")
    ap.add_argument("--links", help="HTML file: check every document it links to")
    ap.add_argument("--base", help="base URL to resolve relative links found with --links")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--lang", default="en")
    a = ap.parse_args()
    sources = [(s, None) for s in a.sources]; others = []
    if a.links:
        p = Links(); p.feed(open(a.links, encoding="utf-8", errors="replace").read())
        seen = set()
        for l in p.links:
            href = l["href"].split("#")[0]; ext = os.path.splitext(urllib.parse.urlparse(href).path)[1].lower()
            if ext not in DOC_EXT or href in seen:
                continue
            seen.add(href)
            full = urllib.parse.urljoin(a.base, href) if a.base else href
            (sources if ext == ".pdf" else others).append((full, l["text"]))
    if not sources and not others:
        ap.error("give PDF files or URLs, or --links page.html")
    results = []
    for src, text in sources:
        try:
            r = analyse(fetch(src), src)
        except Exception as e:  # network or file error: report and continue
            r = {"file": src, "error": str(e)}
        if text:
            r["link_text"] = text
        results.append(r)
    if a.json:
        print(json.dumps({"pdf": results, "other_documents": [{"file": s, "link_text": t} for s, t in others]}, ensure_ascii=False, indent=1)); return
    yn = lambda v: "yes" if v else "no"
    for r in results:
        print(f"## {r['file']}" + (f"  (link: \"{r['link_text']}\")" if r.get("link_text") else ""))
        if r.get("error"):
            print(f"- error: {r['error']}\n"); continue
        print(f"- verdict (13.3): **{r['verdict']}**")
        print(f"- tagged: {yn(r['tagged'])} · text: {yn(r['text'])} · language: {r['language'] or 'none'} · title: {r['title'] or 'none'} · pages: {r['pages']} · {r['size_kb']} KB")
        if r.get("struct_tree"):
            print(f"- tags: {r.get('headings', 0)} heading(s), {r.get('figures', 0)} figure(s) of which {r.get('figures_with_alt', 0)} with an alternative, {r.get('tables', 0)} table(s) · bookmarks: {yn(r['bookmarks'])} · form fields: {yn(r['form_fields'])}")
        for n in r["notes"]:
            print(f"  - {n}")
        print()
    if others:
        print("## Other office documents (not inspected; 13.3 applies to them too)")
        for s, t in others:
            print(f"- {s}" + (f"  (link: \"{t}\")" if t else ""))
    bad = sum(1 for r in results if r.get("verdict") == "not accessible")
    print(f"\n{len(results)} PDF checked: {bad} not accessible, {sum(1 for r in results if r.get('verdict') == 'tagged, to verify')} tagged and to verify, {sum(1 for r in results if r.get('error'))} unreadable. A structural read is not a PDF/UA validation.")


if __name__ == "__main__":
    main()
