"""Give the class notes a consistent typographic shape in the book.

The notes came from a Word document in which bold meant many things at once: grammar
derivations, Pāṇini sūtras, quoted verses and passing emphasis. This module reads the
HTML that pandoc makes from a notes file and marks what each paragraph is, so the theme
can style each kind on its own. The notes' Markdown is never changed.

  p.entry   a gloss: a headword, then its explanation  →  <span class="hw">headword</span>
  .quote    quoted verse lines (one or more in a row)   →  set like verse, indented
  .gram     grammar lines: derivations, sūtras          →  a quiet block with a rule at the left
  .ref      sūtra and text references, e.g. (३.३.५८)    →  smaller, muted, never broken
  .en       English glosses                              →  italic Latin face
  →         the notes' "=>"
"""
import re

DEV = "ऀ-ॿ꣠-ꣿ"
P = re.compile(r"<p>(.*?)</p>", re.S)
TAG = re.compile(r"<[^>]+>")
# a sūtra or text reference: (३.३.५८), (२.३.१६), मनु० १०.८, अमर० (२.८.११६)
REF = re.compile(r"(?:[" + DEV + r"]+०\s*)?\(?\s*[०-९]+(?:\.[०-९]+){1,3}\s*\)?")
# a headword: up to three words (an optional English gloss in brackets), then a dash, colon or danda
HEAD = re.compile(r"^((?:[" + DEV + r"][^\s<–—:।()=+]*\s?){1,3}?(?:\([^)<]{1,40}\)\s*)?)(\s*(?:–|—|:|\s-|।)\s*)")
LATIN = re.compile(r"(?<![\w&#;])([A-Za-z][A-Za-z'’]*(?:[ ,/\-]+[A-Za-z][A-Za-z'’]*)*)")


def _text(fragment):
    return TAG.sub("", fragment).strip()


def _looks_like_verse(text):
    """Half-verses: each line 2–12 words with a danda only at its end, and no dash, brackets or abbreviations."""
    lines = [l for l in text.split("\n") if l.strip()]
    for line in lines:
        body = re.sub(r"\s*(?:[" + DEV + r"]+०\s*)?[०-९.\s]*[।॥'’]*\s*$", "", line)
        body = re.sub(r"[\s।॥'’]+$", "", body)
        if not (2 <= len(body.split()) <= 12) or re.search(r"[।॥–—()=+]|\s-\s|०", body):
            return False
    return bool(lines) and re.search(r"[।॥]\s*['’]?\s*(?:[" + DEV + r"]+०[^<]*)?$", text) is not None


def _kind(inner):
    """'quote', 'gram' or 'plain' for one paragraph's inner HTML."""
    stripped = inner.strip()
    whole_bold = stripped.startswith("<strong>") and stripped.endswith("</strong>") and stripped.count("<strong>") == 1
    text = _text(inner)
    if "=&gt;" in inner or "=>" in inner or (" + " in text and len(text) > 12):
        return "gram"
    if REF.search(text) and not text.endswith(("॥", "॥'")):
        return "gram" if whole_bold else "plain"
    if whole_bold and _looks_like_verse(text):
        return "quote"
    return "gram" if whole_bold else "plain"


INLINE = re.compile(f"(?P<ref>{REF.pattern})|(?P<en>{LATIN.pattern})")


def _inline_one(m):
    if m.group("ref"):
        return f'<span class="ref">{m.group("ref").strip()}</span>' if "." in m.group("ref") else m.group("ref")
    word = m.group("en")
    return f'<span class="en" lang="en">{word}</span>' if len(word) > 1 or word in "aI" else word


def _inline(inner):
    """Arrows, references and English inside one paragraph (text only, never inside tags)."""
    inner = inner.replace("=&gt;", "→")
    parts = re.split(r"(<[^>]+>)", inner)
    for i, part in enumerate(parts):
        if part.startswith("<"):
            continue
        parts[i] = INLINE.sub(_inline_one, part)
    return "".join(parts)


def _entry(inner):
    """Split a gloss paragraph into its headword and the explanation."""
    lead = ""
    m0 = re.match(r"^(<strong>)", inner)
    body = inner[len(m0.group(1)):] if m0 else inner
    m = HEAD.match(body)
    if not m or not _text(m.group(1)):
        return None
    word, sep = m.group(1).rstrip(), m.group(2)
    if len(_text(word).split()) > 4:
        return None
    rest = body[m.end():]
    if m0:  # the headword was bold in the notes: keep the bold for the explanation only if it continues
        lead, rest = "", ("<strong>" + rest) if "</strong>" in rest else rest
    sep_mark = "।" if "।" in sep else "–"
    sep_html = " । " if sep_mark == "।" else ' <span class="dash">–</span> '
    return f'<span class="hw">{_inline(word)}</span>{sep_html}{lead}{_inline(rest)}'


def style_notes(html_text):
    """Mark the kinds of paragraph in the notes' HTML and group runs of quotes and grammar."""
    out, run_kind, run = [], None, []

    def flush():
        nonlocal run, run_kind
        if run:
            out.append(f'<div class="{run_kind}">' + "".join(run) + "</div>")
        run, run_kind = [], None

    pos = 0
    for m in P.finditer(html_text):
        between = html_text[pos:m.start()]
        if between.strip():
            flush()
            out.append(between)
        pos = m.end()
        inner = m.group(1)
        kind = _kind(inner)
        if kind in ("quote", "gram"):
            body = inner.strip()
            if body.count("<strong>") == 1 and body.startswith("<strong>") and body.endswith("</strong>"):
                body = body[len("<strong>"):-len("</strong>")]  # one bold run over the whole line: the block styles it
            if kind == "gram":
                entry = _entry(body)
                body = entry or _inline(body)
            else:
                body = _inline(body)
            if run_kind != kind:
                flush()
                run_kind = kind
            run.append(f"<p>{body}</p>")
            continue
        flush()
        entry = _entry(inner)
        out.append(f'<p class="entry">{entry}</p>' if entry else f"<p>{_inline(inner)}</p>")
    flush()
    out.append(html_text[pos:])
    return "".join(out)
