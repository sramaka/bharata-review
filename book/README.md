# The Ādiparva book

The book is built from three kinds of file, kept apart so each can change on its own:

| What | Where | Change it to… |
| :--- | :--- | :--- |
| **Structure** | [book.json](book.json) | reorder sections, leave one out (`"include": false`), rename labels, hide the padaccheda or notes |
| **Format** | [theme/book.css](theme/book.css) | change page size, margins, fonts, colours, spacing (the tokens at the top come first) |
| **Content** | [content/](content/) | write the foreword and notes, edit the cover, change passage divisions |

The text and its padaccheda are not copied into the book's files. They are read at build time from `output/verified/` (or `output/raw/` for pages not yet verified), so a correction made in the review portal reaches the book on the next build.

## Build

```bash
python3 scripts/build_book.py          # → book/build/adiparva_book.html
python3 scripts/build_book.py --docx   # also → book/build/adiparva_book.docx (for editors)
```

Open the HTML in Chrome and use Print › Save as PDF. Page size, margins and page numbers come from the theme. The build folder is not committed.

## PDF for review

```bash
python3 scripts/make_pdf.py book                    # rebuild from the latest content → book/build/adiparva_book_<date>.pdf
python3 scripts/make_pdf.py md path/to/file.md      # any Markdown file → PDF beside it
python3 scripts/make_pdf.py sources                 # mahabharata_sources.md → mahabharata_sources.pdf, in theme/sources.css
python3 scripts/make_pdf.py joins                   # output/corrections/padaccheda_joins.md → .pdf beside it, in theme/joins.css
python3 scripts/make_pdf.py morphology              # output/morphology/adiparva_words.json + findings.md → adiparva_morphology.pdf, in theme/morphology.css
```

The script prints with headless Chrome, Chromium or Edge. It finds one on Linux or, under WSL, on Windows, and `CHROME=/path/to/browser` picks one explicitly. Fonts come from Google Fonts, so it needs internet access. It also trims the empty end of a padaccheda band that breaks across a page (Chrome stretches a broken box to the foot of the page), so use it rather than printing the HTML by hand. The book PDF includes the class notes, which are kept local.

## Content

- `content/cover.md`: the cover's lines as `key: value` fields.
- `content/front/`: the opening pages, in the order `book.json` lists them:
  - `01-gurvandanam.md`: the vandanas, one half-verse per line, a `## heading` above each.
  - `02-portrait.md`: the frontispiece picture and its caption.
  - `02a-jivanacaritam.md`: the author's life, in Sanskrit, rendered from the English biography in the source book's preface (kept in the file as a comment).
  - `02b-krtayah.md`: the author's works, by kind. A `class:` field in a prose page's front matter adds a layout from the theme (here `works`).
  - `03-foreword.md`, `04-reviewer.md`, `05-coordinator.md`: a title, signature fields (`author`, `place`, `date`) and the text in Markdown. Each holds a bracketed placeholder until its text is written.
  - `06-prakkathanam.md`: the introduction from the class notes.
- `content/main/passages.json`: the passages of the Ādiparva. Each passage lists the sentences it covers, its notes file, and optionally a heading and a `verse` layout. Run `python3 scripts/build_book.py --sentences` to see the sentence numbers. The build warns if a passage's first sentence no longer matches its `starts` text, or if a sentence is in no passage.
- `content/main/notes/pNN.md`: the class notes for passage NN, in Markdown. Pictures go in `content/main/media/`.
- **Units.** The book does not print a class passage as one block. The build cuts each passage into units of about 320 characters of source text (two to four sentences), each with its मूलपाठः, पदच्छेदः and the notes on its own words. A notes block goes to the unit whose text holds its first word, searching forward from the block before. Grammar lines (bold, with a sūtra number, or with `=>`), verses, lists and pictures stay with the block before them. To move a block, put `<!-- unit: N -->` (N = a sentence number) on the line before it; the blocks after it follow on from there. Each build writes `build/notes_placement.txt`, listing the blocks that moved more than one unit. Set `"split_units": false` in `book.json` to print whole passages again.
  - Mark a quoted verse by starting each of its lines with `> `. The book sets marked lines in the text face, indented like verse; nothing else is set as verse.
  - The rest is sorted when the book is built (`scripts/notes_style.py`). A gloss that starts with a headword and a dash (`भीष्मः – …`) gets the headword highlighted. Grammar lines (derivations with `+` or `=>`, sūtras with references) go in a ruled block. References such as (३.३.५८) are muted, and English is set in italic.

The notes were imported once from the class notes document with `scripts/import_class_notes.py`. The content files are now the master copy. Re-running the import overwrites them, and needs `--force`.

## Adding a new kind of section

Each section `type` in `book.json` (`cover`, `verses`, `portrait`, `prose`, `main`, `misprints`) is one function in `scripts/build_book.py`, listed in `SECTIONS`. A new kind of page is a new function there, plus its styles in the theme.
