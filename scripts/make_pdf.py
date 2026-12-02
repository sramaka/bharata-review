#!/usr/bin/env python3
"""Make PDFs for review, on demand, from the latest content.

    python3 scripts/make_pdf.py book                  # rebuild the book → book/build/adiparva_book_<date>.pdf
    python3 scripts/make_pdf.py md FILE.md [-o OUT]   # any Markdown file → PDF (default: next to it)
    python3 scripts/make_pdf.py sources               # book/mahabharata_sources.md → book/mahabharata_sources.pdf
    python3 scripts/make_pdf.py joins                 # output/corrections/padaccheda_joins.md → its .pdf
    python3 scripts/make_pdf.py morphology            # output/morphology/adiparva_words.json → adiparva_morphology.pdf

The PDF is printed by headless Chrome or Chromium. The script looks for one in this order:
$CHROME, chrome/chromium on PATH, Playwright's Chromium, then Chrome or Edge on Windows (under WSL).
Fonts come from Google Fonts, so the machine needs internet access.
"""
import argparse
import datetime
import glob
import html as htmllib
import json
import re
import os
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BOOK_HTML = os.path.join(ROOT, "book", "build", "adiparva_book.html")

WINDOWS_BROWSERS = [
    "/mnt/c/Program Files/Google/Chrome/Application/chrome.exe",
    "/mnt/c/Program Files (x86)/Google/Chrome/Application/chrome.exe",
    "/mnt/c/Program Files (x86)/Microsoft/Edge/Application/msedge.exe",
    "/mnt/c/Program Files/Microsoft/Edge/Application/msedge.exe",
]

# Style for a Markdown document printed on its own (not the book).
MD_CSS = """
@import url("https://fonts.googleapis.com/css2?family=Noto+Serif+Devanagari:wght@400;600&family=Noto+Sans:wght@400;600&display=swap");
@page { size: A4; margin: 16mm 15mm 18mm; @bottom-center { content: counter(page) " / " counter(pages); font: 8.5pt "Noto Sans", sans-serif; color: #6a5b52; } }
body { font-family: "Noto Serif Devanagari", "Noto Sans", serif; font-size: 10.5pt; line-height: 1.5; color: #1b1713; }
h1 { font-size: 17pt; color: #7a1f1f; margin: 0 0 3mm; }
h2 { font-size: 13pt; color: #7a1f1f; margin: 8mm 0 2mm; break-after: avoid; }
p { margin: 0 0 2mm; }
table { width: 100%; border-collapse: collapse; font-size: 10pt; }
thead { display: table-header-group; }
th { text-align: left; font-family: "Noto Sans", sans-serif; font-size: 8.5pt; letter-spacing: 0.04em; text-transform: uppercase;
     color: #6a5b52; border-bottom: 1px solid #7a1f1f; padding: 1mm 2mm; }
td { padding: 0.6mm 2mm; border-bottom: 1px solid #ece3d9; vertical-align: top; }
tr { break-inside: avoid; }
td:nth-child(2) { font-weight: 600; }
td:last-child, th:last-child { white-space: nowrap; color: #6a5b52; }
code { font-size: 0.9em; }
"""


def find_browser():
    """Return (path, is_windows) for a Chrome-like browser that can run here."""
    candidates = [os.environ.get("CHROME")] + [shutil.which(n) for n in
                  ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser", "chrome")]
    candidates += sorted(glob.glob(os.path.expanduser("~/.cache/ms-playwright/chromium-*/chrome-linux*/chrome")), reverse=True)
    for c in candidates:
        if c and os.path.exists(c) and subprocess.run([c, "--version"], capture_output=True).returncode == 0:
            return c, c.endswith(".exe")
    for c in WINDOWS_BROWSERS:
        if os.path.exists(c):
            return c, True
    sys.exit("No Chrome, Chromium or Edge found. Install one, or set CHROME=/path/to/chrome.")


def win_path(path):
    return subprocess.run(["wslpath", "-w", path], capture_output=True, text=True, check=True).stdout.strip()


def print_pdf(html, pdf, quiet=False):
    """Print an HTML file to PDF with headless Chrome, honouring the page's @page rules."""
    browser, windows = find_browser()
    profile = tempfile.mkdtemp(prefix="pdf-chrome-")  # a throwaway profile, so an open browser is not disturbed
    try:
        conv = win_path if windows else (lambda p: p)
        if windows:
            # Chrome on Windows cannot keep its profile on the WSL file system; use the Windows temp folder.
            wtemp = subprocess.run(["cmd.exe", "/c", "echo %TEMP%"], capture_output=True, text=True,
                                   cwd="/mnt/c").stdout.strip()
            profile_arg = wtemp + "\\make-pdf-chrome"
        else:
            profile_arg = profile
        cmd = [browser, "--headless=new", "--disable-gpu", "--no-first-run", "--no-default-browser-check",
               f"--user-data-dir={profile_arg}", "--no-pdf-header-footer", "--run-all-compositor-stages-before-draw",
               "--virtual-time-budget=15000", f"--print-to-pdf={conv(os.path.abspath(pdf))}",
               conv(os.path.abspath(html))]
        if not windows and os.geteuid() == 0:
            cmd.insert(1, "--no-sandbox")
        if os.path.exists(pdf):
            os.remove(pdf)
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=300)
        if not os.path.exists(pdf):
            sys.exit(f"Printing failed ({os.path.basename(browser)}):\n{r.stderr[-2000:]}")
    finally:
        shutil.rmtree(profile, ignore_errors=True)
    if not quiet:
        print(f"Wrote {os.path.relpath(pdf, ROOT)}")


BAND = (0xF6 / 255, 0xF0 / 255, 0xEA / 255)  # the padaccheda band, --band in the theme
BAND_PAD = 3 * 72 / 25.4                     # its bottom padding, 3mm


def trim_bands(pdf):
    """Paint out the empty end of a padaccheda band that breaks across pages.

    When a box breaks, Chrome stretches its first part to the bottom of the page (the CSS
    fragmentation rules allow this), so a band ends the page with up to a line of empty shading.
    CSS cannot prevent it; here the shading below the band's last line (plus its padding) is covered."""
    try:
        import pymupdf
    except ImportError:
        try:
            import fitz as pymupdf
        except ImportError:
            print("note: PyMuPDF is not installed, so broken padaccheda bands keep their empty end", file=sys.stderr)
            return
    doc, trimmed = pymupdf.open(pdf), 0
    for page in doc:
        for d in page.get_drawings():
            fill, r = d.get("fill"), d["rect"]
            if not fill or any(abs(a - b) > 0.01 for a, b in zip(fill, BAND)) or r.height < 20:
                continue
            words = page.get_text("words", clip=r)
            if not words:
                continue
            end = max(w[3] for w in words) + BAND_PAD
            if r.y1 - end > 2 and r.y1 > page.rect.height * 0.8:  # only a band cut off at the foot of a page
                page.draw_rect(pymupdf.Rect(r.x0 - 0.5, end, r.x1 + 0.5, r.y1 + 0.5), color=None, fill=(1, 1, 1), overlay=True)
                trimmed += 1
    if trimmed:
        tmp = pdf + ".tmp"
        doc.save(tmp, garbage=3, deflate=True)
        doc.close()
        os.replace(tmp, pdf)
    print(f"Trimmed the empty end of {trimmed} padaccheda band(s) at page breaks")


def make_book(out):
    subprocess.run([sys.executable, os.path.join(ROOT, "scripts", "build_book.py")], check=True)
    out = out or os.path.join(ROOT, "book", "build", f"adiparva_book_{datetime.date.today().isoformat()}.pdf")
    tmp = os.path.join(os.path.dirname(out), "printing.tmp.pdf")  # print beside it, then swap in: the old PDF may be open in a viewer
    print_pdf(BOOK_HTML, tmp, quiet=True)
    trim_bands(tmp)
    os.replace(tmp, out)
    print(f"Wrote {os.path.relpath(out, ROOT)}")


def make_md(path, out):
    path = os.path.abspath(path)
    out = out or os.path.splitext(path)[0] + ".pdf"
    title = os.path.splitext(os.path.basename(path))[0]
    with tempfile.TemporaryDirectory() as tmp:
        css = os.path.join(tmp, "style.html")
        open(css, "w", encoding="utf-8").write(f"<style>{MD_CSS}</style>")
        html = os.path.join(tmp, "doc.html")
        subprocess.run(["pandoc", path, "-f", "gfm", "-t", "html5", "-s", "-H", css,
                        "--metadata", f"pagetitle={title}", "-V", "lang=sa", "-o", html], check=True)
        print_pdf(html, out)


# ---------- the Mahābhārata sources ----------

SOURCES_MD = os.path.join(ROOT, "book", "mahabharata_sources.md")
SOURCES_CSS = os.path.join(ROOT, "book", "theme", "sources.css")
LABELS = ("close", "content", "elaboration")


def blocks(html_text):
    """The top-level elements of pandoc's HTML, each whole even when it nests its own kind (lists in lists)."""
    out, pos = [], 0
    while (m := re.compile(r"<(\w+)[^>]*>").search(html_text, pos)):
        tag, depth, i = m.group(1), 0, m.start()
        for t in re.finditer(rf"<(/?){tag}\b[^>]*>", html_text[i:]):
            depth += -1 if t.group(1) else 1
            if depth == 0:
                end = i + t.end()
                break
        else:
            end = len(html_text)
        out.append(html_text[i:end])
        pos = end
    return out


def dandas(text):
    """A narrow no-break space before each danda, as in the book."""
    return re.sub(r"\s+([।॥])", "\u202f\\1", text)


def chip(label):
    return f'<span class="chip {label}">{label}</span>'


def sloka_html(inner):
    """'half । half ॥ (1.92.18)' → the half-lines one under the other, the reference to the right."""
    m = re.match(r"(.*?)\s*\(([^()]*)\)\s*$", inner, re.S)
    verse, ref = (m.group(1), m.group(2)) if m else (inner, "")
    halves = [h for h in re.split(r"(?<=[।॥])\s+", dandas(verse).strip()) if h]
    last = len(halves) - 1
    lines = "".join(f'<span class="half last"><span>{h}</span><span class="ref">{ref}</span></span>' if i == last and ref
                    else f'<span class="half">{h}</span>' for i, h in enumerate(halves))
    return f'<p class="sloka">{lines}</p>'


def episodes_table(md):
    """Episode → (book pages, adhyāyas) from the episodes table, to head each episode."""
    eps = {}
    for line in md.splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) == 4 and re.match(r"[\d–]+$", cells[1]):
            eps[cells[0]] = (cells[1], cells[2])
    return eps


def sources_html(md):
    title = re.search(r"^# (.+)$", md, re.M).group(1)
    status = re.search(r"^\*\*Status:\*\*\s*(.+)$", md, re.M).group(1)
    eps = episodes_table(md)
    body_md = md[md.index("\n", md.index("**Status:**")):]
    body_md = re.split(r"^## Next steps", body_md, flags=re.M)[0]   # a working note, not for readers
    body = subprocess.run(["pandoc", "-f", "gfm", "-t", "html", "--wrap=none"], input=body_md,
                          capture_output=True, text=True, check=True).stdout
    out, section, entry = [], "", None

    def close_entry():
        nonlocal entry
        if entry:
            out.append(entry + "</div></div>")
            entry = None

    for blk in blocks(body):
        if blk.startswith("<h2"):
            close_entry()
            section = re.sub(r"<[^>]+>", "", blk)
            if section.startswith("Sentence by sentence"):
                blk = blk.replace("<h2", '<h2 class="sbs"', 1)
            out.append(blk)
        elif blk.startswith("<h3"):
            close_entry()
            name = re.sub(r"<[^>]+>", "", blk).strip()
            pages, adh = eps.get(name, ("", ""))
            side = f'<span class="adh">{"MBh " + htmllib.escape(adh) if adh else ""}{" · book p. " + pages if pages else ""}</span>' if pages else ""
            out.append(f"<h3>{side}{htmllib.escape(name)}</h3>")
        elif (m := re.match(r"<p><strong>§(\d+)</strong> \(p\. ([^,]+), <em>(\w+)</em>\) (.*)</p>$", blk, re.S)):
            close_entry()
            n, pg, label, sentence = m.groups()
            entry = (f'<div class="entry {label}"><div class="meta"><span class="sec">§{n}</span>'
                     f'<span class="pg">p. {pg}</span>{chip(label)}</div><div class="body">'
                     f'<p class="sentence">{dandas(sentence)}</p>')
        elif entry and blk.startswith("<blockquote>"):
            entry += "".join(sloka_html(p) for p in re.findall(r"<p>(.*?)</p>", blk, re.S))
        elif entry and blk.startswith("<p><em>Note:</em>"):
            entry += '<p class="note"><span class="tag">Note</span>' + blk[len("<p><em>Note:</em>"):-4].strip() + "</p>"
        else:
            close_entry()
            if blk.startswith("<table>") and section == "Summary":
                blk = blk.replace("<table>", '<table class="summary">', 1)
                blk = re.sub(r"(<td[^>]*>)(" + "|".join(LABELS) + r")</td>", lambda m: m.group(1) + chip(m.group(2)) + "</td>", blk)
            elif blk.startswith("<ul>") and section.startswith("Differences"):
                blk = blk.replace("<ul>", '<ul class="differences">', 1)
                blk = re.sub(r"<li><strong>(.*?)</strong> \((§\d+), p\. ([^)]*)\):\s*",
                             lambda m: f'<li><span class="ep">{m.group(1)}</span> <span class="loc">{m.group(2)} · book p. {m.group(3)}</span><br>', blk)
            elif section == "How to read this":
                for label in LABELS:
                    blk = blk.replace(f"<strong>{label}</strong>:", chip(label))
            out.append(blk)
    close_entry()
    css = open(SOURCES_CSS, encoding="utf-8").read()
    head = (f'<header class="title-block"><p class="kicker">Lakshmana Suri’s Bhārata Saṅgraha</p>'
            f'<h1>{htmllib.escape(title)}</h1><p class="dev">भारतसङ्ग्रहः — आदिपर्व · महाभारते मूलस्थानानि</p>'
            f'<p class="status"><strong>Status:</strong> {htmllib.escape(re.sub(r"[*]", "", status))}</p></header>')
    return (f'<!doctype html><html lang="en"><head><meta charset="utf-8"><title>{htmllib.escape(title)}</title>'
            f"<style>{css}</style></head><body>{head}{''.join(out)}</body></html>")


def make_sources(out):
    out = out or os.path.splitext(SOURCES_MD)[0] + ".pdf"
    with tempfile.TemporaryDirectory() as tmp:
        page = os.path.join(tmp, "sources.html")
        open(page, "w", encoding="utf-8").write(sources_html(open(SOURCES_MD, encoding="utf-8").read()))
        printing = os.path.join(os.path.dirname(out), "printing.tmp.pdf")
        print_pdf(page, printing, quiet=True)
        os.replace(printing, out)
    print(f"Wrote {os.path.relpath(out, ROOT)}")


# ---------- the padaccheda joins ----------

JOINS_MD = os.path.join(ROOT, "output", "corrections", "padaccheda_joins.md")
JOINS_CSS = os.path.join(ROOT, "book", "theme", "joins.css")
SECTION_NOTES = {
    "Upasargas": "A prefix is kept with its verb or noun: अनु-मतः → अनुमतः. Grouped by the prefix.",
    "Negative अ-/अन्-": "The negative prefix is kept with its word: अ-कार्यम् → अकार्यम्.",
    "स्व": "स्व is kept with the word it begins: स्व-शरस्य → स्वशरस्य.",
}


def joins_html(md):
    """The joins list as a typeset page: one section per rule, each word as before → after · pages."""
    esc = htmllib.escape
    lines = md.splitlines()
    title = re.sub(r"^#\s*", "", lines[0])
    intro = [l for l in lines[1:] if l.strip() and not l.startswith(("#", "|"))]
    sections, cur = [], None
    for line in lines:
        if (m := re.match(r"^## (.+?) \((\d+)\)\s*$", line)):
            cur = {"name": m.group(1), "count": int(m.group(2)), "rows": []}
            sections.append(cur)
        elif cur and line.startswith("|") and not re.match(r"^\|\s*(Before|:?-)", line):
            before, after, pages = [c.strip() for c in line.strip().strip("|").split("|")]
            cur["rows"].append((before, after, pages))

    def before_html(word):  # the hyphens that the join removes, set in the accent
        return '<span class="cut">-</span>'.join(esc(p) for p in word.split("-"))

    def after_html(word):   # a hyphen still in the word (a compound) stays, quietly
        return '<span class="keep">-</span>'.join(esc(p) for p in word.split("-"))

    def row(before, after, pages):
        pgs = ", ".join(str(int(x)) for x in re.findall(r"\d+", pages))
        return (f'<div class="w"><span class="before">{before_html(before)}</span><span class="arrow">→</span>'
                f'<span class="after">{after_html(after)}</span><span class="pages">{pgs}</span></div>')

    total = sum(s["count"] for s in sections)
    summary = "".join(f'<tr><td>{esc(s["name"])}</td><td>{s["count"]}</td></tr>' for s in sections)
    body = []
    for s in sections:
        note = SECTION_NOTES.get(s["name"], "")
        if "+" in s["name"]:
            note = "Words that fall under both rules."
        body.append(f'<section class="rule"><h2>{esc(s["name"])}<span class="count">{s["count"]}</span></h2>'
                    + (f'<p class="rule-note">{esc(note)}</p>' if note else ""))
        rows = s["rows"]
        if len(rows) > 60:  # long lists: group by the first part of the word (the prefix)
            groups = {}
            for r in rows:
                groups.setdefault(r[0].split("-")[0], []).append(r)
            body.append('<div class="cols">' + "".join(
                f'<div class="group"><h3>{esc(k)}<span class="n">{len(v)}</span></h3>' + "".join(row(*r) for r in v) + "</div>"
                for k, v in groups.items()) + "</div>")
        else:
            body.append('<div class="cols">' + "".join(row(*r) for r in rows) + "</div>")
        body.append("</section>")
    css = open(JOINS_CSS, encoding="utf-8").read()
    head = (f'<header class="title-block"><p class="kicker">Lakshmana Suri’s Bhārata Saṅgraha · Ādiparva</p>'
            f'<h1>{esc(title)}</h1><p class="dev">पदच्छेदसहितः पाठः — सन्धिविभागसंशोधनानि</p></header>'
            + "".join(f'<p class="intro">{esc(l)}</p>' for l in intro if not re.match(r"^\d+ distinct words", l))
            + f'<table class="summary"><thead><tr><th>Rule</th><th>Words</th></tr></thead><tbody>{summary}'
              f'<tr><td>All</td><td>{total}</td></tr></tbody></table>'
            + '<p class="legend"><span class="before">अनु<span class="cut">-</span>मतः</span> <span class="arrow">→</span> '
              '<span class="after">अनुमतः</span> <span class="pages">17, 20</span>'
              '<span class="legend-text">as split before, joined now, and the book pages where it occurs</span></p>')
    return (f'<!doctype html><html lang="sa"><head><meta charset="utf-8"><title>{esc(title)}</title>'
            f"<style>{css}</style></head><body>{head}{''.join(body)}</body></html>")


def make_joins(out):
    out = out or os.path.splitext(JOINS_MD)[0] + ".pdf"
    with tempfile.TemporaryDirectory() as tmp:
        page = os.path.join(tmp, "joins.html")
        open(page, "w", encoding="utf-8").write(joins_html(open(JOINS_MD, encoding="utf-8").read()))
        printing = os.path.join(os.path.dirname(out), "printing.tmp.pdf")
        print_pdf(page, printing, quiet=True)
        os.replace(printing, out)
    print(f"Wrote {os.path.relpath(out, ROOT)}")


# ---------- the morphology report ----------

MORPH_DIR = os.path.join(ROOT, "output", "morphology")
MORPH_CSS = os.path.join(ROOT, "book", "theme", "morphology.css")
SHORT = [("प्रथमपुरुषः", "प्र.पु."), ("मध्यमपुरुषः", "म.पु."), ("उत्तमपुरुषः", "उ.पु."), ("एकवचनम्", "एक."),
         ("द्विवचनम्", "द्वि."), ("बहुवचनम्", "बहु."), ("परस्मैपदम्", "पर."), ("आत्मनेपदम्", "आत्मने.")]


def short(text):
    for a, b in SHORT:
        text = text.replace(a, b)
    return text


def bars(counter, total):
    """A small table of counts with a bar for each."""
    rows = "".join(f'<tr><td class="k">{htmllib.escape(k)}</td><td class="n">{v}</td>'
                   f'<td class="bar"><span style="width:{100 * v / max(counter.values()):.1f}%"></span></td></tr>'
                   for k, v in counter.most_common())
    return f'<table class="bars">{rows}</table>'


def morphology_html(data, findings_md):
    import collections
    esc = htmllib.escape
    words = data["words"]
    nouns = [w for w in words if w["kind"] == "noun"]
    verbs = [w for w in words if w["kind"] != "noun"]
    unsure = [w for w in words if not w.get("certain", True)]
    sents = lambda w: ", ".join(str(n) for n in w["sentences"])
    note = lambda w: f'<span class="note">{esc(w["note"])}</span>' if w.get("note") else ""
    flag = lambda w: '<span class="q" title="uncertain">?</span>' if not w.get("certain", True) else ""

    # overview
    def tally(items, key, strip_adj=False):
        c = collections.Counter()
        for w in items:
            v = w.get(key) or "?"
            v = re.sub(r"\s*\(विशेषणम्\)", "", v) if strip_adj else v
            c["—" if v in ("-", "") else v] += 1
        return c
    finite = [w for w in verbs if w["kind"] == "verb"]
    overview = (
        '<div class="stats">'
        f'<div><span class="big">{len(words):,}</span><span class="cap">distinct forms analysed</span></div>'
        f'<div><span class="big">{len(nouns):,}</span><span class="cap">nouns, adjectives, compounds</span></div>'
        f'<div><span class="big">{len(finite)}</span><span class="cap">finite verbs</span></div>'
        f'<div><span class="big">{len(verbs) - len(finite)}</span><span class="cap">indeclinable kṛdantas</span></div>'
        f'<div><span class="big">{len(unsure)}</span><span class="cap">not fully certain</span></div></div>'
        '<div class="grid3">'
        f'<div><h3 class="t">लिङ्गम् · gender</h3>{bars(tally(nouns, "gender", True), len(nouns))}'
        f'<h3 class="t">गणः · verb class</h3>{bars(tally(verbs, "gana"), len(verbs))}</div>'
        f'<div><h3 class="t">अन्तः · stem ending</h3>{bars(tally(nouns, "ending"), len(nouns))}</div>'
        f'<div><h3 class="t">लकारः / प्रत्ययः</h3>{bars(tally(verbs, "lakara"), len(verbs))}</div></div>')

    findings = subprocess.run(["pandoc", "-f", "markdown", "-t", "html", "--wrap=none"], input=findings_md,
                              capture_output=True, text=True, check=True).stdout
    findings = re.sub(r"<h1[^>]*>.*?</h1>", "", findings, flags=re.S)
    findings = findings.replace("<h2", "<h3 class=\"fh\"").replace("</h2>", "</h3>")

    # uncertain
    unsure_rows = "".join(f'<tr><td class="w">{esc(w["form"])}</td><td>{esc(w.get("pratipadika") or w.get("dhatu") or "")}</td>'
                          f'<td class="s">{sents(w)}</td><td class="nt">{esc(w.get("note", ""))}</td></tr>' for w in unsure)

    # nouns, grouped by prātipadika
    groups = collections.OrderedDict()
    for w in sorted(nouns, key=lambda w: (w["pratipadika"], w["form"])):
        groups.setdefault(w["pratipadika"], []).append(w)
    noun_html = []
    for stem, ws in groups.items():
        g = ws[0]
        genders = sorted({w["gender"] for w in ws})
        head_meta = " · ".join(x for x in ["; ".join(genders), g.get("ending", ""), g.get("derivation", "")] if x and x != "-")
        forms = "".join(f'<div class="f"><span class="w">{esc(w["form"])}{flag(w)}</span><span class="g">{esc(short(w.get("vibhakti_vacana", "")))}</span>'
                        f'<span class="s">{sents(w)}</span>{note(w)}</div>' for w in ws)
        noun_html.append(f'<div class="entry"><div class="hd"><span class="stem">{esc(stem)}</span>'
                         f'<span class="meta">{esc(head_meta)}</span></div>{forms}</div>')

    # verbs, grouped by dhātu
    vgroups = collections.OrderedDict()
    for w in sorted(verbs, key=lambda w: (w.get("dhatu") or "?", w.get("upasarga", ""), w["form"])):
        vgroups.setdefault(w.get("dhatu") or "?", []).append(w)
    verb_html = []
    for dh, ws in vgroups.items():
        ganas = sorted({w.get("gana", "") for w in ws if w.get("gana")})
        own = sorted({m.group(1) for w in ws if (m := re.search(r"धातुः\s*([^)]+)\)", w.get("pada", "")))})
        head_meta = " · ".join(x for x in ["; ".join(ganas), "; ".join(own)] if x)
        rows = []
        for w in ws:
            bits = [w.get("upasarga") and f'{w["upasarga"]}+', w.get("derived_stem"), w.get("lakara"),
                    short(w.get("purusha_vacana", "")), short(re.sub(r"\s*\(धातुः[^)]*\)", "", w.get("pada", ""))), w.get("prayoga")]
            gram = " · ".join(esc(b) for b in bits if b and b != "-")
            other = f'<span class="note">{esc(w["other"])}</span>' if w.get("other") and w["other"] not in ("अनिट्", "सेट्") else ""
            rows.append(f'<div class="f"><span class="w">{esc(w["form"])}{flag(w)}</span><span class="g">{gram}</span>'
                        f'<span class="s">{sents(w)}</span>{other}{note(w)}</div>')
        verb_html.append(f'<div class="entry"><div class="hd"><span class="stem">{esc(dh)}</span>'
                         f'<span class="meta">{esc(head_meta)}</span></div>{"".join(rows)}</div>')

    omitted = " · ".join(esc(w) for w in data.get("omitted_trivial", []))
    css = open(MORPH_CSS, encoding="utf-8").read()
    body = f"""
<header class="title-block"><p class="kicker">Lakshmana Suri’s Bhārata Saṅgraha · Ādiparva</p>
<h1>पदविश्लेषणम्</h1><p class="sub">Morphology of the words of the Ādiparva</p>
<p class="intro">Every non-trivial word of sentences 3–242, analysed from the padaccheda: for nouns the prātipadika, gender
and stem ending; for verbs the dhātu, gaṇa, lakāra and pada. Each distinct form appears once, with the sentences it
occurs in (numbered as in <code>build_book.py --sentences</code>). A <span class="q">?</span> marks an analysis that is
not fully certain; the note says why. Made by the <code>sanskrit-morphology</code> agent, {datetime.date.today():%d %B %Y};
it awaits a scholar’s review.</p></header>
<h2>Overview</h2>{overview}
<h2 class="newpage">Findings in the text</h2><div class="findings">{findings}</div>
<h2 class="newpage">Not fully certain <span class="count">{len(unsure)}</span></h2>
<table class="unsure"><thead><tr><th>Form</th><th>Stem / dhātu</th><th>Sent.</th><th>Why</th></tr></thead><tbody>{unsure_rows}</tbody></table>
<h2 class="newpage">नामपदानि <span class="en">nouns, adjectives, compounds</span><span class="count">{len(nouns):,} forms · {len(groups):,} stems</span></h2>
<p class="key">Head: <b>prātipadika</b> · gender · stem ending · derivation. Below: form · vibhakti and vacana · sentences.</p>
<div class="cols">{"".join(noun_html)}</div>
<h2 class="newpage">क्रियापदानि <span class="en">verbs and indeclinable kṛdantas</span><span class="count">{len(verbs)} forms · {len(vgroups)} dhātus</span></h2>
<p class="key">Head: <b>dhātu</b> · gaṇa · the dhātu’s own pada. Below: form · upasarga · lakāra or pratyaya · puruṣa, vacana · pada of the form · prayoga · sentences.</p>
<div class="cols">{"".join(verb_html)}</div>
<h2 class="newpage">Left out as trivial <span class="count">{len(data.get("omitted_trivial", []))}</span></h2>
<p class="key">Pronouns, common indeclinables and small numbers.</p><p class="omitted">{omitted}</p>
"""
    return (f'<!doctype html><html lang="sa"><head><meta charset="utf-8"><title>पदविश्लेषणम् — Ādiparva</title>'
            f"<style>{css}</style></head><body>{body}</body></html>")


def make_morphology(out):
    out = out or os.path.join(MORPH_DIR, "adiparva_morphology.pdf")
    data = json.load(open(os.path.join(MORPH_DIR, "adiparva_words.json"), encoding="utf-8"))
    findings_path = os.path.join(MORPH_DIR, "findings.md")
    findings = open(findings_path, encoding="utf-8").read() if os.path.exists(findings_path) else ""
    with tempfile.TemporaryDirectory() as tmp:
        page = os.path.join(tmp, "morphology.html")
        open(page, "w", encoding="utf-8").write(morphology_html(data, findings))
        printing = os.path.join(os.path.dirname(out), "printing.tmp.pdf")
        print_pdf(page, printing, quiet=True)
        os.replace(printing, out)
    print(f"Wrote {os.path.relpath(out, ROOT)}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="what", required=True)
    b = sub.add_parser("book", help="rebuild the book and print it")
    b.add_argument("-o", "--out", help="PDF path (default: book/build/adiparva_book_<date>.pdf)")
    m = sub.add_parser("md", help="print a Markdown file")
    m.add_argument("file")
    m.add_argument("-o", "--out", help="PDF path (default: the Markdown file's name with .pdf)")
    src = sub.add_parser("sources", help="print book/mahabharata_sources.md in its own theme")
    src.add_argument("-o", "--out", help="PDF path (default: book/mahabharata_sources.pdf)")
    j = sub.add_parser("joins", help="print output/corrections/padaccheda_joins.md in its own theme")
    j.add_argument("-o", "--out", help="PDF path (default: output/corrections/padaccheda_joins.pdf)")
    mo = sub.add_parser("morphology", help="print the word analysis in output/morphology/ as a report")
    mo.add_argument("-o", "--out", help="PDF path (default: output/morphology/adiparva_morphology.pdf)")
    a = ap.parse_args()
    {"book": lambda: make_book(a.out), "md": lambda: make_md(a.file, a.out), "sources": lambda: make_sources(a.out),
     "joins": lambda: make_joins(a.out), "morphology": lambda: make_morphology(a.out)}[a.what]()


if __name__ == "__main__":
    main()
