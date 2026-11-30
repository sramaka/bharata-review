# Bhārata Saṅgraha Sanskrit OCR & Scholar Review Pipeline

## 1. Project Mission & Objective
Digitize, transcribe, and verify the classical Sanskrit work *Bhārata Saṅgraha* by Mahāmahopādhyāya M. Lakshmana Suri. The project combines local vision-based OCR extraction, automated sandhi analysis, and a web-based, scholar-friendly proofreading interface hosted on GitHub Pages that saves verified edits back to the GitHub repo (with a Google Drive backup) without requiring logins or technical knowledge.

---

## 2. Workspace & Environment Architecture
- **Primary OS / Host:** Ubuntu 24.04 LTS via WSL2 on Windows 11
- **Working Directory:** `~/ocr_bharata_sangrahaha/`
- **Python Environment:** Python 3.12+ virtual environment (`venv/`)
- **Key Python Packages:** `pymupdf` (page extraction, and web-image generation in the portal builder; the local server uses the standard library only)
- **Deployment Platform:** GitHub Pages (`https://sramaka.github.io/bharata-review/`), served from the root `index.html` on `main`
- **Backend Sync Webhook:** Google Apps Script Web App (code in `apps_script/Code.gs`; URL set in `APPS_SCRIPT_URL` at the top of `scripts/build_html_review.py`). It receives POST payloads `{page, content, log, saved_at}` from the portal, commits `output/verified/page_XXX.md` to this repo through the GitHub Contents API, and writes a backup copy to Google Drive (`bharata_verified_pages/`). The GitHub token (fine-grained, Contents read/write on `sramaka/bharata-review` only) is kept in the script's Script Properties as `GITHUB_TOKEN` and never reaches the browser. Without the token it saves to Drive only. Opening the web app URL in a browser (GET) reports whether GitHub saving is set up.
- **Site Rebuild:** `.github/workflows/rebuild-site.yml` rebuilds `index.html` on every push to `main` that touches `output/verified/`, `output/raw/`, `output/review_flags.json` or the builder, and commits it as `github-actions[bot]`. A saved page shows on the live site about two minutes after saving. The build uses the committed `page_web/` images, since the 300 DPI scans are not in the repo.

---

## 3. Directory Layout & Roles

```text
~/ocr_bharata_sangrahaha/
├── README.md                                  # Project overview and common tasks
├── .github/workflows/rebuild-site.yml         # Rebuilds index.html on GitHub when a page is saved
├── apps_script/Code.gs                        # Save backend (Google Apps Script): commits saves to GitHub + Drive backup
├── config/
│   └── agent_rules.md                         # Guidelines + template for 3-section Sanskrit transcription
├── input_pdf/                                 # (git-ignored)
│   └── bharata_sangraha.pdf                   # Source scanned PDF
├── page_images/                               # (git-ignored) 300 DPI renderings (page_015.png … page_032.png)
├── output/
│   ├── raw/                                   # Agent-generated OCR markdown (page_015.md … page_032.md), committed
│   ├── verified/                              # Scholar-verified pages, committed by the portal's save
│   ├── review_flags.json                      # Words flagged for scholar review (shown in the portal)
│   ├── corrections/                           # corrections.jsonl + summary.md built from the correction logs
│   └── proofread_bundle.html                  # (git-ignored) Optional offline portal with embedded scans (--standalone)
├── scripts/
│   ├── extract_pages.py                       # PyMuPDF extractor: extract_pages.py START END [--dpi N]
│   ├── build_html_review.py                   # Builds index.html + page_web/ from output/raw/ and page images
│   ├── local_review_and_direct_save_server.py # Local HTTP server (port 8000) with POST /save_verified → output/verified/
│   ├── collect_corrections.py                 # Correction logs in output/verified/ → output/corrections/ (AI feedback)
│   ├── padaccheda_worklist.py                 # Sentences whose source was corrected → padaccheda to regenerate
│   └── review_marks.py                        # Words the scholar asked the AI to check → AI replies as flags
├── index.html                                 # GitHub Pages portal, written by build_html_review.py (text only, ~0.4 MB)
├── page_web/                                  # Committed 1600px grayscale JPEG scans (~250 KB each) loaded by index.html
├── project_context_specification.md           # Project architecture and instructions (this file)
└── .gitignore                                 # Excludes venv/, .venv/, input_pdf/, page_images/, __pycache__/,
                                               #   output/proofread_bundle.html, *:Zone.Identifier
```

Current coverage in `output/raw/`: front matter on PDF pages **7–13** (Foreword pp. 7–11 and the Preface to the Second Edition on p. 11, in English; Works of the author on p. 12, in IAST; Contents on p. 13, in Devanagari) and the main text on PDF pages **15–32** (Ādiparva, book pages 1–18). Book page = PDF page − 14.

---

## 4. Text Schema & Annotation Standards
All transcribed markdown files in `output/raw/` and `output/verified/` must adhere strictly to the 3-section structure defined in `config/agent_rules.md`, headed `# पृष्ठम् ०XX` (Devanagari page number):

1. **`## १. मूलपाठः` (Devanagari OCR Text)**
   - Accurate, un-split transcription faithful to the source scan image.
   - Retains original verse numbering, section headers, dandas (`।`), and double dandas (`॥`).
   - A word broken across the page end keeps its trailing hyphen (e.g. `पाण्डुरित्ये-`).
   - No arbitrary modernisation or silent emendations.

2. **`## २. पदच्छेदसहितः पाठः` (Sandhi-Split Padaccheda)**
   - Exhaustive word-by-word sandhi decomposition of Section 1.
   - Distinct separation of compound members (*samāsa-vigraha*) according to Pāṇinian grammar.
   - Upasargas are never split off: `अभ्युपेत्य`, `आगतः`, `अतितराम्` (not `अभि-उप-एत्य`, `आ-गतः`, `अति-तराम्`). The negative अ-/अन्- and स्व are not split off either: `असौम्येन`, `स्वभार्यायाम्`. See `config/agent_rules.md`.

3. **`## ३. सम्पादनटिप्पण्यः` (Apparatus & Editorial Notes)**
   - Markdown table with columns `सङ्ख्या | स्थानम् | मूलपाठः | शोधितः पाठः | प्रकारः | विवरणम्`.
   - The `प्रकारः` column uses the standard badges:
     - `⚠️ मुद्रणदोषः` (Typographical / printing error in original scan)
     - `❓ संदिग्धम्` (Doubtful / ambiguous character or damaged print)
     - `ℹ️ व्याकरणम् / सन्धिः` (Grammatical or complex euphonic junction note)
     - `ℹ️ पृष्ठसन्धिः` (Sandhi spanning across page or line break)

The builder (`parse_sections`) detects sections by the heading text `मूलपाठ`, `पदच्छेद`, and `सम्पादन`, and only renders Section 3 lines that start and end with `|` as table rows.

---

## 5. Web Proofreading Portal Specifications (`scripts/build_html_review.py`)
The builder pairs each `output/raw/page_XXX.md` with a scan, skipping pages that have none. It converts `page_images/page_XXX.png` to `page_web/page_XXX.jpg` (1600px wide, grayscale, JPEG quality 80), regenerating only when the PNG is newer, so a fresh clone without `page_images/` still builds from the committed JPEGs. It writes `index.html`, which holds the page text and loads each scan on demand (with a content-hash query string for cache-busting) and prefetches the next one. `--standalone` instead writes `output/proofread_bundle.html` with all scans embedded, for offline use.

- **Scholar UX:** Tailored for a traditional Sanskrit scholar. Labels are in Sanskrit with English glosses, and no raw Markdown markup or technical prompts are shown.
- **Single-Row Header:** Page navigation and section toggles on the left; **📖 सम्पूर्णः ग्रन्थः**, a **⚙** settings drawer, and **💾 रक्षतु (Save)** on the right. The interface font is Noto Sans Devanagari (loaded from Google Fonts), with 14px+ text and 36px-tall buttons.
- **Page Navigation:** Previous / Next buttons, a page panel, and `Alt + ←/→` keyboard shortcuts. Pages are labelled by section and printed page (e.g. `आदिपर्व · पृ. १`, `प्रस्तावना (Foreword) · iii`), with the PDF page alongside. The builder derives these labels from `PARVAS`, `FRONT_MATTER` and `BOOK_PAGE_OFFSET` in `build_html_review.py`. `PARVAS` is also passed to the page as `PARVA_LIST`.
- **Page Panel:** The header button shows the current page, its status and its open review items. Clicking it (or `Alt + G`) opens a panel that works as a tree of the whole book:
  - Front matter first, then every parva from the Contents with its printed page range. Parvas with no transcribed pages yet are listed greyed out as *अलिखितम् (not transcribed yet)*.
  - Each parva heading shows ✔ saved / transcribed (and the parva's total pages when not all are transcribed), a progress bar, and its count of open review items (⚑n). Parvas fold open and shut. The current page's parva opens on its own.
  - Each page row shows its status (○ ● ✔), printed page, open review items and PDF page. The current page is highlighted.
  - A search box matches printed page (Devanagari or ASCII digits), PDF page, or parva name. Enter opens the first match. Filters: *All*, *⚑ To review* (open flags, marks or stale padaccheda), *Unsaved*.
  - Keyboard: ↑/↓ move through parvas and pages, → / ← open and close a parva, Enter opens a page, Esc closes the panel.
  - The footer totals saved pages and open review items for the book.
- **Marking Words for Later:** In either section, the reviewer selects a word (or puts the caret in it) and clicks **⚑ चिह्नयतु (Mark)** in the section header, or presses `Alt + M`. They then choose **मया पश्चात् (me, later)** or **AI-परीक्षणाय (ask the AI)**, with an optional note.
  - Marks are highlighted (teal for the reviewer, indigo for the AI) and listed first in the ⚑ card, with **दर्शयतु** and **निवारयतु (Clear)**.
  - They are included in ⚑ navigation and in export marking.
  - On save they are written to a `## ५. समीक्षाचिह्नानि (Marked for Review)` table (section, word, occurrence, for whom, note) and restored when the page reopens from `output/verified/`.
  - The AI answers with a review flag on the same word: either a correction (a `suggest` to accept) or a `kind: "reply"` explanation shown as `AI-उत्तरम्`.
  - A reply counts as settled once the reviewer clears the mark. Accepting a suggestion clears the mark automatically.
- **Review Navigation:** `‹ ⚑` / `⚑ ›` in the header (or `Alt + ↑/↓`) step through everything still to review across the whole book, in page order (मूलपाठः before पदच्छेदः). That covers open review flags, and padaccheda sentences whose source was corrected but which are not yet updated or confirmed. Each step jumps to the page, opens Section 2 if needed and selects the text. The counter shows `⚑ position / total`, or `✔ ०` when nothing is left, and navigation wraps around the book. On screens narrower than 1320px the Complete Text button shows only its icon, and below 1240px the title is hidden so the header stays on one row.
- **Page Status:** Each page shows `○ अपरीक्षितम्` (not yet saved), `● संशोधितम्, अरक्षितम्` (edited, not saved) or `✔ रक्षितम्` (saved). The same mark is shown in the page dropdown. Status is kept for the browser session only.
- **English Front Matter:** Pages marked `en` use a Latin serif font (Noto Serif), relabel Section 1 as "Original Text — English", and hide the पदच्छेदः toggle.
- **Side-by-Side Verification:** The left pane renders the 300 DPI scan with zoom controls (−/+ and Fit). The right pane renders the editable Devanagari text.
- **Movable Divider:** Drag the divider between the panes to resize them (limited to 20–80% width). Double-click it to reset to the default 48% split. The divider is hidden on narrow screens.
- **Section Visibility:** Section 1 (मूलपाठः) is visible by default. Sections 2 (पदच्छेदः) and 3 (टिप्पणी) are collapsible via toolbar toggles. Sections 1 and 2 are editable textareas. Section 3 is a read-only rendered table.
- **Auto-Fitting & Resizable Area:** Textareas automatically resize to the full height of the text content without internal scrollbars while preserving manual drag handles.
- **Settings (⚙ drawer):** A drawer on the right, closed with ✕, Esc or a click outside. Settings are kept in the browser's `localStorage` under `bharata-review-settings`; if storage is blocked they last for the visit. *Reset to defaults* restores them.
  - **Theme:** Light (default), Sepia (warmer paper for the text pane), Dark, or Device (follows the operating system and updates live). The theme is set as `data-theme` on `<html>`. The text pane's colours come from CSS variables (`--paper-bg`, `--card-bg`, `--editor-bg`, `--panel-*`), with per-theme overrides for the rest. The scan, the header and the export preview look the same in every theme.
  - **Interface language:** Sanskrit + English (default), Sanskrit only, or English only. Interface strings are written `संस्कृतम् (English)`; a translator shows one half or both. It rewrites text nodes and `title` / `placeholder` / `aria-label` attributes as they appear, through a MutationObserver, so messages built later (toasts, alerts, status chips, flag cards) follow the setting. Strings with no English half have entries in `UI_EN`. The book text, editors, notes, flag words and notes, change list, and the Complete Text preview are excluded (`UI_SKIP`), and exports are unaffected. New interface strings should keep the `संस्कृतम् (English)` form, with a lower-case letter in the English.
  - **Text:** the font with a live sample, size, and line spacing (Compact 1.55, Normal 1.75, Relaxed 2.0).
  - **Review:** whether review highlights are drawn on the text, and whether the portal reopens the last page viewed (on by default).
  - **Copy this page:** "Copy page text" and "Copy page with notes".
- **Typography:** A numeric font-size input (14–48, default 22), `A−` / `A+` step buttons, and a font family selector (`Tiro Devanagari Sanskrit` (default), `Martel`, `Sahitya`, `Noto Serif Devanagari`, `Siddhanta`). All but Siddhanta load from Google Fonts; Siddhanta works only if it is installed locally. The chosen font is also used for the notes table, the Complete Text preview, copied text and Word/PDF exports. Headings use larger regular-weight type, because Tiro has no bold.
- **Real-Time Proof Marks:** Edits to Section 1 are compared word by word (LCS diff) with the original OCR as they are typed. The results appear in a panel pinned to the bottom of the text pane, so they are always in view. The panel lists each change with surrounding context: deletions are struck through in red and insertions highlighted in amber/yellow (`#fef08a`). Clicking a change selects it in the editor. The panel can switch to a full-text view or collapse. A **↺ पूर्ववत् (Revert)** button restores the OCR text.
- **Correction Log:** The proof-marks panel lists every change from the original OCR (Section 1) and the AI padaccheda (Section 2), and the reviewer tags each one.
  - Section 1 changes are tagged `🔍 OCR-दोषः` (OCR misread the scan; the default), `⚠️ मुद्रणदोषः` (misprint in the printed book), or `✏️ अन्यत्` (other). Section 2 changes are tagged `✂️ पदच्छेददोषः` (AI padaccheda error; the default) or `✏️ अन्यत्`.
  - Changes that come from an accepted review flag are marked as AI suggestions. A flag of kind `print` defaults to मुद्रणदोषः.
  - Each change can carry a short note. A change made by accepting an AI suggestion starts with the AI's reason (the flag's `note`) as its note, which the reviewer can keep, edit or replace.
  - On save, the page gets a `## ४. संशोधनलेखः (Correction Log)` table: number, section, kind, before, after, context, source (reviewer / AI flag accepted) and note. The save payload also carries the same entries as a `log` array, with `saved_at`.
  - Misprints are not silently emended: the saved मूलपाठः keeps the printed reading, and the correction is appended to the Section 3 apparatus as a `⚠️ मुद्रणदोषः` row.
  - **In the Word/PDF exports** (when the List of Corrections is included), misprints are emended: the text shows the corrected reading followed by a superscript †n, linked to row †n of the appendix's misprint table, which gives the printed reading. Without the appendix the export keeps the printed reading. The saved pages always keep the printed reading.
  - The builder ignores Section 4 when reading the page text, but uses it to restore tags, notes and padaccheda status when the page reopens. Misprint entries are carried forward on later saves.
  - Saved misprints no longer differ from the OCR, so the changes panel lists them separately as **⚠️ मुद्रणदोषः — रक्षितः (saved misprint)** rows. **✎ सम्पादयतु (Edit)** puts the correction back into the text as a live change (restored as a misprint with its note), so its type or note can be changed. **✕ निष्कासयतु (Remove)** drops it and keeps the printed reading. On save, the reviewer's apparatus rows (`संशोधकेन निर्दिष्टः मुद्रणदोषः …`) for those misprints are replaced rather than appended, duplicates are removed, and the table is renumbered.
  - An AI flag on a word that has a saved misprint correction counts as resolved.
- **Saved Pages Reopen as Saved:** when `output/verified/page_XXX.md` exists (override with `--verified-dir`), the builder shows it instead of the raw OCR. The raw OCR stays as the baseline, so the proof marks and the log still cover every change since the OCR, and the page opens with status `✔ रक्षितम्`.
- **Padaccheda Follow-up:** Section 2 is never regenerated automatically.
  - For each Section 1 change, the app finds the matching Section 2 sentence by danda count. Every page has matching danda counts in Sections 1 and 2.
  - Each change shows one of three padaccheda statuses: `⚠ पदच्छेदः अद्यतनीयः` (needs updating; the Section 2 sentence gets an orange dashed highlight, with **दर्शयतु** to jump to it and **यथावत्** to confirm it is still correct), `✔ अद्यतितः` (the reviewer edited that Section 2 sentence), or `✔ यथावत्` (confirmed).
  - The status is saved in the log's `पदच्छेदः` column. If the danda counts don't line up, the change is flagged without a highlight.
- **Review Flags:** `output/review_flags.json` lists words that need the scholar's attention, keyed by PDF page.
  - Each entry has: `section` (`sec1`/`sec2`), the exact `match` text, an optional `suggest` replacement, a `kind`, and a `note`.
  - There are three kinds: `ocr` (transcription differs from the scan; red wavy highlight), `print` (matches the scan but is probably a misprint; amber), and `verify` (unclear in the scan; blue dotted).
  - Flagged words are highlighted inside the editors by a layer drawn behind the transparent textarea.
  - A ⚑ card above Section 1 lists the flags with notes. **दर्शयतु (Show)** selects the word in the text. **स्वीकरोतु (Accept)** applies the suggestion as a normal edit, so it appears in the proof marks and still needs saving.
  - A flag counts as resolved once its text no longer appears, or once the scholar clicks **✔ यथावत् (Keep as is)** to confirm the text is correct as it stands. The page button and page panel show the number of open review items (⚑n).
  - Kept flags are saved with the page as a `## ६. यथावत्स्वीकृतानि (Kept as Is)` table (section, word, kind, note), so they stay cleared after the site rebuilds. **↺ पुनः (Undo)** reopens one.
  - The transcriptions themselves are not changed by flagging.
  - **In exports:** the Complete Text option **⚑ समीक्षणीयानि (Mark Words to Review)**, on by default, marks each open flag in the Word/PDF/copied text. The word gets the flag's colour and a numbered ⚑n superscript, and a "Words to Review" list (number, word → suggestion, page, kind, note) closes each section. Plain-text copies show `word[⚑n]`. Accepted or edited-away flags are left out; untick the option for a clean copy.
- **Copy Actions:** Per-section copy buttons; "Copy page text" and "Copy page with notes" are in the ⚙ settings drawer. Where the browser supports it, the copied content is rich HTML that pastes cleanly into Word / Google Docs.
- **Complete Text View (सम्पूर्णः ग्रन्थः):** A modal that compiles all pages into one reader-friendly text, using the current in-browser edits.
  - Options choose which sections to include (1/2/3), show page-number headers, and join words hyphenated across page breaks (पृष्ठसन्धि-संयोजनम्, on by default).
  - Front matter (Foreword, Works, Contents) is included by default via **प्रस्तावनादि (Front Matter)**; untick it for the main text only. When it is included, it comes first, English pages use a Latin font, and a rule separates it from the main text.
  - Text is compiled per section (Foreword, each parva, …), so one section never runs on into the next. With only Section 1 selected, joining on, and page numbers off, each section renders as one continuous flow. Page headers use the section label (e.g. `आदिपर्व · पृ. ३ (PDF 017)`).
  - Exports: **Rich Copy**, **Word (.docx)**, **PDF / Print** (opens a print window, so pop-ups must be allowed), and **Markdown (.md)**.
  - Word and PDF exports are laid out as a book:
    - A title page.
    - A frontispiece (with the front matter): the author's portrait from `assets/lakshmana_suri_portrait.jpg` on its own page, captioned in Devanagari and Latin (`PORTRAIT_JPEG`, `PORTRAIT_CAPTION` in the builder). The builder embeds the JPEG as base64; the Word export packs it as `word/media/portrait.jpeg`. `assets/lakshmana_suri_portrait.png` is the original; the JPEG is a grayscale copy with the frame cropped off.
    - A linked अनुक्रमणिका (Table of Contents) listing each section with its printed page range (e.g. `आदिपर्व … पृ. १–१८`).
    - When front matter is included, part headings (`प्रस्तावनादि` / `मूलग्रन्थः`) on their own pages.
    - Each section starting on a new page under a heading.
    - Page numbers in the PDF footer.
  - **Source + padaccheda layout:** when both Section 1 and Section 2 are included, the padaccheda is set under each passage of the source text, not page by page. It is smaller, muted blue, indented, with a thin rule at the left.
    - Paragraphs are paired by position on each page. A page whose paragraph counts differ is kept as one pair.
    - Paragraphs split across a page break are joined in both texts. In the padaccheda, a page that continues a split word restates its head in parentheses (e.g. `(पाण्डुः इति ए)व`, `(इद)म्`), and the builder uses this to rejoin the word.
    - Long prose paragraphs are cut into chunks of a few sentences (about 320 characters) at the same danda in both texts. Every paragraph pair has matching dandas; any that don't are kept whole.
    - Verses and short lines are centred, prose gets a first-line indent, and a padaccheda identical to its source (e.g. `श्रीः`) is omitted.
    - Where a page's paragraphs don't pair one-to-one with its padaccheda (and in the English front matter, which has none), each paragraph is laid out on its own. English prose is justified with a first-line indent. Only short single lines (headings such as FOREWORD) are centred, and multi-line blocks such as place, date and signature are set flush left.
    - A पठनसङ्केतः (How to read) key explains the two styles.
    - With page numbers off, editorial notes are gathered at the end of each section, labelled by page. With page numbers on, they follow each page.
  - **Word export** produces a real `.docx` (Office Open XML). It is generated in the browser from the same export markup as the PDF and packed by a small built-in zip writer, with no external libraries. It uses named styles: `Source Text`, `Padaccheda`, `Padaccheda Centred`, `Body English`, Heading 1–3, `Notes Heading`, `Title`, and `toc 1`/`toc 2`. The table of contents is a real Word TOC field, pre-filled with linked entries; right-click → Update Field adds Word page numbers. Notes are Word tables with a repeating header row, and the footer has a PAGE field (none on the title page). Word shows the chosen text font (default Tiro Devanagari Sanskrit) only if it is installed on that computer.
  - Headings are real H1 (parts) / H2 (sections) / H3 (page markers, when page numbers are on), so Word's Navigation Pane and PDF links work. The in-app preview shows the same table of contents and headings. Exported files are named `bharata_sangraha_<first>_to_<last>` after the PDF pages included.
  - **✎ संशोधनसूची (List of Corrections):** an appendix at the end of the export (on by default), with its own entry in the table of contents. It is built from the same correction log that is saved with each page (`changeLogEntries`), so it covers both unsaved edits in the browser and corrections saved earlier, including misprints whose printed reading was kept. It lists misprints in the book by default. *+ OCR, पदच्छेदः* also lists OCR misreadings, padaccheda corrections and other edits. Each kind has its own table, with set column widths: number, page, printed / OCR / AI reading, corrected reading, context (the reading as it now stands in the text, in bold), and the reviewer's note. The appendix opens on a new page with a section-style heading. Spacing-only edits are left out, padaccheda rows only appear when the padaccheda is exported, and the appendix is omitted when there is nothing to list. The option label shows the count.
  - `Esc` closes the modal.
- **Zero-Prompt Persistence:** Clicking **💾 रक्षतु (Save)** POSTs `{page, content, log, saved_at}` (the full saved Markdown) to the Google Apps Script Web App URL as `text/plain`. The script commits it to `output/verified/page_XXX.md` on GitHub and copies it to Drive. The portal reads the JSON reply `{ok, github: {ok, commit|error}, drive: {ok, error?}}`. It marks the page saved only on success, with a toast naming where it was saved. A failure (`ok: false` or an HTTP error) shows an alert and leaves the page marked unsaved. A reply that is not JSON (an older script) counts as a Drive save.

### Local Review Server (`scripts/local_review_and_direct_save_server.py`)
Serves the repo root (the portal is at `http://localhost:8000/`) with CORS enabled. It also exposes `POST /save_verified`, which takes a JSON body `{page, content}` and writes it to `output/verified/page_XXX.md`.
**Note:** the generated portal currently always saves to the Apps Script URL and does not call `/save_verified`. The endpoint is available for local testing or a future local-save mode.

---

## 6. Common Developer / Agent Workflows

### A. Extract Pages from PDF
```bash
source venv/bin/activate
python3 scripts/extract_pages.py 15 32          # START END (1-indexed PDF pages, inclusive)
python3 scripts/extract_pages.py 7 13 --dpi 400 # optional render resolution (default 300)
```

### B. Transcribe a Target Page
When asked to transcribe `page_images/page_XXX.png`:
1. Read the image visually.
2. Read `config/agent_rules.md` for formatting and table syntax.
3. Generate `output/raw/page_XXX.md` with all three required sections.

### C. Preview Locally
```bash
venv/bin/python scripts/build_html_review.py
python3 scripts/local_review_and_direct_save_server.py
# open http://localhost:8000/
```

### D. Rebuild and Deploy Reviewer Portal
```bash
venv/bin/python scripts/build_html_review.py       # writes index.html and page_web/
git add index.html page_web/ scripts/ output/raw/
git commit -m "Update pages in review portal"
git push origin main
```

### E. Collecting Corrections as AI Feedback
After verified pages are pulled into `output/verified/`:
```bash
python3 scripts/collect_corrections.py        # → output/corrections/corrections.jsonl and summary.md
```
`summary.md` groups the logged changes by kind (OCR errors, padaccheda errors, misprints) with recurring character-level patterns (e.g. `श` → `ञ`). `config/agent_rules.md` tells the transcription agent to read it before transcribing.

### F. Regenerating Padaccheda after Source Corrections
```bash
python3 scripts/padaccheda_worklist.py         # → output/corrections/padaccheda_worklist.md + padaccheda_flags.json
# agent: write the new padaccheda for each listed sentence into "suggest" in padaccheda_flags.json
python3 scripts/padaccheda_worklist.py --merge output/corrections/padaccheda_flags.json
venv/bin/python scripts/build_html_review.py   # the suggestions appear as purple "नवः पदच्छेदः" review flags
```
The worklist lists sentences whose मूलपाठः the scholar corrected while the padaccheda was neither edited nor confirmed. Merged suggestions are `kind: "pada"` review flags on Section 2, which the scholar accepts in the portal.

### G. Answering Words the Scholar Asked the AI to Check
```bash
python3 scripts/review_marks.py                # → output/corrections/ai_review_requests.md + ai_review_replies.json
# agent: per entry, fill "suggest" (kind ocr / print / pada) or explain in "note" (kind reply)
python3 scripts/review_marks.py --merge output/corrections/ai_review_replies.json
venv/bin/python scripts/build_html_review.py
```

### H. Syncing Verified Files from Scholar
Scholar saves are committed straight to `output/verified/` on `main` by the Apps Script, and the GitHub Action rebuilds the site. Locally, **run `git pull` before working**, since both the saves and the site rebuilds arrive as new commits. Drive (`bharata_verified_pages/`) keeps a backup copy of each save.

**One-time setup of GitHub saving:**
1. On GitHub, go to Settings → Developer settings → Personal access tokens → Fine-grained tokens → Generate new token. Set Repository access to *Only select repositories* → `sramaka/bharata-review`, and Permissions to *Contents: Read and write*. Choose an expiry and note it: once the token expires, every save shows an error until you put a new token in Script Properties.
2. In the Apps Script project, replace the code with `apps_script/Code.gs`. Under Project Settings → Script Properties, add `GITHUB_TOKEN` with the token.
3. Go to Deploy → Manage deployments → edit the existing deployment → Version: *New version* → Deploy. This keeps the URL in the portal unchanged. Authorise the new permission (external requests) when asked.
4. Open the web app URL in a browser: it should show `"github":true`.

Anyone holding the web app URL (it is in the public `index.html`) can save pages. Saves are limited to `output/verified/page_NNN.md` files containing a मूलपाठः section, and every save is a git commit, so it can be reviewed and reverted.
