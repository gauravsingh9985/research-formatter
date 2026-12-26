"""Deterministic layout: turn (original paragraphs + Claude's analysis + style spec) into .docx."""

import datetime
import io
import re

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK, WD_COLOR_INDEX, WD_TAB_ALIGNMENT
from docx.opc.constants import RELATIONSHIP_TYPE as RT
from docx.opc.packuri import PackURI
from docx.opc.part import XmlPart
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import nsdecls, qn
from docx.shared import Inches, Pt, RGBColor
from docx.text.paragraph import Paragraph

DROPPED_ROLES = {"front_matter", "abstract_heading", "keywords", "notes_heading",
                 "note_entry", "references_heading", "reference_entry"}
ALIGN = {"left": WD_ALIGN_PARAGRAPH.LEFT, "center": WD_ALIGN_PARAGRAPH.CENTER,
         "justify": WD_ALIGN_PARAGRAPH.JUSTIFY, "right": WD_ALIGN_PARAGRAPH.RIGHT}
TOKEN = re.compile(r"(</?i>|</?b>|\[\[FN:[^\]]+\]\]|\n|\[CHECK:[^\]]*\])")
FOOTNOTES_CT = "application/vnd.openxmlformats-officedocument.wordprocessingml.footnotes+xml"


# --------------------------------------------------------------------------- #
# Step 1: apply Claude's edits to the original text
# --------------------------------------------------------------------------- #

def apply_analysis(doc_in, analysis):
    by_id = {b["id"]: b for b in analysis.get("blocks", [])}
    blocks, applied, failed, removed = [], [], [], []
    for p in doc_in["paragraphs"]:
        b = by_id.get(p["id"])
        role = b["role"] if b else "body"
        text = p["text"]
        for e in (b["edits"] if b else []):
            f, r = e["find"], e["replace"]
            if f and f in text:
                text = text.replace(f, r, 1)
                applied.append({"paragraph": p["id"], "from": f, "to": r})
            else:
                failed.append({"paragraph": p["id"], "from": f, "to": r})
        if role in DROPPED_ROLES:
            removed.append({"paragraph": p["id"], "role": role, "text": p["text"]})
        blocks.append({"id": p["id"], "role": role, "text": text})

    warnings = []
    missing = [p["id"] for p in doc_in["paragraphs"] if p["id"] not in by_id]
    if missing:
        warnings.append(f"Claude did not classify paragraph(s) {missing}; they were kept as body text.")
    if failed:
        warnings.append(f"{len(failed)} suggested citation edit(s) could not be matched to the text "
                        "and were NOT applied - see the change log.")
    return blocks, applied, failed, removed, warnings


# --------------------------------------------------------------------------- #
# Footnotes (python-docx has no API for them, so we build the part ourselves)
# --------------------------------------------------------------------------- #

class Footnotes:
    def __init__(self, document, spec):
        self.spec = spec
        self.counter = 0
        part = None
        for rel in document.part.rels.values():
            if rel.reltype == RT.FOOTNOTES:
                part = rel.target_part
        if part is None:
            xml = (
                f'<w:footnotes {nsdecls("w")}>'
                '<w:footnote w:type="separator" w:id="-1"><w:p><w:pPr><w:spacing w:after="0" '
                'w:line="240" w:lineRule="auto"/></w:pPr><w:r><w:separator/></w:r></w:p></w:footnote>'
                '<w:footnote w:type="continuationSeparator" w:id="0"><w:p><w:pPr><w:spacing '
                'w:after="0" w:line="240" w:lineRule="auto"/></w:pPr><w:r><w:continuationSeparator/>'
                '</w:r></w:p></w:footnote></w:footnotes>'
            )
            part = XmlPart(PackURI("/word/footnotes.xml"), FOOTNOTES_CT, parse_xml(xml),
                           document.part.package)
            document.part.relate_to(part, RT.FOOTNOTES)
        self.root = part.element
        self.document = document

    def add(self, run_paragraph, note_text):
        """Insert a footnote reference into `run_paragraph` and the note body into footnotes.xml."""
        self.counter += 1
        nid = str(self.counter)
        # reference in the body text
        run = run_paragraph.add_run()
        _font(run, self.spec)
        rpr = run._r.get_or_add_rPr()
        va = OxmlElement("w:vertAlign")
        va.set(qn("w:val"), "superscript")
        rpr.append(va)
        ref = OxmlElement("w:footnoteReference")
        ref.set(qn("w:id"), nid)
        run._r.append(ref)
        # the note itself
        fn = OxmlElement("w:footnote")
        fn.set(qn("w:id"), nid)
        p_el = OxmlElement("w:p")
        fn.append(p_el)
        self.root.append(fn)
        para = Paragraph(p_el, self.document._body)
        nspec = self.spec["notes"]
        pf = para.paragraph_format
        pf.line_spacing = nspec["line_spacing"]
        pf.space_after = Pt(nspec["font_size"] * 0.5)
        pf.first_line_indent = Inches(0.25)
        mark = para.add_run()
        _font(mark, self.spec, size=nspec["font_size"])
        mrpr = mark._r.get_or_add_rPr()
        mva = OxmlElement("w:vertAlign")
        mva.set(qn("w:val"), "superscript")
        mrpr.append(mva)
        mark._r.append(OxmlElement("w:footnoteRef"))
        add_inline(para, " " + note_text, self.spec, size=nspec["font_size"])


# --------------------------------------------------------------------------- #
# Inline text rendering
# --------------------------------------------------------------------------- #

def _font(run, spec, size=None):
    run.font.name = spec["font"]
    run.font.size = Pt(size or spec["font_size"])
    rpr = run._r.get_or_add_rPr()
    rfonts = rpr.find(qn("w:rFonts"))
    if rfonts is None:
        rfonts = OxmlElement("w:rFonts")
        rpr.insert(0, rfonts)
    rfonts.set(qn("w:eastAsia"), spec["font"])


def add_inline(para, text, spec, size=None, note_hook=None, italic=False, bold=False):
    """Render our mini-markup into runs of `para`."""
    i_depth, b_depth = 0, 0
    for tok in TOKEN.split(text):
        if not tok:
            continue
        if tok == "<i>":
            i_depth += 1
        elif tok == "</i>":
            i_depth = max(0, i_depth - 1)
        elif tok == "<b>":
            b_depth += 1
        elif tok == "</b>":
            b_depth = max(0, b_depth - 1)
        elif tok == "\n":
            r = para.add_run()
            r.add_break()
        elif tok.startswith("[[FN:"):
            if note_hook:
                note_hook(para, tok[5:-2])
        elif tok.startswith("[CHECK:"):
            r = para.add_run(tok)
            _font(r, spec, size)
            r.font.highlight_color = WD_COLOR_INDEX.YELLOW
            r.bold = True
        else:
            r = para.add_run(tok)
            _font(r, spec, size)
            # italic inside an italic context flips back to roman (e.g. a novel title in an italic heading)
            ital = bool(i_depth) != bool(italic) if italic else bool(i_depth)
            r.italic = ital or None
            r.bold = (bool(b_depth) or bold) or None


def _strip(text):
    return re.sub(r"</?[ib]>|\[\[FN:[^\]]+\]\]", "", text).strip()


# --------------------------------------------------------------------------- #
# Document setup
# --------------------------------------------------------------------------- #

def _setup(document, spec):
    sec = document.sections[0]
    if spec["page_size"] == "a4":
        sec.page_width, sec.page_height = Inches(8.27), Inches(11.69)
    else:
        sec.page_width, sec.page_height = Inches(8.5), Inches(11)
    m = Inches(spec["margins_in"])
    sec.left_margin = sec.right_margin = sec.top_margin = sec.bottom_margin = m
    sec.header_distance = sec.footer_distance = Inches(0.5)

    normal = document.styles["Normal"]
    normal.font.name = spec["font"]
    normal.font.size = Pt(spec["font_size"])
    rpr = normal.element.get_or_add_rPr()
    rfonts = rpr.find(qn("w:rFonts"))
    if rfonts is None:
        rfonts = OxmlElement("w:rFonts")
        rpr.insert(0, rfonts)
    for attr in ("w:ascii", "w:hAnsi", "w:eastAsia", "w:cs"):
        rfonts.set(qn(attr), spec["font"])
    for attr in ("w:asciiTheme", "w:hAnsiTheme", "w:eastAsiaTheme", "w:cstheme"):
        if rfonts.get(qn(attr)) is not None:
            del rfonts.attrib[qn(attr)]
    pf = normal.paragraph_format
    pf.line_spacing = spec["line_spacing"]
    pf.space_before = Pt(0)
    pf.space_after = Pt(spec["space_after_pt"])
    pf.widow_control = True

    for lvl, h in enumerate(spec["headings"], start=1):
        st = document.styles[f"Heading {lvl}"]
        st.font.name = spec["font"]
        st.font.size = Pt(spec["font_size"])
        st.font.color.rgb = RGBColor(0, 0, 0)
        st.font.bold = h["bold"]
        st.font.italic = h["italic"]
        srpr = st.element.get_or_add_rPr()
        sf = srpr.find(qn("w:rFonts"))
        if sf is not None:
            for attr in list(sf.attrib):
                del sf.attrib[attr]
            for attr in ("w:ascii", "w:hAnsi", "w:eastAsia", "w:cs"):
                sf.set(qn(attr), spec["font"])
        spf = st.paragraph_format
        spf.alignment = ALIGN[h["align"]]
        spf.space_before = Pt(0)
        spf.space_after = Pt(spec["space_after_pt"])
        spf.line_spacing = spec["line_spacing"]
        spf.keep_with_next = True
        spf.first_line_indent = Inches(0)


def _page_field(run):
    for kind, text in (("begin", None), (None, "PAGE"), ("end", None)):
        if kind:
            el = OxmlElement("w:fldChar")
            el.set(qn("w:fldCharType"), kind)
        else:
            el = OxmlElement("w:instrText")
            el.set(qn("xml:space"), "preserve")
            el.text = text
        run._r.append(el)


def _surname(author):
    if not author:
        return ""
    first = re.split(r",| and | & |;", author)[0].strip()
    return first.split()[-1] if first.split() else ""


def _header(document, spec, meta):
    pn = spec["page_number"]
    sec = document.sections[0]
    if pn["position"] == "none":
        return
    sec.different_first_page_header_footer = bool(pn["skip_first_page"])
    container = sec.header if pn["position"] == "header_right" else sec.footer
    para = container.paragraphs[0]
    para.paragraph_format.space_after = Pt(0)
    para.paragraph_format.line_spacing = 1.0
    text_width = sec.page_width - sec.left_margin - sec.right_margin

    if pn["position"] == "footer_center":
        para.alignment = WD_ALIGN_PARAGRAPH.CENTER
    elif pn["prefix"] == "running_head" and meta.get("running_head"):
        para.alignment = WD_ALIGN_PARAGRAPH.LEFT
        para.paragraph_format.tab_stops.add_tab_stop(text_width, WD_TAB_ALIGNMENT.RIGHT)
        r = para.add_run(meta["running_head"].upper()[:50] + "\t")
        _font(r, spec)
    else:
        para.alignment = WD_ALIGN_PARAGRAPH.RIGHT
        if pn["prefix"] == "author_surname" and _surname(meta.get("author")):
            r = para.add_run(_surname(meta["author"]) + " ")
            _font(r, spec)
    r = para.add_run()
    _font(r, spec)
    _page_field(r)


# --------------------------------------------------------------------------- #
# Main builder
# --------------------------------------------------------------------------- #

def _today(spec):
    d = datetime.date.today()
    if spec.get("key") in ("mla9", "mhra", "harvard"):
        return f"{d.day} {d.strftime('%B %Y')}"
    return f"{d.strftime('%B')} {d.day}, {d.year}"


def build_docx(doc_in, analysis, spec, user_meta=None, anonymize=False):
    blocks, applied, failed, removed, warnings = apply_analysis(doc_in, analysis)
    warnings = list(doc_in.get("warnings", [])) + warnings + list(analysis.get("warnings", []))

    meta = dict(analysis.get("metadata") or {})
    for k, v in (user_meta or {}).items():
        if v and str(v).strip():
            meta[k] = v.strip()
    if anonymize:
        for k in ("author", "affiliation", "instructor", "course"):
            meta[k] = None
    if not meta.get("running_head") and meta.get("title"):
        meta["running_head"] = _strip(meta["title"]).upper()[:50]
    if not meta.get("date"):
        meta["date"] = _today(spec)

    notes_text = {n["id"]: n["text"] for n in analysis.get("notes", [])}
    for k, v in doc_in["notes"].items():          # original notes Claude forgot to return
        notes_text.setdefault(k, v)
    used_notes = set()
    endnotes = []

    document = Document()
    _setup(document, spec)
    _header(document, spec, meta)
    footnotes = Footnotes(document, spec) if spec["notes"]["kind"] == "footnotes" else None

    def note_hook(para, note_id):
        used_notes.add(note_id)
        text = notes_text.get(note_id)
        if text is None:
            text = "[CHECK: note text missing]"
            warnings.append(f"A note marker ({note_id}) had no note text.")
        if footnotes is not None:
            footnotes.add(para, text)
        else:   # endnotes (or a style without notes that still has content notes)
            endnotes.append(text)
            r = para.add_run(str(len(endnotes)))
            _font(r, spec)
            r.font.superscript = True

    def para(align="left", indent=None, line=None, space_after=None, left=None, right=None,
             space_before=None, keep_next=False):
        p = document.add_paragraph()
        f = p.paragraph_format
        f.alignment = ALIGN[align]
        f.first_line_indent = Inches(spec["first_line_indent_in"] if indent is None else indent)
        if line is not None:
            f.line_spacing = line
        if space_after is not None:
            f.space_after = Pt(space_after)
        if space_before is not None:
            f.space_before = Pt(space_before)
        if left is not None:
            f.left_indent = Inches(left)
        if right is not None:
            f.right_indent = Inches(right)
        if keep_next:
            f.keep_with_next = True
        return p

    def page_break():
        document.add_paragraph().add_run().add_break(WD_BREAK.PAGE)

    # ---- separate front matter from body --------------------------------- #
    title_blocks = [b for b in blocks if b["role"] in ("title", "subtitle")]
    abstract_blocks = [b for b in blocks if b["role"] == "abstract"]
    body_blocks = [b for b in blocks
                   if b["role"] not in DROPPED_ROLES | {"title", "subtitle", "abstract"}]
    if not title_blocks and meta.get("title"):
        title_blocks = [{"role": "title", "text": meta["title"]}]

    def write_title(space_before=0):
        t = spec["title"]
        for n, b in enumerate(title_blocks):
            p = para(t["align"], indent=0, space_before=space_before if n == 0 else None,
                     keep_next=True)
            add_inline(p, b["text"], spec, note_hook=note_hook, bold=t["bold"], italic=t["italic"])

    order = (("author", "instructor", "course") if spec["first_page_block"]   # MLA order
             else ("author", "affiliation", "course", "instructor"))
    info_lines = [meta.get(k) for k in order]
    info_lines = [x for x in info_lines if x] + [meta["date"]]

    # ---- title page / first-page block ------------------------------------ #
    if spec["title_page"]:
        apa_like = spec["page_number"]["prefix"] == "running_head"
        write_title(space_before=72 if apa_like else 200)
        for n, line in enumerate(info_lines):
            p = para("center", indent=0,
                     space_before=(spec["font_size"] * spec["line_spacing"] if apa_like else 180)
                     if n == 0 else None)
            add_inline(p, line, spec)
        page_break()
    elif spec["first_page_block"]:
        for line in info_lines:
            p = para("left", indent=0)
            add_inline(p, line, spec)
        write_title()
    else:
        write_title()
        if meta.get("author"):
            p = para("center", indent=0)
            add_inline(p, meta["author"], spec)

    # ---- abstract ---------------------------------------------------------- #
    if abstract_blocks:
        own = spec["abstract"]["own_page"]
        label = spec["abstract"]["label"] or "Abstract"
        if own:
            p = para("center", indent=0, keep_next=True)
            add_inline(p, label, spec, bold=True)
            for b in abstract_blocks:
                add_inline(para(indent=0), b["text"], spec, note_hook=note_hook)
        else:
            for n, b in enumerate(abstract_blocks):
                p = para("justify" if spec["alignment"] == "justify" else "left", indent=0,
                         left=0.5, right=0.5)
                if n == 0:
                    add_inline(p, label + ": ", spec, bold=True)
                add_inline(p, b["text"], spec, note_hook=note_hook)
        if meta.get("keywords"):
            p = para(indent=0.5 if own else 0, left=None if own else 0.5)
            add_inline(p, "Keywords: ", spec, italic=True)
            add_inline(p, ", ".join(meta["keywords"]), spec)
        if own:
            page_break()
    if spec["title_page"] and spec["repeat_title_on_first_page"]:
        write_title()

    # ---- body -------------------------------------------------------------- #
    bq = spec["block_quote"]
    body_align = "justify" if spec["alignment"] == "justify" else "left"
    for b in body_blocks:
        role, text = b["role"], b["text"]
        if role.startswith("heading_"):
            lvl = int(role[-1])
            p = document.add_paragraph(style=f"Heading {lvl}")
            add_inline(p, text, spec, note_hook=note_hook)
        elif role in ("block_quote", "verse", "epigraph"):
            p = para(body_align if role == "block_quote" else "left", indent=0,
                     line=bq["line_spacing"], left=bq["left_indent_in"],
                     right=bq["right_indent_in"] or None,
                     space_after=(spec["font_size"] if bq["line_spacing"] < 1.5 else None))
            add_inline(p, text, spec, note_hook=note_hook)
        elif role == "body_continued":
            add_inline(para(body_align, indent=0), text, spec, note_hook=note_hook)
        elif role == "list_item":
            p = para("left", indent=-0.25, left=0.5)
            add_inline(p, text, spec, note_hook=note_hook)
        elif role == "caption":
            add_inline(para("left", indent=0), text, spec, note_hook=note_hook)
        else:
            add_inline(para(body_align), text, spec, note_hook=note_hook)

    # ---- endnotes ---------------------------------------------------------- #
    if endnotes:
        page_break()
        add_inline(para("center", indent=0, keep_next=True), "Notes", spec)
        for n, text in enumerate(endnotes, start=1):
            p = para("left", line=spec["notes"]["line_spacing"]
                     if spec["notes"]["kind"] == "endnotes" else None,
                     space_after=spec["font_size"] * 0.5)
            add_inline(p, f"{n}. " + text, spec)

    unused = [k for k in notes_text if k not in used_notes and k in
              {n["id"] for n in analysis.get("notes", [])}]
    if unused:
        warnings.append(f"{len(unused)} note(s) returned by Claude were not referenced in the text "
                        "and were left out.")

    # ---- references -------------------------------------------------------- #
    refs = list(analysis.get("references") or [])
    if not refs:
        refs = [b["text"] for b in blocks if b["role"] == "reference_entry"]
    if refs:
        r = spec["references"]
        if r["new_page"]:
            page_break()
        p = para(r["align"], indent=0, keep_next=True,
                 space_before=None if r["new_page"] else spec["font_size"])
        add_inline(p, r["title"], spec, bold=r["bold"])
        gap = spec["font_size"] * r["line_spacing"] if r["blank_line_between"] else None
        for n, entry in enumerate(refs, start=1):
            if r["numbered"]:
                p = para("left", indent=-0.4, left=0.4, line=r["line_spacing"], space_after=gap)
                p.paragraph_format.tab_stops.add_tab_stop(Inches(0.4))
                add_inline(p, f"[{n}]\t" + re.sub(r"^\s*\[\d+\]\s*", "", entry), spec)
            elif r["hanging_indent"]:
                p = para("left", indent=-0.5, left=0.5, line=r["line_spacing"], space_after=gap)
                add_inline(p, entry, spec)
            else:
                p = para("left", indent=0, line=r["line_spacing"], space_after=gap)
                add_inline(p, entry, spec)

    out = io.BytesIO()
    document.save(out)
    full_text = "\n".join(b["text"] for b in blocks) + "\n".join(refs) + "\n".join(notes_text.values())
    report = {
        "applied": applied,
        "failed": failed,
        "removed": removed,
        "warnings": warnings,
        "references": refs,
        "note_count": (footnotes.counter if footnotes else len(endnotes)),
        "check_count": len(re.findall(r"\[CHECK:", full_text)),
        "metadata": meta,
    }
    return out.getvalue(), report
