# Research Paper Formatter

Upload your paper → choose a style (or upload a journal's guidelines) → download a
submission-ready Word document.

## Start it

```
cd ~/research-formatter
./run.sh
```

Your browser opens the app at http://localhost:8501. Press `Ctrl+C` in the terminal to stop it.

**First time only: connect to Claude.** Make an Anthropic Console account and API key at
https://platform.claude.com/keys/api-keys (it needs a few dollars of credit), then paste the
key into the app's sidebar. You can also put it in your shell (`export ANTHROPIC_API_KEY=...`),
or install the `ant` tool and run `ant auth login`.

## Styles included

| Style | Typical fields |
|---|---|
| MLA 9 | Literature, English, modern languages, cultural studies |
| APA 7 | Psychology, education, social sciences, linguistics |
| Chicago, notes & bibliography | History, literature, art history, philosophy |
| Chicago, author-date | Social sciences, some interdisciplinary journals |
| MHRA | Modern languages, English (especially UK journals) |
| Harvard | Business, social sciences, many UK/Australian/Indian universities |
| IEEE | Engineering, computer science |
| **Custom** | Upload or paste any journal's author guidelines |

## How it works

1. **Reading** (`extract.py`): reads your file and keeps italics, footnotes, verse line
   breaks, and hints such as indented quotations.
2. **Converting** (`ai.py`): Claude labels each paragraph (title, heading, block quote, verse,
   reference entry and so on) and returns small find-and-replace edits for citations. It also
   returns the rewritten notes and reference list. **It never retypes your prose**, and the
   app lists every edit for you to review.
3. **Layout** (`render.py`): fixed code applies the fonts, spacing, margins, running head,
   page numbers, title page, block-quote indents, hanging indents and real Word footnotes.
4. **Gaps**: if a reference is missing details (a publisher, a page number), the tool doesn't
   guess. It inserts a yellow **[CHECK: …]** placeholder for you to fill in.

To change a built-in style's rules, edit `styles.py`.

## Limitations

- `.docx` input gives the best results. PDF input loses italics and footnotes.
- Tables and images aren't carried over. Placeholders show where to paste them back.
- Output is `.docx`. For a PDF, use Word's File → Save As → PDF.
- Always proofread before submitting. Citation conversion is very good but not infallible.
