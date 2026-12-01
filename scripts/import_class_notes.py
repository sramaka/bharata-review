#!/usr/bin/env python3
"""
One-time import of the class notes (Word) into the book's content files.

The notes document is laid out as: class conventions (वर्गसम्प्रदायः, left out of the book),
the vandanas, an introduction (प्राक्कथनम्), then the Ādiparva itself. In the Ādiparva part,
each passage of the printed book appears as a picture of the printed lines, followed by
the notes on that passage. This script splits the notes at those pictures and writes:

  book/content/main/notes/pNN.md      notes for passage NN (pictures of the printed text dropped,
                                      since the book prints the transcribed text instead)
  book/content/main/media/            other pictures used in the notes
  book/content/front/06-prakkathanam.md

Which sentences each passage covers is recorded separately, in book/content/main/passages.json.

After the import the content files are the master copy and are edited by hand, so this script
refuses to overwrite them unless given --force.

Usage:
    python3 scripts/import_class_notes.py [--docx PATH] [--force]
"""
import argparse
import glob
import os
import re
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_DOCX = glob.glob(os.path.join(ROOT, "assets", "भारतसङ्ग्रहः आदिपर्व*.docx"))
CONTENT = os.path.join(ROOT, "book", "content")
NOTES_DIR = os.path.join(CONTENT, "main", "notes")
MEDIA_DIR = os.path.join(CONTENT, "main", "media")
PRAKKATHANAM = os.path.join(CONTENT, "front", "06-prakkathanam.md")

IMG = re.compile(r"!\[[^\]]*\]\(([^)]+)\)(\{[^}]*\})?")
MAIN_START = "अथ श्रीलक्ष्मणसूरि"   # the line that opens the Ādiparva in the notes
INTRO_START = "प्राक्कथनम्"


def is_text_picture(line):
    m = IMG.search(line)
    return bool(m and m.group(1).lower().endswith(".emf"))


def blank(line):
    return re.fullmatch(r"\s*>?\s*", line) is not None


def clean(lines, media_src):
    """Notes lines → tidy Markdown: no quote markers, separators or pictures of the printed text."""
    out = []
    for line in lines:
        line = re.sub(r"^\s*>\s?", "", line)
        if re.fullmatch(r"\s*(\*\*)?(\\\*)+(\*\*)?\s*", line):
            continue                                        # ****** separators
        if line.strip() in ("```{=html}", "<!-- -->", "```"):
            continue                                        # pandoc list-break artefacts
        if is_text_picture(line):
            name = os.path.basename(IMG.search(line).group(1))
            out.append(f"<!-- picture of the printed text in the notes ({name}) -->")
            continue

        def keep_picture(m):
            name = os.path.basename(m.group(1))
            os.makedirs(MEDIA_DIR, exist_ok=True)
            shutil.copy(os.path.join(media_src, name), os.path.join(MEDIA_DIR, name))
            return f"![](../media/{name})"
        out.append(IMG.sub(keep_picture, line).rstrip())
    text = "\n".join(out)
    return re.sub(r"\n{3,}", "\n\n", text).strip() + "\n"


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--docx", default=DEFAULT_DOCX[0] if DEFAULT_DOCX else None)
    ap.add_argument("--force", action="store_true", help="overwrite existing notes files")
    args = ap.parse_args()
    if not args.docx:
        sys.exit("No notes document found in assets/; pass --docx.")
    if os.path.isdir(NOTES_DIR) and os.listdir(NOTES_DIR) and not args.force:
        sys.exit(f"{os.path.relpath(NOTES_DIR, ROOT)} already has notes (edited by hand?). Use --force to overwrite.")

    tmp = tempfile.mkdtemp()
    md_path = os.path.join(tmp, "notes.md")
    subprocess.run(["pandoc", args.docx, "-t", "markdown", "--wrap=none",
                    f"--extract-media={tmp}", "-o", md_path], check=True)
    media_src = os.path.join(tmp, "media")
    lines = open(md_path, encoding="utf-8").read().split("\n")

    main_at = next(i for i, l in enumerate(lines) if MAIN_START in l)
    intro_at = next(i for i, l in enumerate(lines) if INTRO_START in l and i < main_at)

    # Pictures of the printed text mark the passages; neighbouring pictures (a passage across a page) count once
    markers, i = [], main_at
    while i < len(lines):
        if is_text_picture(lines[i]):
            j = i
            while j + 1 < len(lines) and (blank(lines[j + 1]) or is_text_picture(lines[j + 1])):
                j += 1
            markers.append((i, j))
            i = j + 1
        else:
            i += 1
    # The last picture is the closing line of the parva, with no notes after it
    if markers and not clean(lines[markers[-1][1] + 1:], media_src).strip():
        markers.pop()

    os.makedirs(NOTES_DIR, exist_ok=True)
    for old in glob.glob(os.path.join(NOTES_DIR, "p*.md")):
        os.remove(old)
    for k, (a, b) in enumerate(markers):
        end = markers[k + 1][0] if k + 1 < len(markers) else len(lines)
        body = lines[b + 1:end]
        if k == 0:                       # the invocation's introduction comes before its picture
            body = lines[main_at + 1:a] + body
        path = os.path.join(NOTES_DIR, f"p{k + 1:02d}.md")
        with open(path, "w", encoding="utf-8") as f:
            f.write(f"<!-- Class notes for passage {k + 1}. Imported from the class notes; edit freely. -->\n\n")
            f.write(clean(body, media_src))

    os.makedirs(os.path.dirname(PRAKKATHANAM), exist_ok=True)
    with open(PRAKKATHANAM, "w", encoding="utf-8") as f:
        f.write("---\ntitle: प्राक्कथनम्\nsubtitle: Introduction\n---\n\n")
        f.write("<!-- Imported from the class notes. Edit freely, or drop this section in book/book.json. -->\n\n")
        intro = [l for l in lines[intro_at + 1:main_at] if MAIN_START not in l]
        f.write(clean(intro, media_src))

    print(f"Wrote {len(markers)} notes files to {os.path.relpath(NOTES_DIR, ROOT)} and {os.path.relpath(PRAKKATHANAM, ROOT)}")


if __name__ == "__main__":
    main()
