"""Research Paper Formatter - upload a paper, choose a style, download a submission-ready .docx.

Run with:   ./run.sh      (or: .venv/bin/streamlit run app.py)
"""

import json
import os
import re

import streamlit as st

import ai
import extract
import render
from styles import PRESETS, normalize_spec

st.set_page_config(page_title="Research Paper Formatter", page_icon="📄", layout="centered")
ss = st.session_state

# --------------------------------------------------------------------------- #
# Sidebar: connection
# --------------------------------------------------------------------------- #
with st.sidebar:
    st.header("Connection to Claude")
    key = st.text_input("Anthropic API key", type="password",
                        help="Leave empty if you set ANTHROPIC_API_KEY or ran `ant auth login`. "
                             "The key stays in this browser session only.")
    if key or os.environ.get("ANTHROPIC_API_KEY"):
        st.success("API key provided")
    else:
        st.info("No key entered: the app will try your `ant auth login` sign-in.")
    st.caption("Your paper is sent to Anthropic's API for processing. "
               "A typical 8,000-word article costs roughly $0.30-$1 to format.")
    st.divider()
    st.caption("Claude only labels paragraphs and converts citations; your prose is copied "
               "from your original file. Every change is listed for you to review.")


def client():
    return ai.make_client(key or None)


st.title("📄 Research Paper Formatter")
st.write("Upload your paper, pick a style (or upload a journal's guidelines), and download a "
         "formatted Word document ready for submission.")

# --------------------------------------------------------------------------- #
# 1. Upload
# --------------------------------------------------------------------------- #
st.subheader("1 · Upload your paper")
up = st.file_uploader("Your manuscript (.docx recommended; .pdf, .txt, .md also work)",
                      type=["docx", "pdf", "txt", "md"])
if up is not None:
    sig = (up.name, up.size)
    if ss.get("paper_sig") != sig:
        try:
            ss.paper = extract.read_any(up.name, up.getvalue())
            ss.paper_sig = sig
            ss.paper_name = up.name
            ss.pop("result", None)
        except Exception as e:  # noqa: BLE001
            st.error(f"Could not read this file: {e}")
            ss.pop("paper", None)
    if "paper" in ss:
        words = sum(len(re.sub(r"<[^>]+>", "", p["text"]).split()) for p in ss.paper["paragraphs"])
        st.caption(f"Read {len(ss.paper['paragraphs'])} paragraphs, ~{words:,} words, "
                   f"{len(ss.paper['notes'])} footnotes.")
        for w in ss.paper["warnings"]:
            st.warning(w)

# --------------------------------------------------------------------------- #
# 2. Style
# --------------------------------------------------------------------------- #
st.subheader("2 · Choose a formatting style")
CUSTOM = "custom"
options = list(PRESETS) + [CUSTOM]


def label(k):
    if k == CUSTOM:
        return "📎 Custom - use a journal's own submission guidelines"
    return PRESETS[k]["name"]


choice = st.radio("Style", options, format_func=label, label_visibility="collapsed")

spec = None
if choice != CUSTOM:
    s = PRESETS[choice]
    st.caption(f"**Common in:** {s['used_in']}  \n{s['description']}")
    spec = normalize_spec(s)
else:
    st.write("Upload the journal's author guidelines (PDF, Word, text) and/or paste them below. "
             "Claude will turn them into a formatting specification you can review.")
    g_file = st.file_uploader("Guidelines file", type=["pdf", "docx", "txt", "md"], key="gfile")
    g_text = st.text_area("…or paste the guidelines text", height=150)
    if st.button("Read these guidelines", disabled=not (g_file or g_text.strip())):
        with st.spinner("Reading the guidelines…"):
            try:
                pdf = g_file.getvalue() if g_file and g_file.name.lower().endswith(".pdf") else None
                text = g_text
                if g_file and not pdf:
                    text = extract.plain_text(g_file.name, g_file.getvalue()) + "\n\n" + g_text
                ss.custom_spec, ss.custom_summary, ss.custom_manual = ai.spec_from_guidelines(
                    client(), text.strip() or None, pdf)
                ss.pop("result", None)
            except ai.AIError as e:
                st.error(str(e))
    if "custom_spec" in ss:
        st.success(f"Guidelines understood: **{ss.custom_spec.get('name', 'Custom style')}**")
        with st.expander("What the tool will apply", expanded=True):
            for line in ss.custom_summary:
                st.markdown(f"- {line}")
        if ss.custom_manual:
            with st.expander("Things you'll need to handle yourself"):
                for line in ss.custom_manual:
                    st.markdown(f"- {line}")
        with st.expander("Citation rules Claude extracted (editable)"):
            ss.custom_spec["citation_instructions"] = st.text_area(
                "Citation rules", ss.custom_spec["citation_instructions"], height=300,
                label_visibility="collapsed")
        spec = ss.custom_spec

# --------------------------------------------------------------------------- #
# 3. Details and fine-tuning
# --------------------------------------------------------------------------- #
st.subheader("3 · Details (optional)")
st.caption("Anything left blank is taken from your paper where possible.")
c1, c2 = st.columns(2)
user_meta = {
    "author": c1.text_input("Your name"),
    "affiliation": c2.text_input("Institution / affiliation"),
    "course": c1.text_input("Course (for class papers)"),
    "instructor": c2.text_input("Instructor"),
    "date": c1.text_input("Date"),
    "running_head": c2.text_input("Running head (short title)"),
}
anonymize = st.checkbox("Prepare for anonymous peer review (remove my name and affiliation)")

if spec is not None:
    with st.expander("Fine-tune layout"):
        spec = json.loads(json.dumps(spec))  # copy so edits don't leak into presets
        a, b, c = st.columns(3)
        spec["font"] = a.text_input("Font", spec["font"])
        spec["font_size"] = b.number_input("Font size", 8.0, 16.0, float(spec["font_size"]), 0.5)
        spacing = {1.0: "Single", 1.5: "1.5 lines", 2.0: "Double"}
        spec["line_spacing"] = c.selectbox(
            "Line spacing", list(spacing), format_func=spacing.get,
            index=list(spacing).index(spec["line_spacing"]) if spec["line_spacing"] in spacing else 2)
        spec["page_size"] = a.selectbox("Paper size", ["letter", "a4"],
                                        index=0 if spec["page_size"] == "letter" else 1,
                                        format_func=lambda x: "US Letter" if x == "letter" else "A4")
        spec["margins_in"] = b.number_input("Margins (inches)", 0.5, 2.0,
                                            float(spec["margins_in"]), 0.25)
        kinds = ["footnotes", "endnotes", "none"]
        spec["notes"]["kind"] = c.selectbox(
            "Notes", kinds, index=kinds.index(spec["notes"]["kind"]),
            help="'none' = citations go in the text; content notes become endnotes.")
        spec["references"]["title"] = a.text_input("Reference list title",
                                                   spec["references"]["title"])

# --------------------------------------------------------------------------- #
# 4. Format
# --------------------------------------------------------------------------- #
st.subheader("4 · Format")
ready = "paper" in ss and spec is not None
if st.button("✨ Format my paper", type="primary", disabled=not ready):
    with st.status("Formatting… (a long paper can take a few minutes)", expanded=True) as status:
        try:
            st.write("Claude is reading the paper and converting citations…")
            analysis, usage = ai.analyse_paper(client(), ss.paper, spec, anonymize)
            st.write("Laying out the document…")
            data, report = render.build_docx(ss.paper, analysis, spec, user_meta, anonymize)
            ss.result = {"data": data, "report": report, "analysis": analysis,
                         "style": spec.get("name", "Custom")}
            status.update(label="Done!", state="complete")
        except ai.AIError as e:
            status.update(label="Something went wrong", state="error")
            st.error(str(e))
elif not ready:
    st.caption("Upload a paper and choose a style first.")

# --------------------------------------------------------------------------- #
# Results
# --------------------------------------------------------------------------- #
if "result" in ss:
    res, rep = ss.result, ss.result["report"]
    base = os.path.splitext(ss.get("paper_name", "paper"))[0]
    slug = re.sub(r"[^A-Za-z0-9]+", "_", res["style"]).strip("_")
    st.download_button("⬇️ Download formatted paper (.docx)", res["data"],
                       file_name=f"{base}_{slug}.docx", type="primary",
                       mime="application/vnd.openxmlformats-officedocument."
                            "wordprocessingml.document")

    m1, m2, m3 = st.columns(3)
    m1.metric("Citation edits", len(rep["applied"]))
    m2.metric("Notes", rep["note_count"])
    m3.metric("Items to check", rep["check_count"],
              help="Highlighted in yellow as [CHECK: …] in the document.")

    if rep["check_count"]:
        st.info("Search the document for **[CHECK:** - these yellow placeholders mark missing "
                "information (e.g. a publisher or page number) that the tool would not guess.")
    if rep["warnings"]:
        with st.expander(f"⚠️ Please review ({len(rep['warnings'])})", expanded=True):
            for w in rep["warnings"]:
                st.markdown(f"- {w}")
    with st.expander("Summary of changes"):
        for line in res["analysis"].get("changes_summary", []):
            st.markdown(f"- {line}")
    with st.expander(f"Every citation edit ({len(rep['applied'])})"):
        for e in rep["applied"]:
            st.markdown(f"**¶{e['paragraph']}**  `{e['from']}` → `{e['to']}`")
        if rep["failed"]:
            st.markdown("**Not applied (text not found):**")
            for e in rep["failed"]:
                st.markdown(f"¶{e['paragraph']}  `{e['from']}` → `{e['to']}`")
    with st.expander(f"Reference list ({len(rep['references'])} entries)"):
        for r in rep["references"]:
            st.markdown("- " + r.replace("<i>", "*").replace("</i>", "*"))
    if rep["removed"]:
        with st.expander("Lines moved or regenerated (title-page info, old reference list…)"):
            for r in rep["removed"]:
                st.markdown(f"¶{r['paragraph']} *({r['role']})*: {r['text'][:200]}")
    st.caption("Tip: open the file in Word, check the yellow [CHECK] items, then use "
               "File → Save As → PDF if the journal wants a PDF.")
