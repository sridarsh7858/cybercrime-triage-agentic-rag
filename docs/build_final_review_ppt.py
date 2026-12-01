# -*- coding: utf-8 -*-
"""
Builds Final_Review_Presentation.pptx  --  Phase-I project review.
Modern high-contrast "Gamma-style" dark deck, generated with python-pptx.
"""
import os
from pptx import Presentation
from pptx.util import Inches, Pt
from pptx.dml.color import RGBColor
from pptx.enum.text import PP_ALIGN, MSO_ANCHOR
from pptx.enum.shapes import MSO_SHAPE, MSO_CONNECTOR
from pptx.oxml.ns import qn
from pptx.oxml import parse_xml

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "Final_Review_Presentation.pptx")

A_NS = 'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main"'

# ----------------------------------------------------------------- palette
BG = RGBColor(0x08, 0x0B, 0x11)        # near-black canvas
PANEL = RGBColor(0x11, 0x17, 0x21)     # card surface
PANEL_2 = RGBColor(0x18, 0x20, 0x2D)   # raised surface
STROKE = RGBColor(0x25, 0x30, 0x40)    # hairline
CYAN = RGBColor(0x22, 0xD3, 0xEE)
VIOLET = RGBColor(0xA7, 0x8B, 0xFA)
GREEN = RGBColor(0x34, 0xD3, 0x99)
AMBER = RGBColor(0xFB, 0xBF, 0x24)
ROSE = RGBColor(0xFB, 0x71, 0x85)
WHITE = RGBColor(0xF8, 0xFA, 0xFC)
MUTED = RGBColor(0x94, 0xA3, 0xB8)
DIM = RGBColor(0x64, 0x74, 0x8B)
INK = RGBColor(0x08, 0x0B, 0x11)
TEAL_D = RGBColor(0x0F, 0x76, 0x6E)
SKY = RGBColor(0x38, 0xBD, 0xF8)
GREEN_D = RGBColor(0x1E, 0x6B, 0x52)
CYAN_D = RGBColor(0x1B, 0x5C, 0x6B)
FOOT = RGBColor(0x3A, 0x46, 0x58)
FOOT_2 = RGBColor(0x4A, 0x58, 0x6C)

FONT = "Segoe UI"
FONT_B = "Segoe UI Semibold"

W, H = Inches(13.333), Inches(7.5)


# ----------------------------------------------------------------- helpers
def noshadow(shape):
    """python-pptx preset shapes inherit a drop shadow; strip it."""
    spPr = shape._element.spPr
    for tag in ("a:effectLst", "a:effectRef"):
        for el in spPr.findall(qn(tag)):
            spPr.remove(el)
    spPr.append(parse_xml("<a:effectLst %s/>" % A_NS))


def spacing(run, pts):
    """Letter-spacing (tracking), in points."""
    run.font._rPr.set("spc", str(int(pts * 100)))


def fill_alpha(shape, color, alpha):
    """Solid fill with transparency; alpha 0..1 is opacity."""
    shape.fill.solid()
    shape.fill.fore_color.rgb = color
    srgb = shape.fill.fore_color._xFill.find(qn("a:srgbClr"))
    srgb.append(parse_xml('<a:alpha %s val="%d"/>' % (A_NS, int(alpha * 100000))))


def rect(slide, x, y, w, h, fill=None, line=None, lw=1.0, radius=None,
         shape=MSO_SHAPE.ROUNDED_RECTANGLE, alpha=None):
    s = slide.shapes.add_shape(shape, Inches(x), Inches(y), Inches(w), Inches(h))
    if radius is not None and shape == MSO_SHAPE.ROUNDED_RECTANGLE:
        s.adjustments[0] = radius
    if fill is None:
        s.fill.background()
    elif alpha is not None:
        fill_alpha(s, fill, alpha)
    else:
        s.fill.solid()
        s.fill.fore_color.rgb = fill
    if line is None:
        s.line.fill.background()
    else:
        s.line.color.rgb = line
        s.line.width = Pt(lw)
    s.shadow.inherit = False
    noshadow(s)
    s.text_frame.word_wrap = True
    return s


def _write(tf, blocks, align):
    for i, b in enumerate(blocks):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.alignment = b.get("align", align)
        if b.get("space_before"):
            p.space_before = Pt(b["space_before"])
        p.space_after = Pt(b.get("space_after", 0))
        if b.get("line"):
            p.line_spacing = b["line"]
        r = p.add_run()
        r.text = b["t"]
        f = r.font
        f.size = Pt(b.get("size", 14))
        f.bold = b.get("bold", False)
        f.color.rgb = b.get("color", WHITE)
        f.name = b.get("font", FONT_B if b.get("bold") else FONT)
        if b.get("spc"):
            spacing(r, b["spc"])


def text(slide, x, y, w, h, blocks, align=PP_ALIGN.LEFT, anchor=MSO_ANCHOR.TOP):
    tb = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = tb.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = anchor
    tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
    _write(tf, blocks, align)
    return tb


def fit(shape, blocks, pad=0.14, anchor=MSO_ANCHOR.MIDDLE, align=PP_ALIGN.LEFT):
    """Write text directly into a shape's own text frame."""
    tf = shape.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = anchor
    tf.margin_left = tf.margin_right = Inches(pad)
    tf.margin_top = tf.margin_bottom = Inches(pad * 0.6)
    _write(tf, blocks, align)
    return shape


def _arrowhead(conn, dash):
    ln = conn.line._get_or_add_ln()
    if dash:
        ln.append(parse_xml('<a:prstDash %s val="sysDash"/>' % A_NS))
    ln.append(parse_xml('<a:tailEnd %s type="triangle" w="med" len="med"/>' % A_NS))


def arrow(slide, x1, y1, x2, y2, color=DIM, lw=1.5, dash=False):
    c = slide.shapes.add_connector(MSO_CONNECTOR.STRAIGHT,
                                   Inches(x1), Inches(y1), Inches(x2), Inches(y2))
    c.line.color.rgb = color
    c.line.width = Pt(lw)
    _arrowhead(c, dash)
    return c


def line(slide, x1, y1, x2, y2, color=DIM, lw=1.5, dash=False):
    """Plain segment, no arrowhead — for hand-routed multi-leg paths."""
    c = slide.shapes.add_connector(MSO_CONNECTOR.STRAIGHT,
                                   Inches(x1), Inches(y1), Inches(x2), Inches(y2))
    c.line.color.rgb = color
    c.line.width = Pt(lw)
    if dash:
        c.line._get_or_add_ln().append(parse_xml('<a:prstDash %s val="sysDash"/>' % A_NS))
    return c


def elbow(slide, x1, y1, x2, y2, color=DIM, lw=1.5, adj=None, dash=False):
    c = slide.shapes.add_connector(MSO_CONNECTOR.ELBOW,
                                   Inches(x1), Inches(y1), Inches(x2), Inches(y2))
    c.line.color.rgb = color
    c.line.width = Pt(lw)
    _arrowhead(c, dash)
    if adj is not None:
        c._element.spPr.find(qn("a:prstGeom")).append(
            parse_xml('<a:avLst %s><a:gd name="adj1" fmla="val %d"/></a:avLst>'
                      % (A_NS, int(adj * 100000))))
    return c


def canvas(prs, kicker=None, title=None, sub=None, accent=CYAN, page=None, rule=True):
    s = prs.slides.add_slide(prs.slide_layouts[6])
    rect(s, 0, 0, 13.333, 7.5, fill=BG, shape=MSO_SHAPE.RECTANGLE)
    rect(s, -2.2, -2.6, 7.6, 6.2, fill=accent, shape=MSO_SHAPE.OVAL, alpha=0.055)
    rect(s, 8.8, 4.4, 7.4, 5.6, fill=VIOLET, shape=MSO_SHAPE.OVAL, alpha=0.05)
    y = 0.46
    if kicker:
        text(s, 0.72, y, 11.5, 0.28,
             [dict(t=kicker, size=10.5, bold=True, color=accent, spc=2.6)])
        y += 0.34
    if title:
        text(s, 0.72, y, 11.9, 0.75,
             [dict(t=title, size=33, bold=True, color=WHITE, line=0.95)])
        y += 0.72
    if sub:
        text(s, 0.72, y, 11.4, 0.4, [dict(t=sub, size=13.5, color=MUTED, line=1.15)])
        y += 0.46
    if rule:
        rect(s, 0.72, y + 0.06, 1.45, 0.045, fill=accent, shape=MSO_SHAPE.RECTANGLE)
    if page:
        text(s, 11.9, 6.92, 0.72, 0.3,
             [dict(t=page, size=10, bold=True, color=DIM)], align=PP_ALIGN.RIGHT)
        text(s, 0.72, 6.92, 6.0, 0.3,
             [dict(t="Hallucination-Free Cybercrime Triage  ·  Phase-I Review",
                   size=9.5, color=FOOT)])
    return s, y + 0.34


prs = Presentation()
prs.slide_width, prs.slide_height = W, H


# ============================================================ 1 - TITLE
s = prs.slides.add_slide(prs.slide_layouts[6])
rect(s, 0, 0, 13.333, 7.5, fill=BG, shape=MSO_SHAPE.RECTANGLE)
rect(s, -3.0, -3.4, 10.5, 8.4, fill=CYAN, shape=MSO_SHAPE.OVAL, alpha=0.075)
rect(s, 7.2, 2.8, 9.5, 7.4, fill=VIOLET, shape=MSO_SHAPE.OVAL, alpha=0.065)
rect(s, 3.0, 5.6, 7.0, 4.0, fill=GREEN, shape=MSO_SHAPE.OVAL, alpha=0.035)

text(s, 1.0, 0.92, 8.0, 0.3,
     [dict(t="PHASE  I  ·  PROJECT  REVIEW", size=11, bold=True, color=CYAN, spc=3.4)])

text(s, 1.0, 1.42, 11.2, 2.6, [
    dict(t="Hallucination-Free", size=54, bold=True, color=WHITE, line=0.94),
    dict(t="Cybercrime Triage", size=54, bold=True, color=WHITE, line=0.94),
    dict(t="using Deterministic Agentic RAG", size=32, bold=True, color=CYAN,
         line=1.2, space_before=8),
])

rect(s, 1.0, 4.28, 2.0, 0.055, fill=VIOLET, shape=MSO_SHAPE.RECTANGLE)

text(s, 1.0, 4.62, 8.0, 0.7, [
    dict(t="Chennai Institute of Technology", size=17, bold=True, color=WHITE),
    dict(t="Department of Artificial Intelligence & Data Science",
         size=11.5, color=MUTED, space_before=3),
])

text(s, 1.0, 5.72, 6.0, 0.24,
     [dict(t="PROJECT  TEAM", size=9, bold=True, color=DIM, spc=2.4)])
cx = 1.0
for n in ["R Sridarsh", "R Aravindh Rajaa", "Prabu V"]:
    w = 0.30 + 0.098 * len(n)
    c = rect(s, cx, 6.02, w, 0.44, fill=PANEL_2, line=STROKE, radius=0.5)
    fit(c, [dict(t=n, size=12, bold=True, color=WHITE)], pad=0.10, align=PP_ALIGN.CENTER)
    cx += w + 0.16

text(s, 9.05, 5.72, 3.3, 0.24,
     [dict(t="SUPERVISOR", size=9, bold=True, color=DIM, spc=2.4)])
c = rect(s, 9.05, 6.02, 3.28, 0.44, fill=CYAN, radius=0.5, alpha=0.14)
c.line.color.rgb = CYAN
c.line.width = Pt(1.0)
fit(c, [dict(t="Dr. Pavithra S", size=12, bold=True, color=CYAN)],
    pad=0.10, align=PP_ALIGN.CENTER)

text(s, 1.0, 6.86, 11.3, 0.3,
     [dict(t="300,999 indexed complaints   ·   7-node LangGraph state machine   ·   "
             "every action cited to RBI · I4C · CERT-In · MITRE ATT&CK   ·   fully on-device",
           size=10, color=FOOT_2)])


# ============================================================ 2 - PROBLEM
s, y = canvas(prs, "01  ·  PROBLEM STATEMENT",
              "Triage has to be fast. Advice has to be true.",
              "Speed and accountability pull in opposite directions — and today's tools sacrifice the second.",
              CYAN, "02")

a = rect(s, 0.72, 2.30, 5.72, 2.32, fill=PANEL, line=STROKE, radius=0.045)
fit(a, [
    dict(t="THE  PRESSURE", size=9.5, bold=True, color=ROSE, spc=2.2, space_after=9),
    dict(t="Complaints arrive faster than officers can route them.",
         size=15.5, bold=True, color=WHITE, line=1.15, space_after=8),
    dict(t="RBI's customer-protection circular gives a victim three working days to notify "
           "their bank for zero liability. The 1930 helpline's “golden hour” is shorter "
           "still. Every hour lost in the queue is money that stops being recoverable.",
         size=11.5, color=MUTED, line=1.3),
], pad=0.30, anchor=MSO_ANCHOR.TOP)

b = rect(s, 6.90, 2.30, 5.72, 2.32, fill=PANEL, line=STROKE, radius=0.045)
fit(b, [
    dict(t="THE  FATAL  FLAW", size=9.5, bold=True, color=AMBER, spc=2.2, space_after=9),
    dict(t="An LLM will invent the law with total confidence.",
         size=15.5, bold=True, color=WHITE, line=1.15, space_after=8),
    dict(t="Asked for mitigation steps, a general model produces fluent, plausible guidance "
           "accountable to nothing — a misquoted circular, an invented section number, a US "
           "agency for an Indian victim. For a cyber cell, “plausible” is not admissible.",
         size=11.5, color=MUTED, line=1.3),
], pad=0.30, anchor=MSO_ANCHOR.TOP)

band = rect(s, 0.72, 4.92, 11.90, 1.62, fill=PANEL_2, line=STROKE, radius=0.04)
fit(band, [
    dict(t="SO  THE  REAL  PROBLEM  IS  NOT  CLASSIFICATION",
         size=9.5, bold=True, color=CYAN, spc=2.2, space_after=8),
    dict(t="Advice that cannot be traced to the authority that issued it cannot be acted on, "
           "audited, or defended in court.",
         size=19, bold=True, color=WHITE, line=1.12, space_after=7),
    dict(t="We need remediation that is verifiable by construction — not remediation that "
           "merely sounds correct.", size=12.5, color=MUTED),
], pad=0.34, anchor=MSO_ANCHOR.MIDDLE)


# ============================================================ 3 - LITERATURE
s, y = canvas(prs, "02  ·  LITERATURE REVIEW",
              "Everyone stops at the label.",
              "Prior work proves complaints can be classified. Almost none of it addresses what the victim should do next.",
              VIOLET, "03")

cols = [
    ("ACADEMIC  PRIOR  ART", CYAN, "Classification is solved",
     "Transformer and BERT-family classifiers on cybercrime complaint corpora report strong "
     "category accuracy. The contribution ends at the predicted label — the pipeline emits "
     "a class, not a course of action."),
    ("COMMERCIAL  RAG", AMBER, "Retrieval without accountability",
     "Off-the-shelf RAG assistants retrieve context, then let a generative model free-write the "
     "remediation. Citations, where present, point at the retrieved chunk — never at the "
     "statutory instrument that authorises the step."),
    ("THE  GAP  WE  TARGET", GREEN, "Verifiable remediation",
     "No prior system couples classification with remediation whose every step is bound to an "
     "issuing authority. Correctness is asserted by the model rather than enforced by the "
     "architecture."),
]
x = 0.72
for head, col, title, body in cols:
    c = rect(s, x, 2.30, 3.80, 3.15, fill=PANEL, line=STROKE, radius=0.05)
    rect(s, x, 2.30, 3.80, 0.055, fill=col, shape=MSO_SHAPE.RECTANGLE)
    fit(c, [
        dict(t=head, size=9, bold=True, color=col, spc=2.0, space_after=10),
        dict(t=title, size=17, bold=True, color=WHITE, line=1.1, space_after=9),
        dict(t=body, size=11, color=MUTED, line=1.32),
    ], pad=0.28, anchor=MSO_ANCHOR.TOP)
    x += 4.05

band = rect(s, 0.72, 5.70, 11.90, 0.88, fill=GREEN, radius=0.06, alpha=0.10)
band.line.color.rgb = GREEN_D
band.line.width = Pt(1.0)
fit(band, [dict(t="Our position:  determinism is the answer to hallucination.  If a step is not "
                  "resolvable to a published authority, the system must not be able to emit it.",
                size=14, bold=True, color=GREEN)], pad=0.26, align=PP_ALIGN.CENTER)


# ============================================================ 4 - TECH STACK
s, y = canvas(prs, "03  ·  TECH STACK & TOOLS",
              "An AI/ML stack that runs entirely on our own hardware.",
              "Zero third-party API calls. Embeddings, inference and OCR all execute on-device.",
              CYAN, "04")

tiles = [
    ("LangGraph", "STATE  MACHINE", CYAN,
     "7-node cyclic graph with conditional routing and a bounded revision loop. Each node returns a partial state update."),
    ("ChromaDB", "VECTOR  DATABASE", ROSE,
     "Persistent HNSW index over 300,999 historical complaint records. Cosine similarity, top-k retrieval."),
    ("PyTorch  +  EasyOCR", "MULTIMODAL  INTAKE", VIOLET,
     "Torch-backed OCR lifts text from scam screenshots; runs in a threadpool, off the event loop."),
    ("Python  3.12", "RUNTIME", GREEN,
     "FastAPI service layer, async orchestration, typed graph state end to end."),
    ("Ollama  ·  nomic-embed-text", "EMBEDDINGS  &  LLM", AMBER,
     "Local embedding and generation. Llama 3.2 constrained to grounded synthesis only."),
    ("React 18", "ANALYST  CONSOLE", CYAN,
     "Evidence pane, live triage report, per-step authority badges linking to the source instrument."),
]
x, yy = 0.72, 2.34
for i, (name, tag, col, body) in enumerate(tiles):
    if i == 3:
        x, yy = 0.72, 4.52
    c = rect(s, x, yy, 3.80, 1.94, fill=PANEL, line=STROKE, radius=0.06)
    rect(s, x + 0.28, yy + 0.32, 0.16, 0.16, fill=col, shape=MSO_SHAPE.OVAL)
    fit(c, [
        dict(t=tag, size=8.5, bold=True, color=col, spc=2.0, space_after=6),
        dict(t=name, size=16, bold=True, color=WHITE, line=1.05, space_after=7),
        dict(t=body, size=10.5, color=MUTED, line=1.3),
    ], pad=0.28, anchor=MSO_ANCHOR.TOP)
    c.text_frame.margin_top = Inches(0.28)
    c.text_frame.margin_left = Inches(0.52)
    x += 4.05


# ============================================================ 5 - ARCHITECTURE
s, _ = canvas(prs, "04  ·  SYSTEM ARCHITECTURE",
              "A deterministic state machine, not a linear chain.",
              None, CYAN, "05", rule=False)
text(s, 0.72, 1.30, 11.9, 0.3,
     [dict(t="Cheap deterministic calls make every routing and grading decision. The single "
             "expensive generation step runs only once it is warranted — and its output is "
             "bound to a cited playbook before release.", size=11, color=MUTED, line=1.2)])

NY1, NH1 = 1.86, 0.74      # band 1
CY, CH = 2.94, 1.86        # retriever panel
NY3, NH3 = 5.16, 0.80      # band 3


def node(x, y, w, h, tag, title, body, col, fillc=PANEL, tsize=11.5):
    c = rect(s, x, y, w, h, fill=fillc, line=col, lw=1.25, radius=0.09)
    blocks = [
        dict(t=tag, size=8, bold=True, color=col, spc=1.8, space_after=3),
        dict(t=title, size=tsize, bold=True, color=WHITE, line=1.05,
             space_after=3 if body else 0),
    ]
    if body:
        blocks.append(dict(t=body, size=8.8, color=MUTED, line=1.15))
    fit(c, blocks, pad=0.10, anchor=MSO_ANCHOR.MIDDLE, align=PP_ALIGN.CENTER)
    return c


# --- band 1 : input -> A -> B
node(0.72, NY1, 2.20, NH1, "INPUT", "Complaint  +  Screenshot",
     "typed narrative · image evidence", DIM, PANEL_2, 10.5)
arrow(s, 2.92, NY1 + NH1 / 2, 3.30, NY1 + NH1 / 2)
node(3.30, NY1, 2.45, NH1, "NODE  A", "sanitize_context",
     "fuse OCR + text · strip carrier, clock, battery noise", TEAL_D)
arrow(s, 5.75, NY1 + NH1 / 2, 6.13, NY1 + NH1 / 2)
node(6.13, NY1, 2.35, NH1, "NODE  B", "route_query",
     "real incident, or greeting?", AMBER)
arrow(s, 8.48, NY1 + NH1 / 2, 8.92, NY1 + NH1 / 2)
node(8.92, NY1, 1.95, NH1, "GREETING", "ask for detail",
     "no retrieval, no generation", DIM, PANEL_2, 10.5)
text(s, 8.44, NY1 - 0.24, 1.6, 0.2, [dict(t="greeting", size=8, bold=True, color=DIM)])

# B -> C
elbow(s, 7.30, NY1 + NH1, 7.30, CY, color=CYAN, lw=1.6)
text(s, 7.42, NY1 + NH1 + 0.06, 1.4, 0.2,
     [dict(t="incident", size=8, bold=True, color=CYAN)])

# --- NODE C : expanded retriever panel
cp = rect(s, 0.72, CY, 10.15, CH, fill=CYAN, radius=0.05, alpha=0.07)
cp.line.color.rgb = CYAN
cp.line.width = Pt(1.4)
text(s, 0.96, CY + 0.16, 4.0, 0.24,
     [dict(t="NODE  C  ·  RETRIEVE", size=9, bold=True, color=CYAN, spc=2.0)])
text(s, 0.96, CY + 0.44, 5.0, 0.26,
     [dict(t="Retrieval-Augmented Grounding", size=13.5, bold=True, color=WHITE)])

sub = [
    ("1", "Query Embedding",
     "sanitized incident → nomic-embed-text\nvectorised locally via Ollama", VIOLET),
    ("2", "Similarity Search",
     "cosine scan of the ChromaDB HNSW index\nover 300,999 historical records", ROSE),
    ("3", "Fetch  k = 4",
     "top-4 nearest case vectors returned\nwith metadata + provenance", GREEN),
]
sx = 0.96
for tag, title, body, col in sub:
    c = rect(s, sx, CY + 0.82, 2.92, 0.86, fill=PANEL_2, line=col, lw=1.1, radius=0.10)
    fit(c, [
        dict(t=title, size=11.5, bold=True, color=WHITE, space_after=3),
        dict(t=body, size=8.6, color=MUTED, line=1.15),
    ], pad=0.10, anchor=MSO_ANCHOR.MIDDLE, align=PP_ALIGN.CENTER)
    n = rect(s, sx - 0.11, CY + 0.72, 0.30, 0.30, fill=col, shape=MSO_SHAPE.OVAL)
    fit(n, [dict(t=tag, size=9.5, bold=True, color=INK)], pad=0.0, align=PP_ALIGN.CENTER)
    if sx < 6.0:
        arrow(s, sx + 2.92, CY + 1.25, sx + 3.16, CY + 1.25, color=CYAN, lw=1.4)
    sx += 3.16

st = rect(s, 11.10, CY, 1.52, CH, fill=PANEL_2, line=STROKE, radius=0.08)
fit(st, [
    dict(t="CORPUS", size=8, bold=True, color=DIM, spc=1.8, space_after=6),
    dict(t="300,999", size=19, bold=True, color=CYAN, space_after=2),
    dict(t="indexed\ncomplaints", size=9, color=MUTED, line=1.15, space_after=9),
    dict(t="k = 4", size=15, bold=True, color=GREEN, space_after=2),
    dict(t="vectors per\nquery", size=9, color=MUTED, line=1.15),
], pad=0.08, anchor=MSO_ANCHOR.MIDDLE, align=PP_ALIGN.CENTER)

# C -> D
elbow(s, 1.90, CY + CH, 1.90, NY3, color=DIM, lw=1.5)

# --- band 3 : D -> E -> F -> G -> report
node(0.72, NY3, 2.42, NH3, "NODE  D", "grade_documents",
     "drop cases that contradict the victim's negations & timeline", SKY)
arrow(s, 3.14, NY3 + NH3 / 2, 3.52, NY3 + NH3 / 2)
node(3.52, NY3, 2.42, NH3, "NODE  E", "generate_triage",
     "classification · legal framing · confidence · reasoning", VIOLET)
arrow(s, 5.94, NY3 + NH3 / 2, 6.32, NY3 + NH3 / 2)
node(6.32, NY3, 2.42, NH3, "NODE  F", "critique",
     "grounded? India-only? regex guard on US agencies", AMBER)
arrow(s, 8.74, NY3 + NH3 / 2, 9.12, NY3 + NH3 / 2)
text(s, 8.68, NY3 - 0.22, 1.0, 0.2, [dict(t="pass", size=8, bold=True, color=GREEN)])
node(9.12, NY3, 2.42, NH3, "NODE  G", "ground_playbook",
     "resolve steps to RBI · I4C · CERT‑In · NPCI · ATT&CK", GREEN)
arrow(s, 11.54, NY3 + NH3 / 2, 11.92, NY3 + NH3 / 2)
out = rect(s, 11.92, NY3, 1.05, NH3, fill=GREEN, radius=0.12, alpha=0.16)
out.line.color.rgb = GREEN
out.line.width = Pt(1.2)
fit(out, [dict(t="TRIAGE\nREPORT", size=9.5, bold=True, color=GREEN, line=1.1)],
    pad=0.06, align=PP_ALIGN.CENTER)

# F -> E revision loop, hand-routed clear of the node row
LY = NY3 + NH3 + 0.34
line(s, 7.53, NY3 + NH3, 7.53, LY, color=AMBER, lw=1.4, dash=True)
line(s, 7.53, LY, 4.73, LY, color=AMBER, lw=1.4, dash=True)
arrow(s, 4.73, LY, 4.73, NY3 + NH3, color=AMBER, lw=1.4, dash=True)
text(s, 4.73, LY + 0.05, 2.80, 0.2,
     [dict(t="revise once  ·  bounded loop", size=8.5, bold=True, color=AMBER)],
     align=PP_ALIGN.CENTER)

text(s, 0.72, 6.66, 11.9, 0.3,
     [dict(t="Each node receives the whole state and returns a partial update — no linear chain "
             "can express the branch at B, the filter at D, or the loop at F.",
           size=9.5, color=DIM, line=1.2)])


# ============================================================ 6 - RESULTS
s, y = canvas(prs, "05  ·  PERFORMANCE RESULTS",
              "The guarantee comes from the architecture.",
              "Measured against a linear RAG baseline on the same corpus, the same retriever and the same model.",
              GREEN, "06")

kpis = [
    ("100%", "Agentic Citation Rate",
     "every actionable step carries an issuing authority and a live URL", GREEN,
     "0%  on the linear RAG baseline"),
    ("92.0%", "Binary Routing Accuracy",
     "Node B correctly separates real incidents from conversational input", CYAN,
     "gates all downstream compute"),
    ("91.7%", "Guardrail Adherence",
     "Node F holds reports India-only and grounded in retrieved evidence", VIOLET,
     "US-agency leakage suppressed"),
    ("−27.8", "Points  ·  De-duplication",
     "accuracy delta once near-duplicate self-retrieval is excluded", AMBER,
     "we report the honest number"),
]
x = 0.72
for big, title, body, col, foot in kpis:
    c = rect(s, x, 2.30, 2.88, 2.62, fill=PANEL, line=STROKE, radius=0.06)
    rect(s, x, 2.30, 2.88, 0.06, fill=col, shape=MSO_SHAPE.RECTANGLE)
    fit(c, [
        dict(t=big, size=40, bold=True, color=col, line=0.95, space_after=6),
        dict(t=title, size=12.5, bold=True, color=WHITE, line=1.1, space_after=6),
        dict(t=body, size=10, color=MUTED, line=1.28, space_after=8),
        dict(t=foot, size=9, bold=True, color=DIM, line=1.15),
    ], pad=0.26, anchor=MSO_ANCHOR.TOP)
    c.text_frame.margin_top = Inches(0.24)
    x += 3.05

cmp_ = rect(s, 0.72, 5.20, 7.55, 1.36, fill=PANEL, line=STROKE, radius=0.05)
text(s, 0.98, 5.38, 4.6, 0.24,
     [dict(t="CITED  REMEDIATION  STEPS", size=9, bold=True, color=DIM, spc=2.0)])
text(s, 0.98, 5.70, 1.85, 0.24, [dict(t="Linear RAG", size=10.5, color=MUTED)])
rect(s, 2.90, 5.72, 4.90, 0.20, fill=PANEL_2, shape=MSO_SHAPE.RECTANGLE)
text(s, 7.90, 5.68, 0.4, 0.24, [dict(t="0%", size=10, bold=True, color=DIM)])
text(s, 0.98, 6.12, 1.85, 0.24, [dict(t="Agentic graph", size=10.5, bold=True, color=WHITE)])
rect(s, 2.90, 6.14, 4.90, 0.20, fill=GREEN, shape=MSO_SHAPE.RECTANGLE)
text(s, 7.86, 6.10, 0.5, 0.24, [dict(t="100%", size=10, bold=True, color=GREEN)])

why = rect(s, 8.52, 5.20, 4.10, 1.36, fill=GREEN, radius=0.06, alpha=0.10)
why.line.color.rgb = GREEN_D
why.line.width = Pt(1.0)
fit(why, [
    dict(t="WHY  IT  HOLDS", size=8.5, bold=True, color=GREEN, spc=1.8, space_after=6),
    dict(t="Node G resolves steps from a fixed, pre-cited playbook. An uncited step has no path "
           "to the output — it is unreachable, not merely discouraged.",
         size=10, color=MUTED, line=1.28),
], pad=0.24, anchor=MSO_ANCHOR.MIDDLE)


# ============================================================ 7 - OUTPUT / DASHBOARD
s, y = canvas(prs, "06  ·  SYSTEM OUTPUT & DASHBOARD",
              "Live remediation, sourced step by step.",
              "The analyst console: evidence on the left, a structured triage carrying its authorities on the right.",
              VIOLET, "07")

shots = [
    (os.path.join(ROOT, "docs", "ppt_assets", "frame_60.png"), "01  ·  INTAKE",
     "Narrative and screenshot accepted together; the report pane stays empty until evidence is graded.", CYAN),
    (os.path.join(ROOT, "docs", "ppt_assets", "frame_140.png"), "02  ·  IN FLIGHT",
     "EasyOCR lifts the SMS text, the retriever pulls k=4 comparable cases, the critic gates the draft.", AMBER),
    (os.path.join(ROOT, "assets", "dashboard.png"), "03  ·  SOURCED OUTPUT",
     "Every step badged with its issuing authority — MITRE ATT&CK technique IDs, live source links, analyst reasoning.", GREEN),
]
IW, GAP = 3.90, 0.28
x = (13.333 - (3 * IW + 2 * GAP)) / 2
embedded = 0
for path, cap, body, col in shots:
    ih = IW * 0.625
    frame = rect(s, x - 0.055, 2.34 - 0.055, IW + 0.11, ih + 0.11,
                 fill=PANEL, line=col, lw=1.1, radius=0.05)
    if os.path.exists(path):
        s.shapes.add_picture(path, Inches(x), Inches(2.34),
                             width=Inches(IW), height=Inches(ih))
        embedded += 1
    else:
        fit(frame, [dict(t="[image missing]", size=11, color=DIM)], align=PP_ALIGN.CENTER)
    text(s, x, 2.34 + ih + 0.24, IW, 0.9, [
        dict(t=cap, size=9.5, bold=True, color=col, spc=1.8, space_after=6),
        dict(t=body, size=10, color=MUTED, line=1.3),
    ])
    x += IW + GAP

band = rect(s, 0.72, 6.28, 11.90, 0.52, fill=PANEL_2, line=STROKE, radius=0.14)
fit(band, [dict(t="4 similar cases matched   ·   MITRE ATT&CK M1017 / M1032 resolved with "
                  "source links   ·   post-OCR incident preserved verbatim for audit",
                size=10.5, bold=True, color=MUTED)], pad=0.18, align=PP_ALIGN.CENTER)


# ============================================================ 8 - CONCLUSION
s, y = canvas(prs, "07  ·  CONCLUSION & FUTURE WORK",
              "Verifiable triage, and what Phase II makes faster.",
              None, CYAN, "08")

a = rect(s, 0.72, 2.06, 5.72, 3.46, fill=PANEL, line=STROKE, radius=0.05)
rect(s, 0.72, 2.06, 5.72, 0.06, fill=GREEN, shape=MSO_SHAPE.RECTANGLE)
fit(a, [
    dict(t="PHASE  I  ·  ACHIEVED", size=9.5, bold=True, color=GREEN, spc=2.2, space_after=10),
    dict(t="Triage a cyber cell can defend.", size=20, bold=True, color=WHITE, line=1.08, space_after=11),
    dict(t="•  A 7-node LangGraph state machine replaces the linear chain, with a branch, a "
           "contradiction filter and a bounded revision loop.", size=10.5, color=MUTED, line=1.28, space_after=6),
    dict(t="•  Multimodal intake: typed narrative fused with screenshot OCR, sanitised of "
           "interface noise before it reaches the model.", size=10.5, color=MUTED, line=1.28, space_after=6),
    dict(t="•  100% of remediation steps resolve to a published authority — hallucinated "
           "guidance is architecturally unreachable.", size=10.5, color=MUTED, line=1.28, space_after=6),
    dict(t="•  Runs end to end on local hardware; no complaint text leaves the machine.",
         size=10.5, color=MUTED, line=1.28),
], pad=0.30, anchor=MSO_ANCHOR.TOP)
a.text_frame.margin_top = Inches(0.30)

b = rect(s, 6.90, 2.06, 5.72, 3.46, fill=PANEL, line=STROKE, radius=0.05)
rect(s, 6.90, 2.06, 5.72, 0.06, fill=CYAN, shape=MSO_SHAPE.RECTANGLE)
fit(b, [
    dict(t="PHASE  II  ·  NEXT", size=9.5, bold=True, color=CYAN, spc=2.2, space_after=10),
    dict(t="Optimising vector retrieval speed.", size=20, bold=True, color=WHITE, line=1.08, space_after=11),
    dict(t="•  Tune the ChromaDB HNSW index (ef_search / M) and profile recall against latency "
           "across the 300,999-record corpus.", size=10.5, color=MUTED, line=1.28, space_after=6),
    dict(t="•  Quantise and cache embeddings; batch and reuse query vectors to cut the retrieval "
           "leg of p95 latency.", size=10.5, color=MUTED, line=1.28, space_after=6),
    dict(t="•  Pre-filter by metadata before the similarity scan so the k=4 fetch searches a "
           "smaller, sharper candidate set.", size=10.5, color=MUTED, line=1.28, space_after=6),
    dict(t="•  Widen the cited playbook and evaluate on a larger held-out complaint set.",
         size=10.5, color=MUTED, line=1.28),
], pad=0.30, anchor=MSO_ANCHOR.TOP)
b.text_frame.margin_top = Inches(0.30)

close = rect(s, 0.72, 5.70, 11.90, 0.94, fill=CYAN, radius=0.08, alpha=0.10)
close.line.color.rgb = CYAN_D
close.line.width = Pt(1.0)
fit(close, [
    dict(t="A model can be persuaded to sound correct. A state machine can be built so that "
           "incorrect output has nowhere to go.",
         size=15, bold=True, color=CYAN, space_after=5),
    dict(t="Thank you  ·  Questions welcome", size=11, color=MUTED),
], pad=0.22, align=PP_ALIGN.CENTER)


prs.save(OUT)
print("Saved:", OUT)
print("Slides:", len(prs.slides._sldIdLst))
print("Dashboard images embedded:", embedded)
