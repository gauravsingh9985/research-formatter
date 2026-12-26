"""Read an uploaded paper into a simple, lossless-enough representation.

Output:
    paragraphs: list of dicts {id, text, hints}
        text uses a tiny inline markup that survives the round trip through Claude:
            <i>..</i>  italics      <b>..</b>  bold      \\n  line break (verse)
            [[FN:k]]   footnote reference (note text is in `notes`)
    notes: dict {k: text}
    warnings: list of strings
"""

import io
import re

from docx import Document
from docx.opc.constants import RELATIONSHIP_TYPE as RT
from docx.oxml.ns import qn
from docx.text.paragraph import Paragraph


# --------------------------------------------------------------------------- #
# DOCX
# --------------------------------------------------------------------------- #

def _on(rpr, tag):
    """True if a w:b / w:i toggle is switched on in this run's properties."""
    if rpr is None:
        return False
    el = rpr.find(qn(tag))
    if el is None:
        return False
    return el.get(qn("w:val"), "true") not in ("false", "0", "off")


def _runs_to_markup(p_el, warnings, counter):
    """Walk the runs of a w:p (or a footnote's w:p) in order and emit markup."""
    pieces = []
    for r in p_el.iter(qn("w:r")):
        rpr = r.find(qn("w:rPr"))
        italic, bold = _on(rpr, "w:i"), _on(rpr, "w:b")
        buf = []
        for child in r:
            tag = child.tag
            if tag == qn("w:t"):
                buf.append(child.text or "")
            elif tag == qn("w:tab"):
                buf.append("\t")
            elif tag in (qn("w:br"), qn("w:cr")):
                if child.get(qn("w:type")) == "page":
                    continue
                buf.append("\n")
            elif tag == qn("w:footnoteReference"):
                if buf:
                    pieces.append((italic, bold, "".join(buf)))
                    buf = []
                pieces.append((False, False, f"[[FN:{child.get(qn('w:id'))}]]"))
            elif tag == qn("w:drawing") or tag == qn("w:pict"):
                counter["images"] += 1
                buf.append(f"[CHECK: image {counter['images']} from the original goes here]")
        if buf:
            pieces.append((italic, bold, "".join(buf)))

    # merge adjacent pieces with identical formatting, then wrap
    out = []
    for it, bd, txt in pieces:
        if out and out[-1][0] == it and out[-1][1] == bd and not txt.startswith("[[FN:"):
            out[-1] = (it, bd, out[-1][2] + txt)
        else:
            out.append((it, bd, txt))
    text = ""
    for it, bd, txt in out:
        if txt.startswith("[[FN:") or not txt.strip():
            text += txt
            continue
        lead = txt[: len(txt) - len(txt.lstrip())]
        trail = txt[len(txt.rstrip()):]
        core = txt.strip()
        if it:
            core = f"<i>{core}</i>"
        if bd:
            core = f"<b>{core}</b>"
        text += lead + core + trail
    return text


def _read_footnotes(doc, warnings, counter):
    notes = {}
    for rel in doc.part.rels.values():
        if rel.reltype == RT.FOOTNOTES:
            from lxml import etree
            root = etree.fromstring(rel.target_part.blob)
            for fn in root.findall(qn("w:footnote")):
                if fn.get(qn("w:type")) in ("separator", "continuationSeparator",
                                             "continuationNotice"):
                    continue
                paras = [_runs_to_markup(p, warnings, counter) for p in fn.findall(qn("w:p"))]
                notes[fn.get(qn("w:id"))] = " ".join(t.strip() for t in paras if t.strip())
    for rel in doc.part.rels.values():
        if rel.reltype == RT.ENDNOTES:
            warnings.append("The original uses Word endnotes; these were not read. "
                            "Convert them to footnotes in Word first, or check the notes manually.")
    return notes


def read_docx(data):
    doc = Document(io.BytesIO(data))
    warnings, counter = [], {"images": 0, "tables": 0}
    notes = _read_footnotes(doc, warnings, counter)
    paragraphs = []
    body = doc.element.body
    for child in body.iterchildren():
        if child.tag == qn("w:tbl"):
            counter["tables"] += 1
            paragraphs.append({
                "text": f"[CHECK: table {counter['tables']} from the original goes here]",
                "hints": "table placeholder"})
            continue
        if child.tag != qn("w:p"):
            continue
        text = _runs_to_markup(child, warnings, counter)
        if not text.strip():
            continue
        para = Paragraph(child, doc._body)
        hints = []
        try:
            style = para.style.name
            if style and style != "Normal":
                hints.append(f"style={style}")
        except Exception:
            pass
        pf = para.paragraph_format
        if pf.alignment is not None:
            hints.append(f"align={str(pf.alignment).split('.')[-1].split(' ')[0].lower()}")
        if pf.left_indent and pf.left_indent.inches > 0.2:
            hints.append(f"left_indent={pf.left_indent.inches:.2f}in")
        if child.find(f"{qn('w:pPr')}/{qn('w:numPr')}") is not None:
            hints.append("auto-numbered list")
        paragraphs.append({"text": text, "hints": " ".join(hints)})

    if counter["tables"]:
        warnings.append(f"{counter['tables']} table(s) were not carried over; placeholders mark "
                        "where to paste them back.")
    if counter["images"]:
        warnings.append(f"{counter['images']} image(s) were not carried over; placeholders mark "
                        "where to paste them back.")
    return _finish(paragraphs, notes, warnings)


# --------------------------------------------------------------------------- #
# Plain text / Markdown / PDF
# --------------------------------------------------------------------------- #

def _md_inline(text):
    text = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", text)
    text = re.sub(r"(?<![\w*])\*(?!\s)(.+?)(?<!\s)\*(?![\w*])", r"<i>\1</i>", text)
    text = re.sub(r"(?<![\w_])_(?!\s)(.+?)(?<!\s)_(?![\w_])", r"<i>\1</i>", text)
    return text


def read_text(data, markdown=False):
    raw = data.decode("utf-8", errors="replace").replace("\r\n", "\n")
    paragraphs = []
    for block in re.split(r"\n\s*\n", raw):
        block = block.strip("\n")
        if not block.strip():
            continue
        hints = ""
        if markdown:
            m = re.match(r"^(#{1,6})\s+(.*)", block)
            if m:
                hints = f"markdown heading level {len(m.group(1))}"
                block = m.group(2)
            elif block.startswith(">"):
                hints = "markdown blockquote"
                block = "\n".join(l.lstrip("> ") for l in block.splitlines())
            block = _md_inline(block)
        # single newlines inside a block: keep for verse-like short lines, else join
        lines = block.splitlines()
        if len(lines) > 1 and max(len(l) for l in lines) < 60:
            text = "\n".join(l.strip() for l in lines)
        else:
            text = " ".join(l.strip() for l in lines)
        paragraphs.append({"text": text, "hints": hints})
    warnings = []
    if not markdown:
        warnings.append("Plain-text input has no italics; titles of works will be italicised in "
                        "the reference list, but check italics in the body text.")
    return _finish(paragraphs, {}, warnings)


def read_pdf(data):
    from pypdf import PdfReader
    reader = PdfReader(io.BytesIO(data))
    text = "\n\n".join((page.extract_text() or "") for page in reader.pages)
    # PDFs hard-wrap lines; rebuild paragraphs from blank lines / sentence ends
    text = re.sub(r"-\n(?=[a-z])", "", text)          # de-hyphenate
    text = re.sub(r"(?<![.!?:\"'”’])\n(?!\n)", " ", text)  # join wrapped lines
    result = read_text(text.encode("utf-8"))
    result["warnings"] = [
        "PDF input loses italics, footnotes and some paragraph breaks. For best results upload "
        "the .docx version of your paper."]
    if not result["paragraphs"]:
        result["warnings"].append("No text could be read from this PDF (is it a scanned image?).")
    return result


def _finish(paragraphs, notes, warnings):
    for i, p in enumerate(paragraphs, start=1):
        p["id"] = i
    return {"paragraphs": paragraphs, "notes": notes, "warnings": warnings}


def read_any(filename, data):
    name = filename.lower()
    if name.endswith(".docx"):
        return read_docx(data)
    if name.endswith(".pdf"):
        return read_pdf(data)
    if name.endswith(".md") or name.endswith(".markdown"):
        return read_text(data, markdown=True)
    if name.endswith(".txt"):
        return read_text(data)
    raise ValueError("Unsupported file type. Please upload .docx, .pdf, .txt or .md")


def plain_text(filename, data):
    """Best-effort plain text of a guidelines file (for docx/txt/md)."""
    doc = read_any(filename, data)
    return "\n\n".join(re.sub(r"</?[ib]>", "", p["text"]) for p in doc["paragraphs"])
