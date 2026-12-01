# Ādiparva: Bhārata Saṅgraha with class notes

**Status:** draft, 2026-11-30. The book builds from its content files; foreword, reviewer's and coordinator's notes, and credits to come.

## Decisions so far

1. **Scope:** only Ādiparva (book pages 1–18, PDF pages 15–32).
2. **Structure:** cover, opening pages, then the main text. The main text follows the class's own passages, not the story episodes in `book/outline.md`.
6. **वर्गसम्प्रदायः:** left out of the book. The notes' प्राक्कथनम् is kept as an opening section.
3. **Language:** the notes are in Sanskrit and English, each where it suits.
4. **Translation:** none.
5. **Title and credits:** to be decided later.

## Book structure

How the book is built, and where to change what: [README.md](README.md). Early page design (A5): https://claude.ai/artifact/CVHRK1yV2bvdeGBExzUNQ8

1. **Cover**: `content/cover.md`. Wording provisional until the title and credits are decided.
2. **श्रीगुरुवन्दनम्**: `content/front/01-gurvandanam.md`.
3. **चित्रम्**: Lakshmana Suri's portrait, `content/front/02-portrait.md`.
4. **प्रास्ताविकं किञ्चित्** (foreword): `content/front/03-foreword.md`, text to be supplied.
5. **संशोधिका भणितिः** (reviewer's note): `content/front/04-reviewer.md`, text to be supplied.
6. **वर्गसंयोजकात्** (from the class coordinator): `content/front/05-coordinator.md`, text to be supplied.
7. **प्राक्कथनम्** (introduction from the class notes): `content/front/06-prakkathanam.md`.
8. **आदिपर्व**: 43 passages (`content/main/passages.json`), each with its मूलपाठः, पदच्छेदः and वर्गटिप्पण्यः (`content/main/notes/`).
9. **मुद्रणदोषाः**: the misprints corrected in the text, marked †.

## Open items

- **Logo:** the cover uses the logo from the class notes (`assets/samskrita_bharati_usa_logo_436.png`, 436 px). That is too small for a sharp printed cover; a large PNG (1500 px or more) or a vector file (SVG, PDF, EPS) is needed. To revisit later.
- **Title and credits:** cover wording, the teacher's name, and how the reviewer and coordinator are credited.
- **Class notes kept local:** the imported notes (`book/content/main/notes/`, `media/`, `front/06-prakkathanam.md`) and the notes docx are in `.gitignore`, because the repository is public. A fresh clone builds the book without them (with a warning). Decide later whether to publish them.
- **Pictures in the notes:** some (e.g. a ship's wheel) look like stock photos; check that they may be printed.
