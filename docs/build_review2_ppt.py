"""Generate the Review 2 presentation, matching the PDF report's visual identity."""

import os
from pptx import Presentation
from pptx.util import Inches, Pt, Emu
from pptx.dml.color import RGBColor
from pptx.enum.text import PP_ALIGN, MSO_ANCHOR
from pptx.enum.shapes import MSO_SHAPE

# --- palette, lifted from the report stylesheet -----------------------------
INK      = RGBColor(0x0B, 0x3B, 0x52)   # dark teal, headers and title ground
ACCENT   = RGBColor(0x0E, 0x74, 0x90)   # cyan rule
BODY     = RGBColor(0x16, 0x20, 0x2E)
MUTED    = RGBColor(0x64, 0x74, 0x8B)
LIGHT    = RGBColor(0xF7, 0xFA, 0xFC)
BORDER   = RGBColor(0xE2, 0xE8, 0xEE)
WHITE    = RGBColor(0xFF, 0xFF, 0xFF)
GREEN    = RGBColor(0x05, 0x96, 0x69)
GREENBG  = RGBColor(0xEE, 0xFA, 0xF3)
AMBER    = RGBColor(0xB4, 0x53, 0x09)
BLUEBG   = RGBColor(0xEE, 0xF7, 0xFB)
PALE     = RGBColor(0xD7, 0xEE, 0xF7)

FONT = "Segoe UI"
MONO = "Consolas"

W, H = Inches(13.333), Inches(7.5)
prs = Presentation()
prs.slide_width, prs.slide_height = W, H

SLIDE_NO = [0]


def blank():
    return prs.slides.add_slide(prs.slide_layouts[6])


def rect(slide, x, y, w, h, fill=None, line=None, shape=MSO_SHAPE.RECTANGLE, line_w=1):
    s = slide.shapes.add_shape(shape, x, y, w, h)
    if fill is None:
        s.fill.background()
    else:
        s.fill.solid()
        s.fill.fore_color.rgb = fill
    if line is None:
        s.line.fill.background()
    else:
        s.line.color.rgb = line
        s.line.width = Pt(line_w)
    s.shadow.inherit = False
    return s


def text(slide, x, y, w, h, runs, size=14, color=BODY, bold=False, align=PP_ALIGN.LEFT,
         font=FONT, spacing=1.0, anchor=MSO_ANCHOR.TOP):
    """runs: a string, or a list of (text, {overrides}) tuples, or list of paragraphs."""
    tb = slide.shapes.add_textbox(x, y, w, h)
    tf = tb.text_frame
    tf.word_wrap = True
    tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
    tf.vertical_anchor = anchor

    paras = runs if isinstance(runs, list) else [runs]
    for i, p in enumerate(paras):
        para = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        para.alignment = align
        para.line_spacing = spacing
        if isinstance(p, tuple):
            body, ov = p
            para.space_before = Pt(ov.get("before", 0))
            para.space_after = Pt(ov.get("after", 4))
            r = para.add_run()
            r.text = body
            r.font.size = Pt(ov.get("size", size))
            r.font.bold = ov.get("bold", bold)
            r.font.color.rgb = ov.get("color", color)
            r.font.name = ov.get("font", font)
        else:
            para.space_after = Pt(4)
            r = para.add_run()
            r.text = p
            r.font.size = Pt(size)
            r.font.bold = bold
            r.font.color.rgb = color
            r.font.name = font
    return tb


def header(slide, title, kicker=None):
    """Standard content-slide chrome: teal bar, title, accent rule, footer."""
    SLIDE_NO[0] += 1
    rect(slide, 0, 0, W, Inches(0.10), fill=INK)
    top = Inches(0.42)
    if kicker:
        text(slide, Inches(0.62), top, Inches(11), Inches(0.24), kicker,
             size=10.5, color=ACCENT, bold=True)
        top = Inches(0.70)
    text(slide, Inches(0.62), top, Inches(12.1), Inches(0.5), title, size=27, color=INK, bold=True)
    rect(slide, Inches(0.62), Inches(1.30), Inches(1.5), Pt(3), fill=ACCENT)
    # footer
    text(slide, Inches(0.62), Inches(7.02), Inches(8), Inches(0.25),
         "Cybercrime Triage AI  ·  Project Review II", size=9, color=MUTED)
    text(slide, Inches(11.4), Inches(7.02), Inches(1.3), Inches(0.25),
         str(SLIDE_NO[0]), size=9, color=MUTED, align=PP_ALIGN.RIGHT)
    return Inches(1.62)   # content top


def bullets(slide, items, x=Inches(0.62), y=Inches(1.7), w=Inches(12.1),
            size=14.5, gap=13, color=BODY, dot=ACCENT):
    """items: list of str, or (head, detail) tuples."""
    cy = y
    for it in items:
        rect(slide, x + Inches(0.03), cy + Inches(0.10), Inches(0.09), Inches(0.09),
             fill=dot, shape=MSO_SHAPE.OVAL)
        if isinstance(it, tuple):
            head, detail = it
            tb = text(slide, x + Inches(0.30), cy, w - Inches(0.30), Inches(0.3),
                      [(head, {"bold": True, "size": size, "color": INK, "after": 1}),
                       (detail, {"size": size - 1.5, "color": color, "after": 0})])
            cy += Inches(0.30) + Inches(0.019) * (gap + len(detail) // 105 * 15)
        else:
            text(slide, x + Inches(0.30), cy, w - Inches(0.30), Inches(0.3), it,
                 size=size, color=color)
            cy += Inches(0.019) * (gap + len(it) // 110 * 14)
    return cy


def table(slide, headers, rows, x=Inches(0.62), y=Inches(1.7), w=Inches(12.1),
          col_w=None, row_h=Inches(0.36), head_h=Inches(0.36), size=11.5, head_size=11):
    n_r, n_c = len(rows) + 1, len(headers)
    shape = slide.shapes.add_table(n_r, n_c, x, y, w, head_h + row_h * len(rows))
    tbl = shape.table
    if col_w:
        total = sum(col_w)
        for i, cw in enumerate(col_w):
            tbl.columns[i].width = Emu(int(w * cw / total))
    tbl.rows[0].height = head_h
    for i in range(1, n_r):
        tbl.rows[i].height = row_h

    for c, htxt in enumerate(headers):
        cell = tbl.cell(0, c)
        cell.text = ""
        cell.fill.solid(); cell.fill.fore_color.rgb = INK
        cell.margin_left = cell.margin_right = Inches(0.09)
        cell.vertical_anchor = MSO_ANCHOR.MIDDLE
        p = cell.text_frame.paragraphs[0]
        r = p.add_run(); r.text = htxt
        r.font.size = Pt(head_size); r.font.bold = True
        r.font.color.rgb = WHITE; r.font.name = FONT

    for ri, row in enumerate(rows, start=1):
        for ci, val in enumerate(row):
            cell = tbl.cell(ri, ci)
            cell.text = ""
            cell.fill.solid()
            cell.fill.fore_color.rgb = WHITE if ri % 2 else LIGHT
            cell.margin_left = cell.margin_right = Inches(0.09)
            cell.margin_top = cell.margin_bottom = Inches(0.04)
            cell.vertical_anchor = MSO_ANCHOR.MIDDLE
            p = cell.text_frame.paragraphs[0]
            bold = val.startswith("**")
            r = p.add_run(); r.text = val.replace("**", "")
            r.font.size = Pt(size); r.font.bold = bold
            r.font.color.rgb = INK if bold else BODY
            r.font.name = FONT
    return shape


def callout(slide, x, y, w, h, head, body_txt, bg=GREENBG, bar=GREEN):
    rect(slide, x, y, w, h, fill=bg)
    rect(slide, x, y, Pt(3.5), h, fill=bar)
    text(slide, x + Inches(0.22), y + Inches(0.15), w - Inches(0.44), h - Inches(0.3),
         [(head, {"bold": True, "size": 14.5, "color": bar, "after": 3}),
          (body_txt, {"size": 13, "color": BODY, "after": 0})])


def chip(slide, x, y, label, fill, fg, w=None, size=10.5):
    w = w or Inches(0.05 * len(label) + 0.30)
    rect(slide, x, y, w, Inches(0.27), fill=fill, shape=MSO_SHAPE.ROUNDED_RECTANGLE)
    text(slide, x, y + Inches(0.035), w, Inches(0.22), label, size=size,
         color=fg, bold=True, align=PP_ALIGN.CENTER)
    return w


# ===========================================================================
# 1 — TITLE
# ===========================================================================
s = blank()
rect(s, 0, 0, W, H, fill=INK)
rect(s, 0, 0, W, Inches(0.14), fill=ACCENT)
chip_w = Inches(2.5)
rect(s, Inches(0.9), Inches(1.35), chip_w, Inches(0.36), fill=ACCENT,
     shape=MSO_SHAPE.ROUNDED_RECTANGLE)
text(s, Inches(0.9), Inches(1.42), chip_w, Inches(0.3), "PROJECT REVIEW — II",
     size=13, color=WHITE, bold=True, align=PP_ALIGN.CENTER)

text(s, Inches(0.9), Inches(2.05), Inches(11.5), Inches(1.1),
     "Cybercrime Triage AI", size=52, color=WHITE, bold=True)
text(s, Inches(0.9), Inches(3.22), Inches(10.6), Inches(0.9),
     "An Agentic RAG System for Automated Cybercrime Complaint Triage\nwith Source-Attributed Remediation",
     size=19, color=PALE, spacing=1.25)
rect(s, Inches(0.9), Inches(4.35), Inches(1.6), Pt(3), fill=ACCENT)

text(s, Inches(0.9), Inches(4.72), Inches(6.2), Inches(1.6),
     [("Submitted by", {"size": 11, "color": ACCENT, "bold": True, "after": 3}),
      ("[Student Name] — [USN]", {"size": 14, "color": WHITE, "after": 2}),
      ("[Name 2 — USN] · [Name 3 — USN]", {"size": 13, "color": PALE, "after": 0})])

text(s, Inches(7.6), Inches(4.72), Inches(4.9), Inches(1.6),
     [("Guide", {"size": 11, "color": ACCENT, "bold": True, "after": 3}),
      ("[Guide Name], [Designation]", {"size": 14, "color": WHITE, "after": 2}),
      ("Dept. of [Department]", {"size": 13, "color": PALE, "after": 0})])

text(s, Inches(0.9), Inches(6.55), Inches(11.5), Inches(0.4),
     "[College / University Name]     ·     Academic Year [2026–27]     ·     24 August 2026",
     size=12, color=MUTED)
SLIDE_NO[0] += 1

# ===========================================================================
# 2 — CONTENTS
# ===========================================================================
s = blank(); top = header(s, "Contents")
left = ["1.  Problem Statement & Motivation", "2.  Objectives",
        "3.  Literature Survey & Research Gap", "4.  Existing vs. Proposed System",
        "5.  System Architecture", "6.  Module Description"]
right = ["7.  Implementation & Technology Stack", "8.  Results & Analysis",
         "9.  Objective Fulfilment", "10. Conclusion",
         "11. Future Enhancement", "12. References"]
for i, item in enumerate(left):
    y = top + Inches(0.55) + Inches(0.62) * i
    rect(s, Inches(0.62), y, Inches(5.6), Inches(0.5), fill=LIGHT)
    rect(s, Inches(0.62), y, Pt(3), Inches(0.5), fill=ACCENT)
    text(s, Inches(0.95), y + Inches(0.13), Inches(5.1), Inches(0.3), item, size=15, color=INK)
for i, item in enumerate(right):
    y = top + Inches(0.55) + Inches(0.62) * i
    rect(s, Inches(6.9), y, Inches(5.8), Inches(0.5), fill=LIGHT)
    rect(s, Inches(6.9), y, Pt(3), Inches(0.5), fill=ACCENT)
    text(s, Inches(7.23), y + Inches(0.13), Inches(5.3), Inches(0.3), item, size=15, color=INK)

# ===========================================================================
# 3 — PROBLEM STATEMENT
# ===========================================================================
s = blank(); top = header(s, "Problem Statement", "SECTION 1")
callout(s, Inches(0.62), top, Inches(12.1), Inches(1.55), "The core problem",
        "Automated advisory tools generate cybercrime remediation guidance using language models. "
        "That guidance is unattributed, unverifiable, often drawn from foreign legal frameworks, and "
        "susceptible to hallucination — a fabricated helpline number or invented statutory deadline is "
        "actively harmful to a victim under time pressure.", bg=BLUEBG, bar=ACCENT)
bullets(s, [
    ("The recovery window is narrow",
     "RBI's customer-protection framework gives zero liability only if the bank is notified in writing within three working days. Reporting to 1930 inside the 'golden hour' lets a hold reach the beneficiary bank before withdrawal."),
    ("Victims do not know the rules exist",
     "A complainant does not know that a UPI dispute must additionally escalate through NPCI, or that uninstalling a remote-access app before rebooting preserves the account."),
    ("One report cannot serve two audiences",
     "A distressed complainant needs a short ordered action list. An investigator needs the money trail, statutory obligations and adversary technique context."),
], y=top + Inches(1.85), size=15)

# ===========================================================================
# 4 — MOTIVATION
# ===========================================================================
s = blank(); top = header(s, "Motivation", "SECTION 1")
cards = [
    ("Attribution is not\noptional",
     "A step invoking an RBI liability provision is only actionable if the victim can cite the circular to their bank. Generated text cannot be cited."),
    ("Classification ≠\nprescription",
     "Models reliably recognise KYC-pretext vishing. They do not reliably recall the exact obligations that attach to it. Use the model only where it is strong."),
    ("Two audiences,\ntwo outputs",
     "Presenting either audience with the other's material degrades both. Role separation must be enforced, not suggested."),
]
for i, (h, b) in enumerate(cards):
    x = Inches(0.62) + Inches(4.09) * i
    rect(s, x, top + Inches(0.3), Inches(3.85), Inches(3.5), fill=LIGHT)
    rect(s, x, top + Inches(0.3), Inches(3.85), Pt(4), fill=ACCENT)
    text(s, x + Inches(0.3), top + Inches(0.62), Inches(3.3), Inches(0.4),
         f"0{i+1}", size=30, color=ACCENT, bold=True)
    text(s, x + Inches(0.3), top + Inches(1.28), Inches(3.3), Inches(0.8),
         h, size=17, color=INK, bold=True, spacing=1.1)
    text(s, x + Inches(0.3), top + Inches(2.28), Inches(3.3), Inches(1.3),
         b, size=12.5, color=BODY, spacing=1.2)

# ===========================================================================
# 5 — OBJECTIVES
# ===========================================================================
s = blank(); top = header(s, "Objectives", "SECTION 2")
table(s, ["", "Objective", "Description"], [
    ["**O1", "**Multimodal intake", "Accept typed narrative and/or evidence screenshot; fuse into one clean incident description with interface noise removed"],
    ["**O2", "**Threat classification", "Classify by specific fraud type and delivery method; map to the applicable Indian regulatory framing"],
    ["**O3", "**Source-attributed remediation", "Every actionable step resolved from a published corpus, carrying its issuing authority and a verifiable citation"],
    ["**O4", "**Dual-track output", "Produce a victim mitigation plan and an analyst investigation playbook from one complaint"],
    ["**O5", "**Hallucination mitigation", "Detect and correct interface-artifact attribution, wrong legal domain and foreign jurisdiction references"],
    ["**O6", "**Computational efficiency", "Avoid invoking retrieval and generation for non-incidents; bound the cost of every request"],
    ["**O7", "**Role-separated interface", "Two dashboards showing only role-appropriate material, with a complainant query channel"],
], y=top + Inches(0.25), col_w=[6, 28, 66], row_h=Inches(0.62), size=12.5)

# ===========================================================================
# 6 — LITERATURE SURVEY
# ===========================================================================
s = blank(); top = header(s, "Literature Survey", "SECTION 3")
table(s, ["Work", "Year", "Contribution", "Relevance"], [
    ["**Lewis et al. — RAG", "2020", "Conditioning generation on retrieved documents to reduce hallucination", "Base retrieve-then-generate pattern (Nodes C, E)"],
    ["**Gao et al. — RAG Survey", "2023", "Naive / advanced / modular RAG taxonomy; retrieval quality as dominant failure", "Motivates modular multi-node design over a linear chain"],
    ["**Asai et al. — Self-RAG", "2024", "Reflection tokens for self-assessment and correction of output", "Basis for the critic stage (Node F), implemented without fine-tuning"],
    ["**Yan et al. — CRAG", "2024", "Lightweight retrieval evaluator triggering corrective action", "Basis for the grader (Node D) and low-confidence fallback"],
    ["**Yao et al. — ReAct", "2023", "Interleaved reasoning and acting; agentic control loop", "Modelling the pipeline as a state machine with conditional edges"],
    ["**Nussbaum et al. — Nomic Embed", "2024", "Open reproducible long-context text embedder", "Indexing and evaluation-time label normalisation"],
    ["**Es et al. — RAGAS", "2024", "Reference-free RAG evaluation framework", "Informs evaluation design; gold labels remove the need for an LLM judge"],
], y=top + Inches(0.25), col_w=[20, 7, 38, 35], row_h=Inches(0.58), size=11.5, head_size=11)

# ===========================================================================
# 7 — RESEARCH GAP
# ===========================================================================
s = blank()
rect(s, 0, 0, W, H, fill=INK)
rect(s, 0, 0, W, Inches(0.14), fill=ACCENT)
SLIDE_NO[0] += 1
text(s, Inches(1.1), Inches(1.5), Inches(11), Inches(0.4), "RESEARCH GAP",
     size=13, color=ACCENT, bold=True)
text(s, Inches(1.1), Inches(2.05), Inches(11.2), Inches(2.3),
     "Existing RAG research improves the factual accuracy of generated text.",
     size=30, color=WHITE, bold=True, spacing=1.15)
text(s, Inches(1.1), Inches(3.15), Inches(11.2), Inches(2.6),
     "In a legal-adjacent advisory domain, accuracy is necessary but not sufficient — guidance must also be "
     "attributable, because the reader's next action is to present it to a bank or a police station.",
     size=18, color=PALE, spacing=1.35)
rect(s, Inches(1.1), Inches(4.55), Inches(1.6), Pt(3), fill=ACCENT)
text(s, Inches(1.1), Inches(4.95), Inches(11.2), Inches(1.4),
     "No surveyed approach removes generation from the advisory path entirely while retaining a "
     "language model for classification.  This project addresses that gap by decoupling the two responsibilities.",
     size=17, color=WHITE, spacing=1.3)

# ===========================================================================
# 8 — EXISTING VS PROPOSED
# ===========================================================================
s = blank(); top = header(s, "Existing System vs. Proposed System", "SECTION 4")
table(s, ["Criterion", "Conventional linear RAG", "Proposed agentic system"], [
    ["**Remediation advice", "Generated by the model", "**Resolved from a published corpus"],
    ["**Citation per step", "None, or post-hoc", "**Authority + instrument + URL on every step"],
    ["**Screenshot support", "Not handled", "OCR with dedicated interface-noise sanitisation"],
    ["**Irrelevant retrieval", "Passed to the model regardless", "Filtered by a relevance and negation grader"],
    ["**Output verification", "None", "Model critic plus deterministic jurisdiction check"],
    ["**Non-incident inputs", "Full pipeline executes", "Short-circuited at router — 1 call instead of 6"],
    ["**Audience separation", "Single undifferentiated output", "Two role-separated tracks from one complaint"],
    ["**On model failure", "Request fails", "**Sourced steps still delivered in full"],
], y=top + Inches(0.25), col_w=[24, 36, 40], row_h=Inches(0.52), size=12.5)

# ===========================================================================
# 9 — SYSTEM ARCHITECTURE (pipeline)
# ===========================================================================
s = blank(); top = header(s, "System Architecture — Agentic Pipeline", "SECTION 5")

def node(x, y, w, h, tag, name, sub, fill=WHITE, line=ACCENT, tagcol=ACCENT):
    rect(s, x, y, w, h, fill=fill, line=line, shape=MSO_SHAPE.ROUNDED_RECTANGLE, line_w=1.25)
    text(s, x, y + Inches(0.09), w, Inches(0.22), tag, size=11, color=tagcol,
         bold=True, align=PP_ALIGN.CENTER)
    text(s, x, y + Inches(0.33), w, Inches(0.26), name, size=12.5, color=INK,
         bold=True, align=PP_ALIGN.CENTER)
    text(s, x, y + Inches(0.60), w, Inches(0.24), sub, size=9.5, color=MUTED,
         align=PP_ALIGN.CENTER)

def arrow(x, y, w=Inches(0.34)):
    a = rect(s, x, y, w, Inches(0.16), fill=ACCENT, shape=MSO_SHAPE.RIGHT_ARROW)
    return a

NW, NH = Inches(1.72), Inches(0.95)
y1 = top + Inches(0.30)
node(Inches(0.62), y1, NW, NH, "NODE A", "Sanitise", "strip UI noise")
arrow(Inches(2.44), y1 + Inches(0.40))
node(Inches(2.88), y1, NW, NH, "NODE B", "Route", "incident?")

# greeting branch
rect(s, Inches(5.15), y1 + Inches(0.40), Inches(0.34), Inches(0.16), fill=MUTED,
     shape=MSO_SHAPE.RIGHT_ARROW)
rect(s, Inches(5.6), y1, Inches(1.9), NH, fill=LIGHT, line=MUTED,
     shape=MSO_SHAPE.ROUNDED_RECTANGLE, line_w=1.25)
text(s, Inches(5.6), y1 + Inches(0.09), Inches(1.9), Inches(0.22), "NOT AN INCIDENT",
     size=9.5, color=MUTED, bold=True, align=PP_ALIGN.CENTER)
text(s, Inches(5.6), y1 + Inches(0.33), Inches(1.9), Inches(0.26), "Greeting", size=12.5,
     color=INK, bold=True, align=PP_ALIGN.CENTER)
text(s, Inches(5.6), y1 + Inches(0.60), Inches(1.9), Inches(0.24), "1 LLM call → END",
     size=9.5, color=MUTED, align=PP_ALIGN.CENTER)

y2 = y1 + Inches(1.55)
node(Inches(0.62), y2, NW, NH, "NODE C", "Retrieve", "top-4 cases")
arrow(Inches(2.44), y2 + Inches(0.40))
node(Inches(2.88), y2, NW, NH, "NODE D", "Grade", "drop contradictions")
arrow(Inches(4.70), y2 + Inches(0.40))
node(Inches(5.14), y2, NW, NH, "NODE E", "Classify", "4 fields")
arrow(Inches(6.96), y2 + Inches(0.40))
node(Inches(7.40), y2, NW, NH, "NODE F", "Critique", "4 checks")
arrow(Inches(9.22), y2 + Inches(0.40))
node(Inches(9.66), y2, Inches(2.0), NH, "NODE G", "Ground Playbook", "sourced steps · no LLM",
     fill=GREENBG, line=GREEN, tagcol=GREEN)

# revision loop label
rect(s, Inches(5.14), y2 + Inches(1.06), Inches(4.08), Pt(2), fill=AMBER)
text(s, Inches(5.14), y2 + Inches(1.13), Inches(4.08), Inches(0.24),
     "↑  one revision if any check fails", size=10.5, color=AMBER, bold=True,
     align=PP_ALIGN.CENTER)

callout(s, Inches(0.62), Inches(5.55), Inches(12.1), Inches(0.95), "Implemented as a LangGraph state machine",
        "A single state dictionary traverses every node; each returns partial updates. Conditional edges after "
        "Nodes B and F enable the greeting short-circuit and the bounded revision loop — neither expressible in a linear chain.",
        bg=BLUEBG, bar=ACCENT)

# ===========================================================================
# 10 — THREE-TIER ARCHITECTURE
# ===========================================================================
s = blank(); top = header(s, "Three-Tier Architecture", "SECTION 5")
tiers = [
    ("PRESENTATION TIER", "React 18  ·  Vite  ·  Tailwind CSS v4  ·  React Router",
     "Two role-separated dashboards · complaint intake with screenshot upload · provenance-badged step rendering · complainant query channel", ACCENT),
    ("APPLICATION TIER", "FastAPI  ·  LangGraph  ·  LangChain  ·  Ollama (Llama 3.2)",
     "Request validation and upload limits · OCR in a worker thread · the seven-node triage graph · response schema enforcement", INK),
    ("DATA TIER", "ChromaDB (SQLite)  ·  Playbook JSON corpora  ·  EasyOCR",
     "Vector index of 300,999 complaint records · 45 curated remediation steps across three corpora · optical character recognition", GREEN),
]
for i, (name, tech, desc, col) in enumerate(tiers):
    y = top + Inches(0.35) + Inches(1.55) * i
    rect(s, Inches(0.62), y, Inches(12.1), Inches(1.32), fill=LIGHT)
    rect(s, Inches(0.62), y, Pt(5), Inches(1.32), fill=col)
    text(s, Inches(1.0), y + Inches(0.16), Inches(3.2), Inches(0.3), name,
         size=13, color=col, bold=True)
    text(s, Inches(1.0), y + Inches(0.52), Inches(5.4), Inches(0.3), tech,
         size=13.5, color=INK, bold=True, font=MONO)
    text(s, Inches(6.7), y + Inches(0.28), Inches(5.8), Inches(0.85), desc,
         size=12, color=BODY, spacing=1.25)

# ===========================================================================
# 11 — CORE DESIGN PRINCIPLE
# ===========================================================================
s = blank()
rect(s, 0, 0, W, H, fill=INK)
rect(s, 0, 0, W, Inches(0.14), fill=GREEN)
SLIDE_NO[0] += 1
text(s, Inches(1.1), Inches(1.45), Inches(11), Inches(0.4), "CORE DESIGN PRINCIPLE",
     size=13, color=GREEN, bold=True)
text(s, Inches(1.1), Inches(2.0), Inches(11.2), Inches(1.6),
     "The language model classifies.\nIt never prescribes.", size=42, color=WHITE,
     bold=True, spacing=1.15)
rect(s, Inches(1.1), Inches(4.0), Inches(1.6), Pt(3), fill=GREEN)
text(s, Inches(1.1), Inches(4.42), Inches(5.3), Inches(2.0),
     [("Conventional RAG chatbot", {"size": 13, "color": MUTED, "bold": True, "after": 6}),
      ("The model writes the answer.\nCitations are decoration.", {"size": 16, "color": PALE, "after": 0})],
     spacing=1.3)
rect(s, Inches(6.9), Inches(4.35), Pt(2), Inches(1.5), fill=MUTED)
text(s, Inches(7.35), Inches(4.42), Inches(5.0), Inches(2.0),
     [("This system", {"size": 13, "color": GREEN, "bold": True, "after": 6}),
      ("The citations are the answer.\nThe model only names the problem.", {"size": 16, "color": WHITE, "after": 0})],
     spacing=1.3)

# ===========================================================================
# 12 — MODULES A–D
# ===========================================================================
s = blank(); top = header(s, "Module Description — Nodes A to D", "SECTION 6")
mods = [
    ("A", "OCR Sanitiser", "fast · temp 0",
     "Fuses typed complaint with OCR text into one clean incident paragraph. Strips carrier name, clock, battery % and navigation chrome — a model cannot distinguish interface artifacts from content and may blame the telecom operator. Negations preserved exactly. LLM call skipped entirely when no screenshot is supplied."),
    ("B", "Router", "fast · structured",
     "Decides whether the input is a real incident or a greeting. Non-incidents terminate immediately, bypassing retrieval, generation, critique and grounding. On exception it defaults to full analysis, so a transient failure never dismisses a genuine complaint."),
    ("C", "Retriever", "embedding only",
     "Semantic similarity search over the pre-built ChromaDB index using nomic-embed-text. Attached read-only at start-up; a validation check fails loudly if the collection is empty, since a misconfigured name otherwise returns zero results silently."),
    ("D", "Document Grader", "fast · structured",
     "Grades all retrieved documents in one call. Discards any that assert something the complainant negated, conflict with the stated timeline, or are topically unrelated. On failure it retains all documents rather than losing context."),
]
for i, (letter, name, cfg, desc) in enumerate(mods):
    y = top + Inches(0.28) + Inches(1.23) * i
    rect(s, Inches(0.62), y, Inches(12.1), Inches(1.05), fill=LIGHT)
    rect(s, Inches(0.62), y, Inches(0.62), Inches(1.05), fill=ACCENT)
    text(s, Inches(0.62), y + Inches(0.28), Inches(0.62), Inches(0.5), letter,
         size=26, color=WHITE, bold=True, align=PP_ALIGN.CENTER)
    text(s, Inches(1.44), y + Inches(0.13), Inches(3.0), Inches(0.3), name,
         size=14.5, color=INK, bold=True)
    text(s, Inches(1.44), y + Inches(0.44), Inches(3.0), Inches(0.26), cfg,
         size=10.5, color=MUTED, font=MONO)
    text(s, Inches(4.55), y + Inches(0.14), Inches(8.0), Inches(0.8), desc,
         size=11.5, color=BODY, spacing=1.2)

# ===========================================================================
# 13 — MODULE E
# ===========================================================================
s = blank(); top = header(s, "Module E — Triage Analyst", "SECTION 6 · THE ONLY HEAVY CALL")
text(s, Inches(0.62), top + Inches(0.18), Inches(12.1), Inches(0.35),
     "Produces exactly four fields — and nothing else.", size=16, color=BODY)
table(s, ["Field", "Description"], [
    ["**threat_classification", "Specific fraud type and delivery method. Vague labels are explicitly rejected: the target form is \"Phishing / KYC OTP fraud (vishing)\", not \"Financial Fraud\""],
    ["**legal_category", "Applicable Indian regulatory or statutory framing"],
    ["**confidence", "High / medium / low, reflecting how well retrieved context supports the classification"],
    ["**reasoning", "Two to three sentences grounding the classification in the incident and retrieved cases"],
], y=top + Inches(0.68), col_w=[26, 74], row_h=Inches(0.56), size=12.5)
callout(s, Inches(0.62), Inches(5.05), Inches(12.1), Inches(1.0),
        "Note the deliberate omission: this schema contains no remediation steps",
        "This is the mechanism by which Objective O3 is guaranteed rather than encouraged. Because the model is never "
        "asked for actions, it cannot invent a helpline number, a statutory deadline, or a liability protection that does not exist.")
text(s, Inches(0.62), Inches(6.25), Inches(12.1), Inches(0.6),
     "Fallbacks:  no surviving documents → confidence forced to 'low' in code  ·  model call fails → classification "
     "degrades to \"Undetermined\" while Module G still delivers the full sourced action plan.",
     size=12, color=MUTED, spacing=1.25)

# ===========================================================================
# 14 — MODULE F
# ===========================================================================
s = blank(); top = header(s, "Module F — Hallucination Critic", "SECTION 6")
text(s, Inches(0.62), top + Inches(0.12), Inches(12.1), Inches(0.35),
     "A second model reviews the classification against four narrow binary criteria — "
     "narrow questions yield more reliable answers from a compact model.", size=14, color=BODY, spacing=1.2)
checks = [
    ("Interface-noise attribution", "Does it tell the victim to contact or blame a telecom operator, device maker or app store?"),
    ("Foreign jurisdiction", "Does it name an agency or statute outside the Indian framework?"),
    ("Incorrect legal domain", "Does it cite unrelated criminal law instead of consumer-banking regulation?"),
    ("Contradiction", "Does it conflict with the incident's negations or timeline?"),
]
for i, (h, d) in enumerate(checks):
    x = Inches(0.62) + Inches(3.07) * i
    rect(s, x, top + Inches(0.85), Inches(2.85), Inches(1.75), fill=LIGHT)
    rect(s, x, top + Inches(0.85), Inches(2.85), Pt(3.5), fill=ACCENT)
    text(s, x + Inches(0.22), top + Inches(1.08), Inches(2.4), Inches(0.24),
         f"CHECK {i+1}", size=10, color=ACCENT, bold=True)
    text(s, x + Inches(0.22), top + Inches(1.38), Inches(2.45), Inches(0.5),
         h, size=13, color=INK, bold=True, spacing=1.1)
    text(s, x + Inches(0.22), top + Inches(1.95), Inches(2.45), Inches(0.7),
         d, size=10.5, color=BODY, spacing=1.2)

callout(s, Inches(0.62), Inches(5.05), Inches(12.1), Inches(1.0),
        "Deterministic reinforcement",
        "After the model critic, a word-boundary regular expression independently scans for foreign agency references. "
        "Where a rule can be expressed exactly, it is implemented in code rather than delegated to inference — a regex is "
        "auditable and behaves identically on every request.", bg=BLUEBG, bar=ACCENT)
text(s, Inches(0.62), Inches(6.25), Inches(12.1), Inches(0.4),
     "Revision budget: one.  Either outcome proceeds to Module G, so a twice-failed report still ships with complete sourced guidance.",
     size=12, color=MUTED)

# ===========================================================================
# 15 — MODULE G
# ===========================================================================
s = blank(); top = header(s, "Module G — Playbook Grounding", "SECTION 6 · ZERO LLM CALLS")
text(s, Inches(0.62), top + Inches(0.12), Inches(12.1), Inches(0.35),
     "Realises Objectives O3 and O4. Contains no inference calls whatsoever — therefore incapable of hallucination, and free to run.",
     size=14, color=BODY, spacing=1.2)
steps_g = [
    ("1  Tag inference", "15 compiled regexes map incident vocabulary onto corpus tags — recognising that \"PhonePe\", \"Paytm\", \"VPA\" and \"UTR\" all indicate a UPI case. A generic tag is always added so baseline actions can never be filtered out."),
    ("2  Hard filter", "An entry sharing no tag with the incident is discarded, so a card-fraud case can never surface SIM-swap guidance."),
    ("3  Anchor reservation", "Three entries flagged 'always' receive reserved slots before ranking: call 1930, file on NCRP, notify the bank within three working days. With a 7-step cap, these must not be allowed to fall off the list."),
    ("4  Specificity ranking", "Remaining slots go to entries sharing the most non-generic tags; ties broken by curator priority. The final list is re-sorted by priority — selection by relevance, presentation by order of action."),
]
cy = top + Inches(0.78)
for h, d in steps_g:
    rect(s, Inches(0.62), cy, Inches(12.1), Inches(1.02), fill=LIGHT)
    rect(s, Inches(0.62), cy, Pt(3.5), Inches(1.02), fill=GREEN)
    text(s, Inches(0.95), cy + Inches(0.14), Inches(2.7), Inches(0.3), h,
         size=13.5, color=GREEN, bold=True)
    text(s, Inches(3.8), cy + Inches(0.14), Inches(8.7), Inches(0.8), d,
         size=11.5, color=BODY, spacing=1.2)
    cy += Inches(1.16)

# ===========================================================================
# 16 — SOURCED CORPUS
# ===========================================================================
s = blank(); top = header(s, "The Sourced Remediation Corpus", "SECTION 6 · 45 STEPS")
table(s, ["Steps", "Authority", "Instruments used"], [
    ["**11", "**Reserve Bank of India", "Customer Protection circular DBR.No.Leg.BC.78/09.07.005/2017-18 · digital lending guidelines · Integrated Ombudsman Scheme"],
    ["**7", "**I4C, Ministry of Home Affairs", "1930 National Cyber Crime Helpline · National Cyber Crime Reporting Portal · CFCFRMS money-trail rails"],
    ["**5", "**CERT-In, MeitY", "Directions under Section 70B(6) of the IT Act 2000 — incident reporting and log retention"],
    ["**2", "**NPCI", "UPI dispute redressal mechanism · switch-log and UTR/RRN extraction"],
    ["**2", "**Dept. of Telecommunications", "Sanchar Saathi — SIM-swap correlation, IMEI tracing, connection blocking"],
    ["**1", "**SEBI", "Investor grievance channels for investment and trading fraud"],
    ["**1", "**Ministry of Law and Justice", "Bharatiya Sakshya Adhiniyam 2023 — admissibility of electronic evidence"],
    ["**16", "**MITRE ATT&CK", "Enterprise mitigations — fraud and social-engineering slice, appended to the investigator track"],
], y=top + Inches(0.25), col_w=[8, 26, 66], row_h=Inches(0.55), size=11.5)
text(s, Inches(0.62), Inches(6.5), Inches(12.1), Inches(0.4),
     "Every step carries four provenance fields:  authority  ·  source instrument  ·  resolvable URL  ·  stable reference ID",
     size=12.5, color=ACCENT, bold=True)

# ===========================================================================
# 17 — TECHNOLOGY STACK
# ===========================================================================
s = blank(); top = header(s, "Technology Stack & Justification", "SECTION 7")
table(s, ["Layer", "Technology", "Justification"], [
    ["**API framework", "FastAPI", "Async support, automatic Pydantic schema validation, generated OpenAPI docs"],
    ["**Orchestration", "LangGraph", "Explicit state-machine semantics with conditional edges — required for the greeting short-circuit and revision loop"],
    ["**Language model", "Ollama · Llama 3.2", "Runs locally. No API key, no per-request cost, and no complaint data leaves the machine"],
    ["**Embeddings", "nomic-embed-text", "Open and reproducible; serves both indexing and evaluation-time label normalisation"],
    ["**Vector store", "ChromaDB (SQLite)", "File-backed persistence with no separate database server"],
    ["**OCR", "EasyOCR", "Operates offline on screenshot-quality images without external service dependencies"],
    ["**Frontend", "React 18 · Vite · Tailwind", "Component reuse across the two dashboards; fast development builds"],
], y=top + Inches(0.25), col_w=[18, 22, 60], row_h=Inches(0.52), size=12)
text(s, Inches(0.62), Inches(6.28), Inches(12.1), Inches(0.5),
     "Two model handles:   fast_llm  (temp 0.0, 256 tokens) for routing, grading and critique   ·   "
     "gen_llm  (temp 0.2, 384 tokens) for classification.   Every call is bound to a Pydantic schema — no string parsing.",
     size=11.5, color=MUTED, spacing=1.25)

# ===========================================================================
# 18 — IMPLEMENTATION: DUAL DASHBOARDS
# ===========================================================================
s = blank(); top = header(s, "Implementation — Role-Separated Dashboards", "SECTION 7")
rect(s, Inches(0.62), top + Inches(0.2), Inches(5.9), Inches(2.1), fill=LIGHT)
rect(s, Inches(0.62), top + Inches(0.2), Inches(5.9), Pt(4), fill=ACCENT)
text(s, Inches(0.92), top + Inches(0.42), Inches(5.3), Inches(0.3), "/    COMPLAINANT",
     size=13, color=ACCENT, bold=True, font=MONO)
text(s, Inches(0.92), top + Inches(0.80), Inches(5.3), Inches(1.4),
     "Complaint intake with drag-and-drop screenshot upload · the consumer mitigation track with authority "
     "badges and source links · per-step query channel · personal case history.",
     size=12, color=BODY, spacing=1.25)

rect(s, Inches(6.82), top + Inches(0.2), Inches(5.9), Inches(2.1), fill=LIGHT)
rect(s, Inches(6.82), top + Inches(0.2), Inches(5.9), Pt(4), fill=INK)
text(s, Inches(7.12), top + Inches(0.42), Inches(5.3), Inches(0.3), "/cyber    CYBERCRIME CELL",
     size=13, color=INK, bold=True, font=MONO)
text(s, Inches(7.12), top + Inches(0.80), Inches(5.3), Inches(1.4),
     "Case queue with pending-query indicators · full investigative outlook: classification, legal framing, reasoning, "
     "confidence, routing, tags · consumer track as issued · SOC playbook with MITRE context · query inbox with reply.",
     size=12, color=BODY, spacing=1.25)

callout(s, Inches(0.62), Inches(4.55), Inches(12.1), Inches(1.0), "Verified query round-trip",
        "A question raised against step IN-CONS-003 appeared in the cybercrime cell queue with the relevant guidance quoted "
        "above it; the cell's reply returned to the complainant's thread beneath that same step. Role separation was confirmed "
        "programmatically — no investigative content appears in the complainant view.")
text(s, Inches(0.62), Inches(5.78), Inches(12.1), Inches(0.5),
     "Investigative material is never rendered on the complainant route: a victim acting inside the golden hour should be "
     "reading seven ordered actions, not an analyst's case file.", size=12.5, color=MUTED, spacing=1.25)

# ===========================================================================
# 19 — RESULTS: SOURCE ATTRIBUTION (headline)
# ===========================================================================
s = blank(); top = header(s, "Results — Source Attribution", "SECTION 8 · PRIMARY OBJECTIVE")
big = [("1,624", "remediation steps\nemitted across 135 runs", INK),
       ("100 %", "resolved from the\nsourced corpus", GREEN),
       ("0", "authored by the\nlanguage model", GREEN)]
for i, (num, lab, col) in enumerate(big):
    x = Inches(0.62) + Inches(4.09) * i
    rect(s, x, top + Inches(0.28), Inches(3.85), Inches(2.05), fill=LIGHT)
    rect(s, x, top + Inches(0.28), Inches(3.85), Pt(4), fill=col)
    text(s, x, top + Inches(0.62), Inches(3.85), Inches(0.85), num, size=52,
         color=col, bold=True, align=PP_ALIGN.CENTER)
    text(s, x, top + Inches(1.55), Inches(3.85), Inches(0.65), lab, size=13,
         color=BODY, align=PP_ALIGN.CENTER, spacing=1.2)

table(s, ["Measure", "Result"], [
    ["Steps from Indian regulatory corpora", "**1,398"],
    ["Steps from MITRE ATT&CK", "**226"],
    ["Corpus entries carrying an issuing authority", "**45 / 45  (100 %)"],
    ["Corpus entries carrying a resolvable URL", "**45 / 45  (100 %)"],
], y=Inches(4.38), col_w=[70, 30], row_h=Inches(0.42), size=12.5)
text(s, Inches(0.62), Inches(6.62), Inches(12.1), Inches(0.4),
     "Objective O3 is satisfied by construction, not by tuning — model-authored advice cannot enter the output path.",
     size=12.5, color=GREEN, bold=True)

# ===========================================================================
# 20 — RESULTS: PERFORMANCE
# ===========================================================================
s = blank(); top = header(s, "Results — Coverage, Retrieval, Guardrails, Efficiency", "SECTION 8")

def panel(x, y, w, h, title, rows_, col):
    rect(s, x, y, w, h, fill=LIGHT)
    rect(s, x, y, w, Pt(3.5), fill=col)
    text(s, x + Inches(0.25), y + Inches(0.22), w - Inches(0.5), Inches(0.28), title,
         size=12.5, color=col, bold=True)
    cy = y + Inches(0.62)
    for lab, val in rows_:
        text(s, x + Inches(0.25), cy, w - Inches(1.9), Inches(0.3), lab, size=11.5, color=BODY)
        text(s, x + w - Inches(1.85), cy, Inches(1.6), Inches(0.3), val, size=12.5,
             color=INK, bold=True, align=PP_ALIGN.RIGHT)
        cy += Inches(0.38)

panel(Inches(0.62), top + Inches(0.22), Inches(5.9), Inches(2.15), "DUAL-TRACK COVERAGE", [
    ("Complaints through full analysis path", "113"),
    ("Received both action tracks", "113  (100 %)"),
    ("Mean consumer steps per report", "6.37"),
    ("Mean SOC steps per report", "8.00"),
], ACCENT)

panel(Inches(6.82), top + Inches(0.22), Inches(5.9), Inches(2.15), "RETRIEVAL PERFORMANCE", [
    ("Top-1 accuracy (gold sub-category)", "86.7 %"),
    ("Documents retrieved per query", "4"),
    ("Runs where grader filtered documents", "13 / 113"),
    ("Grader activation rate", "11.5 %"),
], ACCENT)

panel(Inches(0.62), top + Inches(2.62), Inches(5.9), Inches(2.15), "GUARDRAIL EFFECTIVENESS", [
    ("Reports naming a foreign agency", "0 / 135"),
    ("Jurisdictional compliance", "100 %"),
    ("Reports requiring a revision", "10  (7.4 %)"),
    ("Reports exceeding revision budget", "0"),
], GREEN)

panel(Inches(6.82), top + Inches(2.62), Inches(5.9), Inches(2.15), "COMPUTATIONAL EFFICIENCY", [
    ("Non-incident (router short-circuit)", "1 call"),
    ("Full analysis, no revision", "6 calls"),
    ("Full analysis with revision", "7 calls"),
    ("Mean across all runs", "5.26 calls"),
], GREEN)

text(s, Inches(0.62), Inches(6.62), Inches(12.1), Inches(0.4),
     "The router short-circuit reduces a non-incident request from six model calls to one — an 83 % reduction in inference cost.",
     size=12.5, color=GREEN, bold=True)

# ===========================================================================
# 21 — DEMO SCREENSHOT
# ===========================================================================
img = os.path.join(REPO, "assets", "dashboard.png") if (REPO := os.environ.get("REPO", "")) else None
s = blank(); top = header(s, "System Demonstration", "SECTION 8")
if img and os.path.exists(img):
    s.shapes.add_picture(img, Inches(0.62), top + Inches(0.2), width=Inches(7.9))
tx = Inches(8.85)
text(s, tx, top + Inches(0.25), Inches(3.9), Inches(0.3), "SAMPLE CASE", size=11,
     color=ACCENT, bold=True)
text(s, tx, top + Inches(0.56), Inches(3.9), Inches(0.8),
     "KYC-pretext vishing complaint,\n₹48,000 debited via UPI", size=14,
     color=INK, bold=True, spacing=1.2)
rows_demo = [
    ("Classification", "KYC OTP fraud (vishing)"),
    ("Legal category", "Unauthorised electronic banking transaction (RBI circular)"),
    ("Confidence", "High"),
    ("Tags resolved", "generic · impersonation · kyc · otp · upi"),
    ("Consumer track", "7 steps — all sourced, all cited"),
    ("SOC track", "8 steps — 6 regulatory, 2 MITRE"),
]
cy = top + Inches(1.42)
for lab, val in rows_demo:
    text(s, tx, cy, Inches(3.9), Inches(0.2), lab, size=9.5, color=MUTED, bold=True)
    text(s, tx, cy + Inches(0.20), Inches(3.9), Inches(0.4), val, size=11.5,
         color=BODY, spacing=1.15)
    cy += Inches(0.64) + (Inches(0.16) if len(val) > 44 else 0)

# ===========================================================================
# 22 — OBJECTIVE FULFILMENT
# ===========================================================================
s = blank(); top = header(s, "Objective Fulfilment", "SECTION 9")
table(s, ["", "Objective", "Evidence", "Status"], [
    ["**O1", "Multimodal intake", "Dedicated OCR sanitisation module; screenshot + text fusion verified", "**Achieved"],
    ["**O2", "Threat classification", "Four-field structured output; 86.7 % top-1 retrieval support", "**Achieved"],
    ["**O3", "Source-attributed remediation", "1,624 / 1,624 steps sourced; 100 % carry authority and citation", "**Achieved"],
    ["**O4", "Dual-track output", "113 / 113 analysed complaints received both tracks", "**Achieved"],
    ["**O5", "Hallucination mitigation", "0 / 135 foreign-jurisdiction references; critic revision on 7.4 %", "**Achieved"],
    ["**O6", "Computational efficiency", "83 % inference reduction on non-incidents; mean 5.26 calls", "**Achieved"],
    ["**O7", "Role-separated interface", "Two dashboards; query round-trip verified end to end", "**Achieved"],
], y=top + Inches(0.3), col_w=[6, 26, 54, 14], row_h=Inches(0.6), size=12)

# ===========================================================================
# 23 — CONCLUSION
# ===========================================================================
s = blank(); top = header(s, "Conclusion", "SECTION 10")
callout(s, Inches(0.62), top + Inches(0.2), Inches(12.1), Inches(1.25),
        "Source attribution can be achieved architecturally, not through prompt engineering",
        "By narrowing the language model's responsibility to classification and resolving all actionable guidance from curated "
        "regulatory corpora, the system delivers advice that is verifiable by construction: every one of the 1,624 remediation "
        "steps produced carried an issuing authority and a resolvable citation.")
bullets(s, [
    ("The agentic structure contributes measurably beyond the sourcing guarantee",
     "The router reduces inference cost on non-incidents by 83 %; the grader filters retrieved cases contradicting the complainant's facts; the layered critic maintained complete jurisdictional compliance across the evaluated set."),
    ("The system degrades gracefully",
     "Because remediation content is decoupled from generation, a failure in the classification stage reduces the specificity of the report but never removes the complainant's action plan."),
    ("Dual-track output addresses a need a single report cannot",
     "The complainant receives ordered, time-critical actions; the investigating officer receives money-trail procedure, statutory obligations and adversary technique context."),
], y=top + Inches(1.75), size=14.5)

# ===========================================================================
# 24 — FUTURE ENHANCEMENT
# ===========================================================================
s = blank(); top = header(s, "Future Enhancement", "SECTION 11")
fut = [
    ("Multilingual intake", "Extend intake and OCR to Hindi, Tamil, Telugu, Bengali and Marathi — most victims do not describe incidents in English"),
    ("Expanded playbook coverage", "Broaden corpora beyond financial fraud to harassment, defamation and content-takedown under IT Rules 2021 and BNS"),
    ("Server-side case management", "Replace the browser-local case store with a persistent backend for multi-user operation and auditable records"),
    ("Optimised vector index", "Deduplication and compression to reduce footprint and increase diversity of retrieved neighbours"),
    ("Automated corpus refresh", "Extend the MITRE refresh script to monitor RBI, CERT-In and I4C feeds, flagging superseded circulars"),
    ("Comparative ablation study", "Execute the six-arm evaluation already implemented — isolating sanitiser, grader, critic and grounding against a linear baseline"),
    ("NCRP integration", "Subject to authorisation, submit the triage report directly to the National Cyber Crime Reporting Portal"),
    ("Mobile deployment", "Package the complainant interface as a mobile app — fraud is discovered on the phone where the screenshot already is"),
]
for i, (h, d) in enumerate(fut):
    col = i % 2
    row = i // 2
    x = Inches(0.62) + Inches(6.2) * col
    y = top + Inches(0.3) + Inches(1.32) * row
    rect(s, x, y, Inches(5.9), Inches(1.12), fill=LIGHT)
    rect(s, x, y, Pt(3.5), Inches(1.12), fill=ACCENT)
    text(s, x + Inches(0.28), y + Inches(0.15), Inches(5.4), Inches(0.28), h,
         size=13, color=INK, bold=True)
    text(s, x + Inches(0.28), y + Inches(0.48), Inches(5.4), Inches(0.6), d,
         size=11, color=BODY, spacing=1.2)

# ===========================================================================
# 25 — REFERENCES
# ===========================================================================
s = blank(); top = header(s, "References", "SECTION 12")
text(s, Inches(0.62), top + Inches(0.15), Inches(6.0), Inches(0.3), "RESEARCH LITERATURE",
     size=11.5, color=ACCENT, bold=True)
refs_a = [
    "[1]  Lewis et al., \"Retrieval-Augmented Generation for Knowledge-Intensive NLP Tasks,\" NeurIPS, 2020.",
    "[2]  Gao et al., \"Retrieval-Augmented Generation for Large Language Models: A Survey,\" arXiv, 2023.",
    "[3]  Asai et al., \"Self-RAG: Learning to Retrieve, Generate and Critique through Self-Reflection,\" ICLR, 2024.",
    "[4]  Yan et al., \"Corrective Retrieval Augmented Generation,\" arXiv, 2024.",
    "[5]  Yao et al., \"ReAct: Synergizing Reasoning and Acting in Language Models,\" ICLR, 2023.",
    "[6]  Nussbaum et al., \"Nomic Embed: Training a Reproducible Long Context Text Embedder,\" arXiv, 2024.",
    "[7]  Es et al., \"RAGAS: Automated Evaluation of Retrieval Augmented Generation,\" EACL, 2024.",
]
cy = top + Inches(0.52)
for r in refs_a:
    text(s, Inches(0.62), cy, Inches(6.0), Inches(0.5), r, size=10.5, color=BODY, spacing=1.2)
    cy += Inches(0.55)

text(s, Inches(7.0), top + Inches(0.15), Inches(5.7), Inches(0.3),
     "REGULATORY, STATUTORY & TOOLS", size=11.5, color=ACCENT, bold=True)
refs_b = [
    "[8]   RBI, Circular RBI/2017-18/15 DBR.No.Leg.BC.78/09.07.005/2017-18, 6 July 2017.",
    "[9]   I4C, MHA — National Cyber Crime Reporting Portal & 1930 Helpline.",
    "[10] CERT-In, Directions under s.70B(6) of the IT Act 2000, 2022.",
    "[11] NPCI — UPI Dispute Redressal Mechanism.",
    "[12] DoT — Sanchar Saathi Portal.   [13] SEBI — Investor Grievance Redressal.",
    "[14] Bharatiya Sakshya Adhiniyam, 2023.   [15] Information Technology Act, 2000.",
    "[16] MITRE Corporation — ATT&CK for Enterprise.",
    "[17] LangGraph  ·  [18] ChromaDB  ·  [19] Llama 3.2  ·  [20] FastAPI  ·  [21] EasyOCR",
]
cy = top + Inches(0.52)
for r in refs_b:
    text(s, Inches(7.0), cy, Inches(5.7), Inches(0.5), r, size=10.5, color=BODY, spacing=1.2)
    cy += Inches(0.55)

# ===========================================================================
# 26 — THANK YOU
# ===========================================================================
s = blank()
rect(s, 0, 0, W, H, fill=INK)
rect(s, 0, 0, W, Inches(0.14), fill=ACCENT)
SLIDE_NO[0] += 1
text(s, 0, Inches(2.65), W, Inches(1.0), "Thank You", size=54, color=WHITE,
     bold=True, align=PP_ALIGN.CENTER)
rect(s, Inches(6.07), Inches(3.85), Inches(1.2), Pt(3), fill=ACCENT)
text(s, 0, Inches(4.25), W, Inches(0.5), "Questions & Discussion", size=20,
     color=PALE, align=PP_ALIGN.CENTER)
text(s, 0, Inches(5.6), W, Inches(0.4),
     "Cybercrime Triage AI   ·   Project Review II   ·   [Team Name / Batch]",
     size=13, color=MUTED, align=PP_ALIGN.CENTER)

out = os.environ["OUT"]
prs.save(out)
print(f"saved: {out}")
print(f"slides: {len(prs.slides.__iter__.__self__._sldIdLst)}")
