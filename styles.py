"""Formatting style definitions.

Each style has two halves:
  * layout settings  -> applied deterministically by render.py (fonts, spacing, margins,
                        headers, title page, block quotes, reference list layout)
  * citation_instructions -> handed to Claude, which converts in-text citations, notes
                        and the reference list into the style.

Custom journal guidelines are turned into a spec with exactly the same shape
(see ai.spec_from_guidelines), so everything downstream treats them identically.
"""

import copy

# --------------------------------------------------------------------------- #
# Shared building blocks
# --------------------------------------------------------------------------- #

_HEAD_PLAIN = {"align": "left", "bold": True, "italic": False}

BASE = {
    "font": "Times New Roman",
    "font_size": 12,
    "line_spacing": 2.0,          # 1.0 single, 1.5, 2.0 double
    "space_after_pt": 0,
    "first_line_indent_in": 0.5,
    "margins_in": 1.0,
    "page_size": "letter",        # letter | a4
    "alignment": "left",          # left | justify
    "page_number": {
        "position": "header_right",   # header_right | footer_center | none
        "prefix": "none",             # none | author_surname | running_head
        "skip_first_page": False,
    },
    "title_page": False,
    "first_page_block": False,     # MLA-style name/instructor/course/date block
    "repeat_title_on_first_page": True,
    "title": {"align": "center", "bold": False, "italic": False},
    "headings": [
        {"align": "center", "bold": True, "italic": False},
        {"align": "left", "bold": True, "italic": False},
        {"align": "left", "bold": True, "italic": True},
    ],
    "abstract": {"include": False, "label": "Abstract", "own_page": False},
    "block_quote": {"left_indent_in": 0.5, "right_indent_in": 0.0, "line_spacing": 2.0},
    "notes": {"kind": "none", "font_size": 10, "line_spacing": 1.0},   # footnotes | endnotes | none
    "references": {
        "title": "References",
        "align": "center",
        "bold": False,
        "new_page": True,
        "hanging_indent": True,
        "numbered": False,
        "line_spacing": 2.0,
        "blank_line_between": False,
    },
    "citation_instructions": "",
}


def _make(key, name, used_in, description, overrides, citation_instructions):
    spec = copy.deepcopy(BASE)
    for k, v in overrides.items():
        if isinstance(v, dict) and isinstance(spec.get(k), dict):
            spec[k].update(v)
        else:
            spec[k] = v
    spec.update(
        key=key,
        name=name,
        used_in=used_in,
        description=description,
        citation_instructions=citation_instructions.strip(),
    )
    return spec


# --------------------------------------------------------------------------- #
# Built-in styles
# --------------------------------------------------------------------------- #

MLA = _make(
    "mla9",
    "MLA (9th edition)",
    "Literature, English studies, modern languages, cultural studies",
    "Author-page citations (Morrison 45), Works Cited list, no title page, "
    "surname + page number in the header.",
    {
        "page_number": {"position": "header_right", "prefix": "author_surname"},
        "first_page_block": True,
        "headings": [_HEAD_PLAIN, {"align": "left", "bold": False, "italic": True},
                     {"align": "left", "bold": False, "italic": False}],
        "references": {"title": "Works Cited", "bold": False},
    },
    """
MLA Handbook, 9th edition.
IN-TEXT: parenthetical author-page with no comma and no "p.": (Morrison 45), (Morrison 45-47).
If the author is named in the sentence, give only the page: (45). Two authors: (Gilbert and Gubar 12).
Three or more: (Hutcheon et al. 8). No author: shortened title, italicised or in quotation marks as in
the entry. Several works by one author: (Woolf, Room 34). Unpaginated sources: omit the page or use a
locator such as par. 4, ch. 3, 00:12:30. For verse give line numbers (lines 5-8 on first use, then 5-8);
for plays give act.scene.line (Hamlet 3.1.56-60) using arabic numerals.
Citation goes before the sentence's final punctuation, except for set-off block quotations,
where it goes AFTER the final punctuation.
QUOTATIONS: double quotation marks; single inside double. Prose longer than four typed lines and verse
longer than three lines are block quotations with no quotation marks.
TITLES: italicise titles of self-contained works (books, plays, films, journals, long poems published
as books); put titles of works inside containers in double quotation marks (articles, essays, short
stories, poems, chapters).
WORKS CITED: alphabetical by author surname. Core elements in order, each followed by its
punctuation: Author. Title of Source. Title of Container, Other contributors, Version, Number,
Publisher, Publication date, Location. Then optional second container.
Examples:
  Morrison, Toni. <i>Beloved</i>. Alfred A. Knopf, 1987.
  Said, Edward W. "Reflections on Exile." <i>Reflections on Exile and Other Essays</i>, Harvard UP, 2000, pp. 173-86.
  Spivak, Gayatri Chakravorty. "Can the Subaltern Speak?" <i>Marxism and the Interpretation of Culture</i>, edited by Cary Nelson and Lawrence Grossberg, U of Illinois P, 1988, pp. 271-313.
  Bhabha, Homi K. "Of Mimicry and Man." <i>October</i>, vol. 28, 1984, pp. 125-33. <i>JSTOR</i>, https://doi.org/10.2307/778467.
Use "UP" for University Press; "edited by", "translated by"; three or more authors -> first author, et al.
Repeated author: three hyphens ---. in place of the name for subsequent entries.
NOTES: MLA uses parenthetical citation; convert bibliographic footnotes into in-text citations.
Keep genuinely discursive (content) notes as notes.
""",
)

APA = _make(
    "apa7",
    "APA (7th edition)",
    "Psychology, education, social sciences, linguistics, nursing",
    "Author-date citations (Smith, 2020, p. 45), title page, abstract, running head, "
    "five-level heading system, References list.",
    {
        "page_number": {"position": "header_right", "prefix": "running_head"},
        "title_page": True,
        "title": {"align": "center", "bold": True},
        "abstract": {"include": True, "label": "Abstract", "own_page": True},
        "references": {"title": "References", "bold": True},
    },
    """
APA Publication Manual, 7th edition.
IN-TEXT: author-date. Parenthetical (Smith, 2020) or narrative Smith (2020). Direct quotations need a
page: (Smith, 2020, p. 45) / (Smith, 2020, pp. 45-47); unpaginated: para. 4, Section heading.
Two authors: (Gilbert & Gubar, 1979) in parentheses, "Gilbert and Gubar (1979)" in narrative.
Three or more authors: first author et al. from the first citation: (Hutcheon et al., 2006).
Multiple works in one parenthesis: alphabetical, separated by semicolons.
Same author same year: 2020a, 2020b. Classical/republished works: (Freud, 1900/1953).
QUOTATIONS: double quotation marks. 40 words or more -> block quotation, no quotation marks,
citation after the final punctuation.
REFERENCES: alphabetical by first author's surname; up to 20 authors listed, surname + initials;
"&" before the final author. Sentence case for titles of books and articles; title case for journal
names. Italicise book titles and journal name + volume number.
Examples:
  Morrison, T. (1987). <i>Beloved</i>. Alfred A. Knopf.
  Said, E. W. (2000). Reflections on exile. In <i>Reflections on exile and other essays</i> (pp. 173-186). Harvard University Press.
  Bhabha, H. K. (1984). Of mimicry and man: The ambivalence of colonial discourse. <i>October, 28</i>, 125-133. https://doi.org/10.2307/778467
Include DOIs as https://doi.org/... when present in the source. Do not include retrieval dates unless
the content is designed to change.
HEADINGS: Level 1 centred bold title case; Level 2 flush-left bold title case; Level 3 flush-left bold
italic title case. Do not label the introduction "Introduction" at the top (the paper title serves).
NOTES: convert bibliographic footnotes into author-date citations; keep content footnotes as footnotes.
""",
)

CHICAGO_NB = _make(
    "chicago_nb",
    "Chicago (notes & bibliography)",
    "History, literature, art history, philosophy, religious studies",
    "Footnote citations with a Bibliography; shortened notes after first citation. "
    "Turabian-style title page.",
    {
        "page_number": {"position": "header_right", "prefix": "none", "skip_first_page": True},
        "title_page": True,
        "repeat_title_on_first_page": False,
        "title": {"align": "center", "bold": True},
        "headings": [{"align": "center", "bold": True, "italic": False},
                     {"align": "center", "bold": False, "italic": False},
                     {"align": "left", "bold": True, "italic": False}],
        "block_quote": {"line_spacing": 1.0},
        "notes": {"kind": "footnotes", "font_size": 10, "line_spacing": 1.0},
        "references": {"title": "Bibliography", "bold": False, "line_spacing": 1.0,
                       "blank_line_between": True},
    },
    """
Chicago Manual of Style (18th edition), notes and bibliography system.
CITATIONS: every citation is a numbered FOOTNOTE. The note reference number goes after the punctuation
(except dashes) at the end of the clause or sentence. Convert all parenthetical citations into
footnotes; remove the parenthetical from the text.
FIRST NOTE (full):
  1. Toni Morrison, <i>Beloved</i> (Alfred A. Knopf, 1987), 45.
  2. Edward W. Said, "Reflections on Exile," in <i>Reflections on Exile and Other Essays</i> (Harvard University Press, 2000), 175.
  3. Homi K. Bhabha, "Of Mimicry and Man," <i>October</i> 28 (1984): 127, https://doi.org/10.2307/778467.
SUBSEQUENT NOTES (shortened): Surname, Short Title, page.  e.g.  Morrison, <i>Beloved</i>, 52.
Bhabha, "Mimicry," 129. Prefer shortened notes to "ibid." (Chicago 18 discourages ibid.).
Publisher place is optional in the 18th edition; omit it unless the source already relies on it
consistently.
BIBLIOGRAPHY: alphabetical; first author inverted; periods between elements.
  Morrison, Toni. <i>Beloved</i>. Alfred A. Knopf, 1987.
  Said, Edward W. "Reflections on Exile." In <i>Reflections on Exile and Other Essays</i>, 173-86. Harvard University Press, 2000.
  Bhabha, Homi K. "Of Mimicry and Man." <i>October</i> 28 (1984): 125-33. https://doi.org/10.2307/778467.
QUOTATIONS: double quotation marks; five or more lines (roughly 100+ words) of prose, or two or more
lines of verse, become block quotations without quotation marks.
Keep existing content (discursive) notes; reformat any bibliographic material inside them.
""",
)

CHICAGO_AD = _make(
    "chicago_ad",
    "Chicago (author-date)",
    "Social sciences, anthropology, sciences, some interdisciplinary humanities journals",
    "Author-date citations (Smith 2020, 45) with a References list.",
    {
        "page_number": {"position": "header_right", "prefix": "none", "skip_first_page": True},
        "title_page": True,
        "repeat_title_on_first_page": False,
        "title": {"align": "center", "bold": True},
        "block_quote": {"line_spacing": 1.0},
        "references": {"title": "References", "bold": False, "line_spacing": 1.0,
                       "blank_line_between": True},
    },
    """
Chicago Manual of Style (18th edition), author-date system.
IN-TEXT: (Author Year, page) with no comma between author and year: (Morrison 1987, 45).
Two authors: (Gilbert and Gubar 1979, 12). Four or more: (Hutcheon et al. 2006). Several sources:
separated by semicolons. Citation goes before the closing punctuation except after block quotations.
REFERENCE LIST titled "References"; alphabetical; year immediately after author.
  Morrison, Toni. 1987. <i>Beloved</i>. Alfred A. Knopf.
  Said, Edward W. 2000. "Reflections on Exile." In <i>Reflections on Exile and Other Essays</i>, 173-86. Harvard University Press.
  Bhabha, Homi K. 1984. "Of Mimicry and Man." <i>October</i> 28: 125-33. https://doi.org/10.2307/778467.
Headline-style capitalisation for titles. Convert bibliographic footnotes into author-date citations;
keep content notes as footnotes.
QUOTATIONS: double quotation marks; 100+ words become block quotations.
""",
)

MHRA = _make(
    "mhra",
    "MHRA",
    "Modern languages, English literature, humanities (especially UK journals)",
    "Footnote citations, single quotation marks, Bibliography; common in British humanities.",
    {
        "line_spacing": 1.5,
        "page_size": "a4",
        "margins_in": 1.0,
        "page_number": {"position": "footer_center", "prefix": "none", "skip_first_page": False},
        "title": {"align": "center", "bold": True},
        "headings": [{"align": "left", "bold": True, "italic": False},
                     {"align": "left", "bold": False, "italic": True},
                     {"align": "left", "bold": False, "italic": False}],
        "block_quote": {"left_indent_in": 0.5, "line_spacing": 1.0},
        "notes": {"kind": "footnotes", "font_size": 10, "line_spacing": 1.0},
        "references": {"title": "Bibliography", "bold": True, "align": "left",
                       "line_spacing": 1.5},
    },
    """
MHRA Style Guide (Modern Humanities Research Association).
CITATIONS: footnotes. Note reference after punctuation. Convert parenthetical citations to footnotes.
After a work's first full citation, later references may be shortened (Surname, Short Title, p. 12)
or, for a primary text cited frequently, given in parentheses in the text after the first note says
so, e.g. note: 'Toni Morrison, <i>Beloved</i> (New York: Knopf, 1987), p. 45. Further references are
to this edition and are given in the text.' then later (p. 52).
FIRST NOTE FORMS (note the place of publication, colon, publisher, year in parentheses, and "p."/"pp."):
  Toni Morrison, <i>Beloved</i> (New York: Knopf, 1987), p. 45.
  Edward W. Said, 'Reflections on Exile', in <i>Reflections on Exile and Other Essays</i> (Cambridge, MA: Harvard University Press, 2000), pp. 173-86 (p. 175).
  Homi K. Bhabha, 'Of Mimicry and Man', <i>October</i>, 28 (1984), 125-33 (p. 127).
(Journal articles: no "p." for the article's page range; the cited page in parentheses with "p.")
QUOTATIONS: SINGLE quotation marks, double for quotations within quotations. Convert double to single
quotation marks around quotations and titles of short works. Quotations over about 40 words, or more
than two lines of verse, are set off as indented blocks without quotation marks.
Punctuation goes outside closing quotation marks unless it belongs to the quotation.
BIBLIOGRAPHY: alphabetical; first author's name inverted (Morrison, Toni); same elements as the
note, without the cited page:
  Morrison, Toni, <i>Beloved</i> (New York: Knopf, 1987)
  Bhabha, Homi K., 'Of Mimicry and Man', <i>October</i>, 28 (1984), 125-33
Page ranges: elide to the fewest digits with a minimum of two (125-33, 173-86, 1-9, 10-12).
Dates in text: 26 December 2026. Use -ize spellings only if already used; do not alter the author's
spelling otherwise.
""",
)

HARVARD = _make(
    "harvard",
    "Harvard",
    "Business, social sciences, humanities in UK/Australian/Indian universities",
    "Author-date citations (Smith, 2020, p. 45) with a Reference list (Cite Them Right conventions).",
    {
        "line_spacing": 1.5,
        "page_size": "a4",
        "page_number": {"position": "footer_center", "prefix": "none"},
        "title": {"align": "center", "bold": True},
        "headings": [{"align": "left", "bold": True, "italic": False},
                     {"align": "left", "bold": True, "italic": True},
                     {"align": "left", "bold": False, "italic": True}],
        "block_quote": {"line_spacing": 1.0},
        "references": {"title": "Reference list", "bold": True, "align": "left",
                       "line_spacing": 1.5, "hanging_indent": False,
                       "blank_line_between": True},
    },
    """
Harvard referencing (Cite Them Right conventions).
IN-TEXT: (Author, Year) or (Author, Year, p. page): (Morrison, 1987, p. 45). Narrative: Morrison (1987,
p. 45) argues... Two authors: (Gilbert and Gubar, 1979). Four or more: (Hutcheon et al., 2006).
Same author same year: 2020a, 2020b.
REFERENCE LIST: alphabetical by surname; year in parentheses after author; italicise the title of the
book or journal.
  Morrison, T. (1987) <i>Beloved</i>. New York: Alfred A. Knopf.
  Said, E.W. (2000) 'Reflections on exile', in <i>Reflections on exile and other essays</i>. Cambridge, MA: Harvard University Press, pp. 173-186.
  Bhabha, H.K. (1984) 'Of mimicry and man: the ambivalence of colonial discourse', <i>October</i>, 28, pp. 125-133. Available at: https://doi.org/10.2307/778467.
QUOTATIONS: single quotation marks; quotations longer than about two lines/40 words are indented
blocks without quotation marks.
Convert bibliographic footnotes into in-text citations; keep content notes as footnotes.
""",
)

IEEE = _make(
    "ieee",
    "IEEE",
    "Engineering, computer science, technical and digital-humanities computing papers",
    "Numbered citations [1] in order of first appearance, numbered References list.",
    {
        "line_spacing": 1.0,
        "space_after_pt": 6,
        "first_line_indent_in": 0.25,
        "alignment": "justify",
        "page_number": {"position": "footer_center", "prefix": "none"},
        "title": {"align": "center", "bold": True},
        "headings": [{"align": "center", "bold": False, "italic": False},
                     {"align": "left", "bold": False, "italic": True},
                     {"align": "left", "bold": False, "italic": True}],
        "abstract": {"include": True, "label": "Abstract", "own_page": False},
        "block_quote": {"line_spacing": 1.0},
        "references": {"title": "References", "align": "center", "bold": False,
                       "new_page": False, "hanging_indent": False, "numbered": True,
                       "line_spacing": 1.0},
    },
    """
IEEE reference style.
IN-TEXT: square-bracketed numbers assigned in order of FIRST citation in the text: [1], [2], [3].
Reuse a source's number for every later citation. Several sources: [1], [3] or a range [4]-[6].
Pages, if needed: [1, p. 45]. The number may be used as a noun ("as shown in [2]") or placed before
punctuation. Replace author-date or note citations with numbers.
REFERENCE LIST: ordered by citation number (NOT alphabetical). Do NOT include the "[n]" number in the
reference text itself - the app adds the numbering. Initials before surname.
  T. Morrison, <i>Beloved</i>. New York, NY, USA: Alfred A. Knopf, 1987.
  E. W. Said, "Reflections on exile," in <i>Reflections on Exile and Other Essays</i>. Cambridge, MA, USA: Harvard Univ. Press, 2000, pp. 173-186.
  H. K. Bhabha, "Of mimicry and man," <i>October</i>, vol. 28, pp. 125-133, 1984, doi: 10.2307/778467.
Headings may be numbered with Roman numerals (I. INTRODUCTION) - only add numbering if the
custom guidelines request it.
Convert bibliographic footnotes into numbered citations; keep content notes as footnotes.
""",
)

PRESETS = {s["key"]: s for s in [MLA, APA, CHICAGO_NB, CHICAGO_AD, MHRA, HARVARD, IEEE]}


# --------------------------------------------------------------------------- #
# JSON schema used when Claude builds a spec from a journal's guidelines
# --------------------------------------------------------------------------- #

def _obj(props):
    return {"type": "object", "properties": props,
            "required": list(props), "additionalProperties": False}


_S = {"type": "string"}
_N = {"type": "number"}
_B = {"type": "boolean"}
_ALIGN = {"type": "string", "enum": ["left", "center"]}
_HEAD = _obj({"align": _ALIGN, "bold": _B, "italic": _B})

SPEC_SCHEMA = _obj({
    "name": _S,
    "font": _S,
    "font_size": _N,
    "line_spacing": _N,
    "space_after_pt": _N,
    "first_line_indent_in": _N,
    "margins_in": _N,
    "page_size": {"type": "string", "enum": ["letter", "a4"]},
    "alignment": {"type": "string", "enum": ["left", "justify"]},
    "page_number": _obj({
        "position": {"type": "string", "enum": ["header_right", "footer_center", "none"]},
        "prefix": {"type": "string", "enum": ["none", "author_surname", "running_head"]},
        "skip_first_page": _B,
    }),
    "title_page": _B,
    "first_page_block": _B,
    "repeat_title_on_first_page": _B,
    "title": _obj({"align": _ALIGN, "bold": _B, "italic": _B}),
    "headings": {"type": "array", "items": _HEAD},
    "abstract": _obj({"include": _B, "label": _S, "own_page": _B}),
    "block_quote": _obj({"left_indent_in": _N, "right_indent_in": _N, "line_spacing": _N}),
    "notes": _obj({
        "kind": {"type": "string", "enum": ["footnotes", "endnotes", "none"]},
        "font_size": _N,
        "line_spacing": _N,
    }),
    "references": _obj({
        "title": _S, "align": {"type": "string", "enum": ["left", "center"]}, "bold": _B,
        "new_page": _B, "hanging_indent": _B, "numbered": _B, "line_spacing": _N,
        "blank_line_between": _B,
    }),
    "citation_instructions": _S,
})


def normalize_spec(spec):
    """Fill any gaps in a spec (e.g. from Claude) with defaults and clamp silly values."""
    out = copy.deepcopy(BASE)
    for k, v in spec.items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k].update(v)
        else:
            out[k] = v
    heads = [h for h in (out.get("headings") or []) if isinstance(h, dict)]
    while len(heads) < 3:
        heads.append(copy.deepcopy(BASE["headings"][len(heads)]))
    out["headings"] = heads[:3]
    out["font_size"] = min(max(float(out["font_size"]), 8), 16)
    out["line_spacing"] = min(max(float(out["line_spacing"]), 1.0), 3.0)
    out["margins_in"] = min(max(float(out["margins_in"]), 0.5), 2.0)
    out.setdefault("key", "custom")
    return out
