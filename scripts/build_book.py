#!/usr/bin/env python3
"""
Build the Ādiparva book from its content and structure files.

  book/book.json                 structure: which sections, in what order, labels and options
  book/theme/book.css            format: page size, margins, fonts, colours, layout
  book/content/                  content: cover, opening pages, passage list and class notes
  output/verified/, output/raw/  the text and its padaccheda (verified pages win over raw ones)

Writes book/build/adiparva_book.html (one self-contained page, A5 when printed: open it in
Chrome and Save as PDF). With --docx it also writes a Word copy for editors.

Usage:
    python3 scripts/build_book.py              build the book
    python3 scripts/build_book.py --docx       also write a .docx
    python3 scripts/build_book.py --sentences  list the numbered sentences that passages.json refers to
"""
import argparse
import base64
import html
import json
import mimetypes
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BOOK = os.path.join(ROOT, "book")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from build_html_review import parse_sections, parse_correction_log  # noqa: E402
from notes_style import style_notes  # noqa: E402

DEVANAGARI_DIGITS = str.maketrans("0123456789", "०१२३४५६७८९")
MISPRINT = re.compile("(\\d+)")


# ---------- content files ----------

def read_front_matter(path):
    """A content file: optional '---' block of 'key: value' lines, then a Markdown body."""
    text = open(path, encoding="utf-8").read()
    fields = {}
    m = re.match(r"---\n(.*?)\n---\n?", text, re.S)
    if m:
        for line in m.group(1).split("\n"):
            if ":" in line and not line.lstrip().startswith("#"):
                k, v = line.split(":", 1)
                fields[k.strip()] = v.strip()
        text = text[m.end():]
    return fields, text


def markdown_html(md, base_dir):
    """Markdown → HTML with pandoc; pictures are embedded so the book is one file."""
    md = re.sub(r"<!--.*?-->", "", md, flags=re.S)
    if not md.strip():
        return ""
    out = subprocess.run(["pandoc", "-f", "markdown", "-t", "html", "--wrap=none"],
                         input=md, capture_output=True, text=True, check=True).stdout
    return re.sub(r'src="([^"]+)"', lambda m: f'src="{data_uri(os.path.join(base_dir, m.group(1)))}"'
                  if not m.group(1).startswith(("data:", "http")) else m.group(0), out)


def data_uri(path):
    mime = mimetypes.guess_type(path)[0] or "application/octet-stream"
    with open(path, "rb") as f:
        return f"data:{mime};base64,{base64.b64encode(f.read()).decode('ascii')}"


def esc(text):
    return html.escape(text or "", quote=True)


def is_placeholder(text):
    return bool(re.fullmatch(r"\s*\[[^\]]*\]\s*", text or ""))


# ---------- the text and its padaccheda ----------

def page_file(pdf_page):
    for d in ("verified", "raw"):
        p = os.path.join(ROOT, "output", d, f"page_{pdf_page:03d}.md")
        if os.path.exists(p):
            return p
    raise FileNotFoundError(f"No transcription for PDF page {pdf_page}")


def join_source(a, b):
    """A word hyphenated at the end of a page joins the next page's first word."""
    if not a:
        return b
    return re.sub(r"[-‐‑–—]\s*$", "", a) + b if re.search(r"[-‐‑–—]\s*$", a) else a + " " + b


def join_pada(a, b):
    """'… इति ए-' + '(पाण्डुः इति ए)व …': the next page restates the split word's head in parentheses."""
    if not a:
        return b
    if not re.search(r"-\s*$", a):
        return a + " " + b
    m = re.match(r"^\(([^)]*)\)", b)
    if not m:
        return a.rstrip() + b
    head = m.group(1).strip()
    k = len(head.split())
    prefix = re.sub(r"(\s*\S+){%d}\s*$" % k, "", a)
    return (prefix + " " if prefix else "") + head + b[m.end():]


def load_text(first_page, last_page):
    """Sentences of the source and of the padaccheda, plus the misprints marked in the source."""
    src, pada, misprints = "", "", []
    for p in range(first_page, last_page + 1):
        md = open(page_file(p), encoding="utf-8").read()
        s1, s2 = parse_sections(md)[0], parse_sections(md)[1]
        for row in parse_correction_log(md):
            if row["category"] == "misprint" and row["section"] == "sec1" and row["before"] in s1:
                misprints.append({"page": p, "printed": row["before"], "corrected": row["after"], "note": row["note"]})
                s1 = s1.replace(row["before"], f"{row['after']}{len(misprints)}", 1)
        src = join_source(src, re.sub(r"\s+", " ", s1).strip())
        pada = join_pada(pada, re.sub(r"\s+", " ", s2).strip())
    split = lambda t: [s.strip() for s in re.findall(r"[^।॥]*[।॥]+[’”']?|[^।॥]+$", t) if s.strip()]
    return split(src), split(pada), misprints


def typeset(text):
    """Escape, keep each danda with the word before it, and turn misprint marks into †n."""
    t = esc(text)
    t = re.sub(r" +([।॥])", "\u202f\\1", t)  # a narrow no-break space before each danda
    return MISPRINT.sub(lambda m: f'<sup class="misprint"><a href="#misprint-{m.group(1)}">†{m.group(1).translate(DEVANAGARI_DIGITS)}</a></sup>', t)


# ---------- units: the class passages cut into short units, each with the notes on its words ----------

UNIT_CHARS = 320            # a unit closes once its source text reaches this many characters
UNIT_MARK = re.compile(r"<!--\s*unit:\s*(\d+)\s*-->")   # in a notes file: the blocks after it go with the unit holding sentence N
DEV_WORD = re.compile(r"[\u0900-\u0963\u0970-\u097f]+")


def units_of(a, b, src):
    """Sentences a..b cut into runs of about UNIT_CHARS characters; a very short last run joins the one before."""
    runs, start, size = [], a, 0
    for i in range(a, b + 1):
        size += len(src[i - 1])
        if size >= UNIT_CHARS or i == b:
            runs.append([start, i])
            start, size = i + 1, 0
    if len(runs) > 1 and sum(len(src[i - 1]) for i in range(runs[-1][0], runs[-1][1] + 1)) < UNIT_CHARS / 3:
        last = runs.pop()
        runs[-1][1] = last[1]
    return runs


def norm(text):
    """Devanagari letters only, with the spellings that differ between the notes and the text made alike."""
    t = "".join(DEV_WORD.findall(text)).replace("ऽ", "")
    t = re.sub(r"[ङञणनम]्(?=[क-ह])", "ं", t)   # शन्तनु / शंतनु
    return re.sub(r"म्$", "ं", t)


def headword(block):
    """The word a notes block explains: its first Devanagari word, if the block starts with one."""
    text = re.sub(r"^[>\s*#_\\'‘’\"(]+", "", block)
    m = re.match(r"[\u0900-\u0963\u0970-\u097f]+", text)
    return m.group(0) if m else ""


def split_notes(md, units, src, pada):
    """Give each block of a passage's notes to the unit whose text holds its headword.

    The notes follow the text, so the search goes forward from the unit of the block before. A block
    whose headword is not found (a grammar line, a quoted verse, a list) stays with the block before.
    A '<!-- unit: N -->' line in the notes overrides this for the blocks after it.
    Returns the Markdown for each unit and the blocks that moved more than one unit (worth checking)."""
    texts = [norm("".join(src[a - 1:b]) + "".join(pada[a - 1:b])) for a, b in units]
    parts, cur, forced, report = [[] for _ in units], 0, False, []
    for block in re.split(r"\n\s*\n", md.strip()):
        mark = UNIT_MARK.search(block)
        if mark:
            n = int(mark.group(1))
            cur = next((k for k, (a, b) in enumerate(units) if a <= n <= b), cur)
            forced = True
            block = UNIT_MARK.sub("", block).strip()
            if not block:
                continue
        grammar = (block.lstrip().startswith("**") or "=>" in block
                   or re.search(r"\(\s*[०-९]+\.[०-९]+", block[:80]))       # derivations and sūtras follow their gloss
        word = "" if grammar or re.match(r"\s*(\d+\.|[-*+]\s|>|!\[)", block) else headword(block)
        w = norm(word)
        if len(w) >= 3 and not forced:
            stems = [w] + ([w[:-1], w[:-2]] if len(w) >= 5 else [])
            def find(order):
                return next((k for stem in stems for k in order if stem in texts[k]), None)
            ahead = range(cur, min(len(units), cur + 2) if len(w) < 5 else len(units))
            hit = find(ahead)
            if hit is None:
                hit = find(range(cur - 1, -1, -1))     # a word from the unit before: the notes went back a little
            if hit is not None:
                if abs(hit - cur) > 1:
                    report.append(("jumped", word, hit))
                cur = hit
        parts[cur].append(block)
        forced = False
    return ["\n\n".join(p) for p in parts], report


# ---------- sections ----------

def section_cover(cfg, path):
    f, _ = read_front_matter(path)
    logo = os.path.join(os.path.dirname(path), f["publisher_logo"]) if f.get("publisher_logo") else None
    logo_html = f'<img class="cover-logo" src="{data_uri(logo)}" alt="{esc(f.get("publisher"))}">' if logo and os.path.exists(logo) else ""
    lines = [f'<p class="cover-invocation">{esc(f.get("invocation"))}</p>' if f.get("invocation") else "",
             f'<p class="cover-author">{esc(f.get("author"))}</p>',
             f'<h1 class="cover-title">{esc(f.get("title"))}</h1>',
             f'<p class="cover-part">{esc(f.get("part"))}</p>',
             f'<p class="cover-subtitle">{esc(f.get("subtitle"))}</p>',
             f'<p class="cover-subtitle-en">{esc(f.get("subtitle_en"))}</p>' if f.get("subtitle_en") else "",
             (f'<div class="cover-teacher"><p class="cover-teacher-label">{esc(f.get("teacher_label"))}</p>'
              f'<p class="cover-teacher-name">{esc(f.get("teacher"))}</p></div>') if f.get("teacher") else ""]
    foot = [logo_html, f'<p class="cover-publisher">{esc(f.get("publisher"))}</p>',
            f'<p class="cover-note">{esc(f.get("note"))}</p>' if f.get("note") else ""]
    return (f'<section class="cover"><div class="cover-frame"><div class="cover-head">{"".join(lines[:2])}</div>'
            f'<div class="cover-main">{"".join(lines[2:])}</div><div class="cover-foot">{"".join(foot)}</div></div></section>')


def section_verses(cfg, path):
    f, body = read_front_matter(path)
    out = [f'<section class="front verses"><h1 class="front-title">{esc(f.get("title"))}</h1>']
    for block in re.split(r"\n\s*\n", re.sub(r"<!--.*?-->", "", body, flags=re.S).strip()):
        lines = [l.strip() for l in block.strip().split("\n") if l.strip()]
        if lines and lines[0].startswith("## "):
            out.append(f'<h2 class="verse-heading">{esc(lines[0][3:])}</h2>')
            lines = lines[1:]
        if lines:
            out.append('<div class="verse">' + "".join(
                f'<span class="verse-line{" even" if i % 2 else ""}">{typeset(l)}</span>' for i, l in enumerate(lines)) + "</div>")
    return "".join(out) + "</section>"


def section_portrait(cfg, path):
    f, _ = read_front_matter(path)
    img = os.path.join(os.path.dirname(path), f["image"])
    return (f'<section class="front portrait"><figure><img src="{data_uri(img)}" alt="{esc(f.get("caption_en"))}">'
            f'<figcaption><span class="caption">{esc(f.get("caption"))}</span>'
            f'<span class="caption-en">{esc(f.get("caption_en"))}</span></figcaption></figure></section>')


def section_prose(cfg, path):
    f, body = read_front_matter(path)
    sign = [esc(f.get(k)) for k in ("author", "place", "date") if f.get(k)]
    sign_html = ('<div class="signature">' + "".join(f"<span>{s}</span>" for s in sign) + "</div>") if sign else ""
    body_html = markdown_html(body, os.path.dirname(path))
    cls = "front prose placeholder" if is_placeholder(re.sub(r"<!--.*?-->", "", body, flags=re.S)) else "front prose"
    if f.get("class"):
        cls += " " + f["class"]
    return (f'<section class="{cls}"><header class="front-header"><h1 class="front-title">{esc(f.get("title"))}</h1>'
            + (f'<p class="front-subtitle">{esc(f.get("subtitle"))}</p>' if f.get("subtitle") else "")
            + f'</header><div class="prose-body">{body_html}</div>{sign_html}</section>')


def section_main(cfg, path, state):
    spec = json.load(open(path, encoding="utf-8"))
    src, pada, misprints = load_text(*spec["pdf_pages"])
    state["misprints"] = misprints
    if len(src) != len(pada):
        sys.exit(f"The text has {len(src)} sentences but the padaccheda has {len(pada)}; check the dandas.")
    labels, opts = cfg["labels"], cfg.get("main", {})
    base = os.path.dirname(path)
    covered = set()
    out = ['<section class="main">', '<header class="parva-opening">']
    out += [f'<p class="parva-line">{esc(l)}</p>' for l in spec.get("opening", {}).get("lines", [])]
    out.append(f'<h1 class="parva-title">{esc(spec.get("opening", {}).get("heading", ""))}</h1></header>')
    n, placements = 0, []
    for p in spec["passages"]:
        a, b = p["sentences"]
        if not (1 <= a <= b <= len(src)):
            sys.exit(f"Passage {p['id']}: sentences {a}–{b} are outside 1–{len(src)}.")
        if p.get("starts") and not src[a - 1].startswith(p["starts"]):
            print(f"warning: passage {p['id']} should start «{p['starts']}» but sentence {a} is «{src[a - 1][:30]}…»", file=sys.stderr)
        covered.update(range(a, b + 1))
        verse = p.get("layout") == "verse"
        sep = "" if verse else " "
        wrap = (lambda s: f'<span class="verse-line">{s}</span>') if verse else (lambda s: s)
        units = [[a, b]] if verse or not opts.get("split_units", True) else units_of(a, b, src)
        notes_path = os.path.join(base, p["notes"]) if p.get("notes") else None
        notes_md = open(notes_path, encoding="utf-8").read() if notes_path and os.path.exists(notes_path) else ""
        notes_md = re.sub(r"<!--(?!\s*unit:).*?-->", "", notes_md, flags=re.S)
        unit_notes, report = split_notes(notes_md, units, src, pada) if notes_md.strip() else ([""] * len(units), [])
        for kind, word, k in report:
            placements.append(f"{p['id']}  {kind:9}  {word}  → unit {n + k + 1} (sentences {units[k][0]}–{units[k][1]})")
        for k, (ua, ub) in enumerate(units):
            n += 1
            uid = p["id"] if len(units) == 1 else f"{p['id']}-{k + 1}"
            out.append(f'<section class="passage{" verse" if verse else ""}" id="{esc(uid)}">')
            if p.get("heading") and k == 0:
                out.append(f'<h2 class="passage-heading">{esc(p["heading"])}</h2>')
            if opts.get("show_mula_label", True):
                num = f' <span class="passage-no">{str(n).translate(DEVANAGARI_DIGITS)}</span>' if opts.get("number_passages") else ""
                out.append(f'<p class="label">{esc(labels["mula"])}{num}</p>')
            out.append(f'<div class="mula">{sep.join(wrap(typeset(s)) for s in src[ua - 1:ub])}</div>')
            if opts.get("show_pada", True):
                pada_html = sep.join(wrap(typeset(s)) for s in pada[ua - 1:ub])
                out.append(f'<div class="pada"><p class="label">{esc(labels["pada"])}</p><div class="pada-text">{pada_html}</div></div>')
            if opts.get("show_notes", True):
                notes_html = style_notes(markdown_html(unit_notes[k], os.path.dirname(notes_path))) if unit_notes[k].strip() else ""
                if notes_html:
                    out.append(f'<div class="notes"><p class="label">{esc(labels["notes"])}</p>{notes_html}</div>')
                elif not notes_md.strip() and k == len(units) - 1:
                    out.append(f'<div class="notes"><p class="label">{esc(labels["notes"])}</p>'
                               f'<p class="notes-placeholder">{esc(labels.get("notes_placeholder", "[notes to be added]"))}</p></div>')
            out.append("</section>")
    report_path = os.path.join(os.path.dirname(os.path.dirname(path)), "..", "build", "notes_placement.txt")
    os.makedirs(os.path.dirname(report_path), exist_ok=True)
    open(report_path, "w", encoding="utf-8").write(
        "Notes blocks that moved more than one unit away from the block before them: worth a look.\n"
        "Fix one with '<!-- unit: N -->' (N = a sentence number, from build_book.py --sentences) on the line\n"
        "before the block in the notes file; the blocks after it follow on from there.\n\n" + "\n".join(placements) + "\n")
    print(f"{n} units; {len(placements)} notes placements to check in book/build/notes_placement.txt", file=sys.stderr)
    if spec.get("closing"):
        out.append(f'<p class="parva-closing">{esc(spec["closing"])}</p>')
    out.append("</section>")
    missing = sorted(set(range(1, len(src) + 1)) - covered - set(spec.get("not_in_passages", [])))
    if missing:
        print(f"warning: sentences in no passage: {missing}", file=sys.stderr)
    return "".join(out)


def section_misprints(cfg, path, state):
    rows = state.get("misprints", [])
    if not rows:
        return ""
    items = "".join(
        f'<li id="misprint-{i}"><span class="mp-n">†{str(i).translate(DEVANAGARI_DIGITS)}</span> '
        f'<span class="mp-printed">{esc(r["printed"])}</span> → <span class="mp-corrected">{esc(r["corrected"])}</span>'
        f' <span class="mp-where">(मूलग्रन्थे पुटम् {str(r["page"] - 14).translate(DEVANAGARI_DIGITS)})</span></li>'
        for i, r in enumerate(rows, 1))
    return (f'<section class="back misprints"><h1 class="front-title">{esc(cfg["labels"]["misprints"])}</h1>'
            f'<p class="mp-intro">{esc(cfg["labels"].get("misprints_intro", ""))}</p><ol>{items}</ol></section>')


SECTIONS = {"cover": section_cover, "verses": section_verses, "portrait": section_portrait,
            "prose": section_prose, "main": section_main, "misprints": section_misprints}


# ---------- build ----------

def build(cfg, docx=False):
    state, parts = {}, []
    for s in cfg["sections"]:
        if s.get("include", True) is False:
            continue
        fn = SECTIONS[s["type"]]
        path = os.path.join(BOOK, s["source"]) if s.get("source") else None
        if path and not os.path.exists(path):
            print(f"warning: {s['source']} not found; section left out", file=sys.stderr)
            continue
        parts.append(fn(cfg, path, state) if s["type"] in ("main", "misprints") else fn(cfg, path))
    css = open(os.path.join(BOOK, cfg["theme"]), encoding="utf-8").read()
    page = (f'<!doctype html><html lang="{esc(cfg.get("language", "sa"))}"><head><meta charset="utf-8">'
            f'<meta name="viewport" content="width=device-width, initial-scale=1"><title>{esc(cfg["title"])}</title>'
            f"<style>{css}</style></head><body>{''.join(parts)}</body></html>")
    out = os.path.join(BOOK, cfg["output"])
    os.makedirs(os.path.dirname(out), exist_ok=True)
    with open(out, "w", encoding="utf-8") as f:
        f.write(page)
    print(f"Wrote {os.path.relpath(out, ROOT)}")
    if docx:
        out_docx = os.path.splitext(out)[0] + ".docx"
        subprocess.run(["pandoc", out, "-f", "html", "-o", out_docx], check=True)
        print(f"Wrote {os.path.relpath(out_docx, ROOT)}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--config", default=os.path.join(BOOK, "book.json"))
    ap.add_argument("--docx", action="store_true", help="also write a Word copy")
    ap.add_argument("--sentences", action="store_true", help="list the numbered sentences and stop")
    args = ap.parse_args()
    cfg = json.load(open(args.config, encoding="utf-8"))
    if args.sentences:
        main_spec = next(s for s in cfg["sections"] if s["type"] == "main")
        spec = json.load(open(os.path.join(BOOK, main_spec["source"]), encoding="utf-8"))
        src, pada, _ = load_text(*spec["pdf_pages"])
        print(f"{len(src)} sentences ({len(pada)} in the padaccheda)")
        for i, s in enumerate(src, 1):
            print(f"{i:4d}  {MISPRINT.sub('', s)[:90]}")
        return
    build(cfg, args.docx)


if __name__ == "__main__":
    main()
