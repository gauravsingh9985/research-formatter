"""Offline test: build a sample paper, run extraction + rendering with a mock analysis
for every preset, and check the resulting .docx files are well-formed."""
import io, sys, zipfile
sys.path.insert(0, ".")
from docx import Document
from docx.shared import Inches
from lxml import etree
import extract, render
from styles import PRESETS, normalize_spec

# ---- make a sample input paper (with italics + a real Word footnote) ----
d = Document()
spec0 = normalize_spec(PRESETS["mla9"])
for line in ["Asha Rao", "Prof. Menon", "ENG 501", "3 March 2026"]:
    d.add_paragraph(line)
d.add_paragraph("Memory and Exile in Beloved")
d.add_heading("Introduction", level=1)
p = d.add_paragraph("Morrison's ")
p.add_run("Beloved").italic = True
p.add_run(' insists that "freeing yourself was one thing" (Morrison 95).')
fn = render.Footnotes(d, spec0)
fn.add(p, "On rememory see also Rushdy 12.")
q = d.add_paragraph("A long quotation that the author typed as an indented block of prose, running well past four lines in the original. (Said 173)")
q.paragraph_format.left_indent = Inches(0.5)
d.add_paragraph("This continues the paragraph after the quotation.")
d.add_paragraph("Works Cited")
r = d.add_paragraph("Morrison, Toni. ")
r.add_run("Beloved").italic = True
r.add_run(". Knopf, 1987.")
d.add_table(rows=1, cols=1)
buf = io.BytesIO(); d.save(buf)

doc_in = extract.read_docx(buf.getvalue())
for p in doc_in["paragraphs"]:
    print(p["id"], repr(p["text"]), p["hints"])
print("notes:", doc_in["notes"], "warnings:", doc_in["warnings"])
assert "<i>Beloved</i>" in doc_in["paragraphs"][6]["text"]
assert "[[FN:1]]" in doc_in["paragraphs"][6]["text"]
assert doc_in["notes"] == {"1": "On rememory see also Rushdy 12."}

roles = {1:"front_matter",2:"front_matter",3:"front_matter",4:"front_matter",5:"title",
         6:"heading_1",7:"body",8:"block_quote",9:"body_continued",10:"references_heading",
         11:"reference_entry",12:"body"}
analysis = {
  "metadata": {"title":"Memory and Exile in Beloved","author":"Asha Rao","affiliation":None,
               "course":"ENG 501","instructor":"Prof. Menon","date":"3 March 2026",
               "running_head":"MEMORY AND EXILE","keywords":["Morrison","memory"]},
  "blocks": [{"id":i,"role":r,"edits":[]} for i,r in roles.items()],
  "notes": [{"id":"1","text":"See also Ashraf H. A. Rushdy, \"Daughters Signifyin(g) History,\" <i>American Literature</i> 64, no. 3 (1992): 12."},
            {"id":"new1","text":"Toni Morrison, <i>Beloved</i> (Alfred A. Knopf, 1987), 95."}],
  "references": ["Morrison, Toni. <i>Beloved</i>. Alfred A. Knopf, 1987.",
                 "Said, Edward W. \"Reflections on Exile.\" [CHECK: publisher], 2000."],
  "changes_summary": ["test"], "warnings": [],
}
analysis["blocks"][6]["edits"] = [{"find":" (Morrison 95).","replace":".[[FN:new1]]"},
                                  {"find":"NOT IN TEXT","replace":"x"}]
for key, spec in PRESETS.items():
    data, rep = render.build_docx(doc_in, analysis, normalize_spec(spec), {}, anonymize=False)
    z = zipfile.ZipFile(io.BytesIO(data))
    for name in z.namelist():
        if name.endswith(".xml"):
            etree.fromstring(z.read(name))      # well-formed?
    out = Document(io.BytesIO(data))
    texts = [p.text for p in out.paragraphs if p.text.strip()]
    has_fn = "word/footnotes.xml" in z.namelist() and b'w:id="2"' in z.read("word/footnotes.xml")
    ct = z.read("[Content_Types].xml").decode()
    assert spec["notes"]["kind"] != "footnotes" or ("footnotes+xml" in ct and has_fn), key
    assert len(rep["applied"]) == 1 and len(rep["failed"]) == 1
    open(f"tests/out_{key}.docx","wb").write(data)
    print(f"\n== {key}: notes={rep['note_count']} checks={rep['check_count']} ==")
    for t in texts: print("   ", t[:90])
print("\nALL OK")
