"""Claude calls: (1) analyse + convert a paper into a style, (2) read journal guidelines.

Design choice: Claude never re-types the paper. It labels each paragraph's role and returns
small find/replace edits for citations, plus the rewritten notes and reference list. Your
prose is copied from the original file untouched, and every edit is shown to you.
"""

import base64
import json

import anthropic

from styles import SPEC_SCHEMA, PRESETS, normalize_spec

MODEL = "claude-opus-5-5"
FALLBACK_BETA = "server-side-fallback-2026-07-01"

ROLES = [
    "title", "subtitle", "front_matter", "abstract_heading", "abstract", "keywords",
    "heading_1", "heading_2", "heading_3", "body", "body_continued", "block_quote",
    "verse", "epigraph", "list_item", "caption", "notes_heading", "note_entry",
    "references_heading", "reference_entry",
]

_NULLABLE = {"type": ["string", "null"]}

ANALYSIS_SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["metadata", "blocks", "notes", "references", "changes_summary", "warnings"],
    "properties": {
        "metadata": {
            "type": "object",
            "additionalProperties": False,
            "required": ["title", "author", "affiliation", "course", "instructor", "date",
                         "running_head", "keywords"],
            "properties": {
                "title": _NULLABLE, "author": _NULLABLE, "affiliation": _NULLABLE,
                "course": _NULLABLE, "instructor": _NULLABLE, "date": _NULLABLE,
                "running_head": _NULLABLE,
                "keywords": {"type": "array", "items": {"type": "string"}},
            },
        },
        "blocks": {
            "type": "array",
            "items": {
                "type": "object",
                "additionalProperties": False,
                "required": ["id", "role", "edits"],
                "properties": {
                    "id": {"type": "integer"},
                    "role": {"type": "string", "enum": ROLES},
                    "edits": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "additionalProperties": False,
                            "required": ["find", "replace"],
                            "properties": {"find": {"type": "string"},
                                           "replace": {"type": "string"}},
                        },
                    },
                },
            },
        },
        "notes": {
            "type": "array",
            "items": {
                "type": "object",
                "additionalProperties": False,
                "required": ["id", "text"],
                "properties": {"id": {"type": "string"}, "text": {"type": "string"}},
            },
        },
        "references": {"type": "array", "items": {"type": "string"}},
        "changes_summary": {"type": "array", "items": {"type": "string"}},
        "warnings": {"type": "array", "items": {"type": "string"}},
    },
}

ANALYSIS_SYSTEM = """You are an expert academic copy-editor who prepares research manuscripts for \
submission. You know MLA, APA, Chicago, MHRA, Harvard, IEEE and journal house styles in detail.

You receive a manuscript as numbered paragraphs plus the target style's citation rules. A separate \
program will lay the document out (fonts, spacing, margins, headers, title page, indentation, \
reference-list layout). YOUR job is only:

1. ROLES - label every paragraph id with exactly one role:
   title, subtitle; front_matter (author name / instructor / course / date / affiliation lines - \
these are regenerated from metadata, so they are dropped); abstract_heading (dropped, regenerated); \
abstract; keywords (dropped, regenerated from metadata.keywords); heading_1..heading_3; body; \
body_continued (a paragraph that continues the same paragraph after a block quotation, so it \
gets no first-line indent); block_quote (set-off prose quotation); verse (set-off poetry/drama \
lines - keep line breaks); epigraph; list_item; caption; notes_heading + note_entry (manually \
typed endnotes - dropped, put their content in `notes`); references_heading + reference_entry \
(dropped, replaced by your `references` list).
   Use the hints (Word style names, indents) but judge from content. Return every id, in order.

2. CITATION EDITS - for each paragraph, list find/replace edits that convert in-text citations, \
quotation-mark conventions and block-quotation punctuation to the target style. Rules:
   - `find` must be an EXACT substring of that paragraph's text as given (including markup), long \
enough to be unique within the paragraph. Edits are applied in order.
   - Change ONLY citations, note markers, quotation marks required by the style, the placement of \
punctuation around citations, and (for headings) capitalisation the style requires. Never reword, \
correct, or "improve" the author's prose, spelling or argument. If unsure, leave it alone.
   - When a style moves a quotation into or out of block form, the role does that; remove or add \
the surrounding quotation marks with edits, and place the citation per the style.
   - Markup: <i>..</i> italic, <b>..</b> bold, \\n line break, [[FN:id]] footnote reference. Keep \
markup balanced. To create a new footnote, insert [[FN:newN]] (newN unique, e.g. new1, new2) in \
`replace` and add a note with that id. To turn a footnote into an in-text citation, replace its \
[[FN:id]] marker and omit that note from `notes`.

3. NOTES - return the full final text of every note that remains referenced, reformatted to the \
style (full first note, shortened later notes, etc.). Notes are numbered by the program in order \
of appearance; never type note numbers yourself.

4. REFERENCES - return the complete final reference list as an array of entries in the order the \
style requires (alphabetical, or citation order for numbered styles). Build it from the paper's \
existing list and from citations/notes. Use <i>..</i> for italics. Do NOT number entries. \
If a work is cited but missing from the list, add it from the information available.

5. NEVER INVENT bibliographic facts (publishers, years, pages, DOIs, places, first names). If an \
element the style needs is unknown, write a visible placeholder like [CHECK: publisher] in the \
entry or note, and add a warning. The author will fill these in.

6. METADATA - extract title, author, affiliation, course, instructor, date, a running head \
(short title, max 50 characters, uppercase) and keywords if present. Use null when absent.

7. changes_summary - short bullet sentences describing what you changed (e.g. "Converted 34 \
parenthetical citations to footnotes", "Changed double quotation marks to single"). warnings - \
anything the author must check: missing data, ambiguous citations, quotations whose length \
suggests a different block treatment, self-identifying content for anonymised review, etc."""


GUIDELINES_SYSTEM = """You read journal or departmental submission guidelines and convert them \
into a formatting specification for an automatic manuscript formatter.

Fill every field of the schema. Where the guidelines are silent, inherit from the house style \
they name (e.g. "follow MLA 9" or "Chicago notes"), using the reference presets supplied. If they \
name no style, choose the closest preset and say so.

`citation_instructions` is the most important field: write a complete, explicit, self-contained \
brief for another editor - in-text citation format, note format (first and subsequent), \
reference-list format with 3+ worked examples (book, chapter in edited book, journal article), \
quotation-mark conventions, block-quotation threshold, and any house rules (spelling, dates, \
numbers, capitalisation of titles). Use <i>..</i> to mark italics in examples. Include any \
journal-specific deviations from the base style verbatim."""


GUIDELINES_WRAPPER_SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["spec", "summary", "not_automatable"],
    "properties": {
        "spec": SPEC_SCHEMA,
        "summary": {"type": "array", "items": {"type": "string"}},
        "not_automatable": {"type": "array", "items": {"type": "string"}},
    },
}


class AIError(Exception):
    pass


def make_client(api_key=None):
    # With no key given, the SDK uses ANTHROPIC_API_KEY or an `ant auth login` profile.
    return anthropic.Anthropic(api_key=api_key) if api_key else anthropic.Anthropic()


def _stream(client, use_fallbacks, **kwargs):
    extra = {"betas": [FALLBACK_BETA], "fallbacks": "default"} if use_fallbacks else {}
    with client.beta.messages.stream(**kwargs, **extra) as stream:
        return stream.get_final_message()


def _call(client, system, content, schema, effort, max_tokens=64000):
    kwargs = dict(
        model=MODEL,
        max_tokens=max_tokens,
        thinking={"type": "adaptive"},
        output_config={"effort": effort, "format": {"type": "json_schema", "schema": schema}},
        system=system,
        messages=[{"role": "user", "content": content}],
    )
    try:
        try:
            # fallbacks: if Opus declines a request, the API re-runs it on a fallback model
            msg = _stream(client, True, **kwargs)
        except anthropic.BadRequestError as e:
            if "fallback" not in str(e.message).lower():
                raise
            msg = _stream(client, False, **kwargs)
    except anthropic.AuthenticationError:
        raise AIError("Claude rejected the credentials. Check your API key / `ant auth login`.")
    except anthropic.PermissionDeniedError as e:
        raise AIError(f"Permission denied by the API: {e.message}")
    except anthropic.RateLimitError:
        raise AIError("Rate limited by the API even after retries. Wait a minute and try again.")
    except anthropic.BadRequestError as e:
        raise AIError(f"The API rejected the request: {e.message}")
    except anthropic.APIStatusError as e:
        raise AIError(f"API error {e.status_code}: {e.message}")
    except anthropic.APIConnectionError:
        raise AIError("Could not reach the Claude API. Check your internet connection.")
    except TypeError as e:
        if "credentials" in str(e).lower() or "api_key" in str(e).lower():
            raise AIError("No Claude credentials found. Add an API key in the sidebar.")
        raise

    if msg.stop_reason == "refusal":
        raise AIError("Claude declined to process this document.")
    if msg.stop_reason == "max_tokens":
        raise AIError("The document is too long to process in one pass. Try splitting it.")
    texts = [b.text for b in msg.content if b.type == "text"]
    if not texts:
        raise AIError("Claude returned no result. Please try again.")
    try:
        return json.loads(texts[-1]), msg.usage
    except json.JSONDecodeError:
        raise AIError("Claude's reply could not be parsed. Please try again.")


def analyse_paper(client, doc, spec, anonymize=False):
    parts = []
    for p in doc["paragraphs"]:
        hint = f' hints="{p["hints"]}"' if p["hints"] else ""
        parts.append(f'<p id="{p["id"]}"{hint}>{p["text"]}</p>')
    notes = "\n".join(f'<note id="{k}">{v}</note>' for k, v in doc["notes"].items())

    layout_facts = (
        f"Target style: {spec.get('name')}\n"
        f"Notes system used by the layout: {spec['notes']['kind']}\n"
        f"Reference list title: {spec['references']['title']} "
        f"({'numbered in citation order' if spec['references']['numbered'] else 'unnumbered'})\n"
    )
    extra = ""
    if anonymize:
        extra = ("\nThis manuscript is for ANONYMOUS peer review: set metadata.author, "
                 "affiliation, instructor and course to null, and warn about any "
                 "self-identifying statements or self-citations in the text (do not edit them).")

    content = (
        f"<style_rules>\n{layout_facts}\n{spec['citation_instructions']}\n</style_rules>\n\n"
        f"<manuscript>\n" + "\n".join(parts) + "\n</manuscript>\n\n"
        f"<existing_footnotes>\n{notes or '(none)'}\n</existing_footnotes>\n"
        f"{extra}\n\nReturn the JSON result for every paragraph id 1-{len(doc['paragraphs'])}."
    )
    result, usage = _call(client, ANALYSIS_SYSTEM, content, ANALYSIS_SCHEMA,
                          effort="high", max_tokens=128000)
    return result, usage


def spec_from_guidelines(client, guidelines_text=None, pdf_bytes=None):
    presets = {k: {kk: vv for kk, vv in v.items() if kk not in ("description", "used_in")}
               for k, v in PRESETS.items()}
    content = []
    if pdf_bytes:
        content.append({
            "type": "document",
            "source": {"type": "base64", "media_type": "application/pdf",
                       "data": base64.standard_b64encode(pdf_bytes).decode("ascii")},
            "title": "Submission guidelines",
        })
    text = ""
    if guidelines_text:
        text += f"<guidelines>\n{guidelines_text}\n</guidelines>\n\n"
    text += ("<reference_presets>\n" + json.dumps(presets, indent=1) + "\n</reference_presets>\n\n"
             "Produce the spec. `summary`: the key rules you applied, as short bullets. "
             "`not_automatable`: requirements the author must handle themselves (word limits, "
             "cover letters, figure files, submission portals, etc.).")
    content.append({"type": "text", "text": text})
    result, _ = _call(client, GUIDELINES_SYSTEM, content, GUIDELINES_WRAPPER_SCHEMA,
                      effort="high", max_tokens=32000)
    spec = normalize_spec(result["spec"])
    spec["key"] = "custom"
    return spec, result["summary"], result["not_automatable"]
