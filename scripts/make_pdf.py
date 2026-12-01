#!/usr/bin/env python3
"""Make PDFs for review, on demand, from the latest content.

    python3 scripts/make_pdf.py book                  # rebuild the book → book/build/adiparva_book_<date>.pdf
    python3 scripts/make_pdf.py md FILE.md [-o OUT]   # any Markdown file → PDF (default: next to it)

The PDF is printed by headless Chrome or Chromium. The script looks for one in this order:
$CHROME, chrome/chromium on PATH, Playwright's Chromium, then Chrome or Edge on Windows (under WSL).
Fonts come from Google Fonts, so the machine needs internet access.
"""
import argparse
import datetime
import glob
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


def print_pdf(html, pdf):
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
    print(f"Wrote {os.path.relpath(pdf, ROOT)}")


def make_book(out):
    subprocess.run([sys.executable, os.path.join(ROOT, "scripts", "build_book.py")], check=True)
    out = out or os.path.join(ROOT, "book", "build", f"adiparva_book_{datetime.date.today().isoformat()}.pdf")
    print_pdf(BOOK_HTML, out)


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


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="what", required=True)
    b = sub.add_parser("book", help="rebuild the book and print it")
    b.add_argument("-o", "--out", help="PDF path (default: book/build/adiparva_book_<date>.pdf)")
    m = sub.add_parser("md", help="print a Markdown file")
    m.add_argument("file")
    m.add_argument("-o", "--out", help="PDF path (default: the Markdown file's name with .pdf)")
    a = ap.parse_args()
    make_book(a.out) if a.what == "book" else make_md(a.file, a.out)


if __name__ == "__main__":
    main()
