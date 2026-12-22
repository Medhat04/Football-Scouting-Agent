"""Generate the MLOps Phase-1 presentation (16 slides, 13.33x7.5in, native shapes)."""
import math
from pptx import Presentation
from pptx.util import Inches, Pt, Emu
from pptx.dml.color import RGBColor
from pptx.enum.text import PP_ALIGN, MSO_ANCHOR
from pptx.enum.shapes import MSO_SHAPE, MSO_CONNECTOR
from pptx.oxml.ns import qn

OUT = r"D:\NU\Semester 7\MLOps\Project\Presentation - AI Football Scouting Agent v4.pptx"

# ---- palette (pitch green + lime accent) ----
DARK    = RGBColor(0x0D, 0x1B, 0x13)   # cover/closing background
DARKLN  = RGBColor(0x2E, 0x5B, 0x40)   # rings on dark
PRIMARY = RGBColor(0x14, 0x53, 0x2D)   # deep pitch green
PMID    = RGBColor(0x2E, 0x7D, 0x4F)   # mid green
ACCENT  = RGBColor(0x84, 0xCC, 0x16)   # lime (sparing)
TEXT    = RGBColor(0x1B, 0x2A, 0x20)
MUTED   = RGBColor(0x5F, 0x72, 0x66)
TINT    = RGBColor(0xED, 0xF6, 0xEF)   # light green tint
TINT2   = RGBColor(0xF5, 0xF9, 0xF6)   # lighter neutral
LINE    = RGBColor(0xCE, 0xDD, 0xD2)
WHITE   = RGBColor(0xFF, 0xFF, 0xFF)
DARKTXT = RGBColor(0xD9, 0xE6, 0xDD)   # body on dark
FONT = "Segoe UI"

W, H = 13.333, 7.5

prs = Presentation()
prs.slide_width, prs.slide_height = Inches(W), Inches(H)
prs.core_properties.title = "AI Football Scouting Agent — MLOps Phase 1"
prs.core_properties.author = "Ahmed Medhat, Ramez Emad, Abdulrahman Ismail, Omar Amr, Youssef Helmy"
BLANK = prs.slide_layouts[6]

def slide(bg=WHITE):
    s = prs.slides.add_slide(BLANK)
    s.background.fill.solid()
    s.background.fill.fore_color.rgb = bg
    return s

def _fill_tf(tf, paras, anchor=MSO_ANCHOR.TOP):
    """paras: list of dicts or list-of-runs; dict: {runs:[(text,size,color,bold)], align, space_after}"""
    tf.word_wrap = True
    tf.vertical_anchor = anchor
    first = True
    for p in paras:
        para = tf.paragraphs[0] if first else tf.add_paragraph()
        first = False
        para.alignment = p.get("align", PP_ALIGN.LEFT)
        if p.get("space_after") is not None:
            para.space_after = Pt(p["space_after"])
        if p.get("space_before") is not None:
            para.space_before = Pt(p["space_before"])
        for (t, sz, col, bold) in p["runs"]:
            r = para.add_run(); r.text = t
            r.font.name = FONT; r.font.size = Pt(sz)
            r.font.color.rgb = col; r.font.bold = bold

def txt(s, x, y, w, h, paras, anchor=MSO_ANCHOR.TOP):
    tb = s.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = tb.text_frame
    for m in ("margin_left", "margin_right", "margin_top", "margin_bottom"):
        setattr(tf, m, 0)
    _fill_tf(tf, paras, anchor)
    return tb

def box(s, x, y, w, h, fill=None, line=None, lw=1.0, round_=True, adj=None):
    shp = s.shapes.add_shape(
        MSO_SHAPE.ROUNDED_RECTANGLE if round_ else MSO_SHAPE.RECTANGLE,
        Inches(x), Inches(y), Inches(w), Inches(h))
    if adj is not None:
        try: shp.adjustments[0] = adj
        except Exception: pass
    if fill is None: shp.fill.background()
    else: shp.fill.solid(); shp.fill.fore_color.rgb = fill
    if line is None: shp.line.fill.background()
    else: shp.line.color.rgb = line; shp.line.width = Pt(lw)
    shp.shadow.inherit = False
    return shp

def boxtext(shp, paras, anchor=MSO_ANCHOR.MIDDLE):
    tf = shp.text_frame
    for m in ("margin_left", "margin_right", "margin_top", "margin_bottom"):
        setattr(tf, m, Emu(36000))
    _fill_tf(tf, paras, anchor)

def arrow(s, x1, y1, x2, y2, color=MUTED, w=1.75, dash=False):
    c = s.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, Inches(x1), Inches(y1), Inches(x2), Inches(y2))
    c.line.color.rgb = color; c.line.width = Pt(w)
    c.shadow.inherit = False
    ln = c.line._get_or_add_ln()
    if dash:
        ln.append(ln.makeelement(qn('a:prstDash'), {'val': 'dash'}))
    ln.append(ln.makeelement(qn('a:tailEnd'), {'type': 'triangle', 'w': 'med', 'h': 'med'}))
    return c

def header(s, kicker, title, title_size=28):
    txt(s, 0.5, 0.38, 12.33, 0.3,
        [{"runs": [(kicker, 12, PMID, True)]}])
    txt(s, 0.5, 0.68, 12.33, 0.62,
        [{"runs": [(title, title_size, TEXT, True)]}])

def notes(s, text):
    s.notes_slide.notes_text_frame.text = text

def bullet_rows(s, x, y, w, items, size=13.5, gap=0.34, glyph="\u25AA ", color=TEXT):
    for i, it in enumerate(items):
        txt(s, x, y + i * gap, w, gap,
            [{"runs": [(glyph, size, ACCENT if False else PMID, True), (it, size, color, False)]}])

# ============================================================ 1 · COVER
s = slide(DARK)
for (cx, cy, d, lw) in [(8.6, 1.1, 5.4, 1.6), (9.5, 2.0, 3.6, 1.0), (10.25, 2.75, 2.1, 0.75)]:
    ring = s.shapes.add_shape(MSO_SHAPE.OVAL, Inches(cx), Inches(cy), Inches(d), Inches(d))
    ring.fill.background(); ring.line.color.rgb = DARKLN; ring.line.width = Pt(lw)
    ring.shadow.inherit = False
txt(s, 0.8, 1.35, 8.5, 0.3, [{"runs": [("MLOPS COURSE PROJECT \u00b7 PHASE 1", 13, ACCENT, True)]}])
txt(s, 0.8, 1.75, 9.6, 1.9,
    [{"runs": [("AI Football Scouting Agent", 47, WHITE, True)], "space_after": 6},
     {"runs": [("Player recruitment, run on a full MLOps pipeline", 20, RGBColor(0xA9, 0xC4, 0xB1), False)]}])
txt(s, 0.8, 4.15, 9.2, 1.3,
    [{"runs": [("An LLM + RAG assistant that turns real match-event data into ranked, "
               "evidence-backed player shortlists \u2014 with testing, CI/CD, containerization "
               "and experiment tracking around it.", 15, DARKTXT, False)]}])
txt(s, 0.8, 5.75, 11.7, 0.4,
    [{"runs": [("Ahmed Medhat  \u00b7  Ramez Emad  \u00b7  Abdulrahman Ismail  \u00b7  Omar Amr  \u00b7  Youssef Helmy",
                13.5, WHITE, True)]}])
txt(s, 0.8, 6.25, 10.5, 0.35,
    [{"runs": [("MVP scope: all positions \u2014 GK \u00b7 DEF \u00b7 MID \u00b7 FWD, role branching in-app  \u00b7  StatsBomb Open Data  \u00b7  October 2026",
                12, RGBColor(0x8A, 0xA3, 0x93), False)]}])
notes(s, "Introduce the team and the one-line pitch: a web assistant that ranks real players for scouts, wrapped in a complete MLOps loop. Mention scope up front: four position groups - goalkeeper, defense, midfield, attack - each branching into specialized role profiles inside the app.")

# ============================================================ 2 · PROBLEM
s = slide()
header(s, "01 \u00b7 PROBLEM", "Scouting drowns in data, starves for attention")
cards = [
    ("SCALE", "Thousands of professionals play in hundreds of leagues worldwide. No scouting network can watch more than a fraction of them."),
    ("BIAS", "Attention concentrates on famous leagues. Equally good players elsewhere are systematically mispriced or missed entirely."),
    ("BLIND SPOTS", "Clubs without big scouting budgets rely on word of mouth and highlight reels instead of systematic, evidence-based search."),
]
for i, (lab, body) in enumerate(cards):
    x = 0.5 + i * 4.15
    c = box(s, x, 1.75, 3.94, 3.0, fill=TINT2, line=LINE, lw=1.0)
    boxtext(c, [
        {"runs": [(lab, 19, PRIMARY, True)], "space_after": 8},
        {"runs": [(body, 13.5, TEXT, False)]}], anchor=MSO_ANCHOR.TOP)
band = box(s, 0.5, 5.35, 12.33, 1.15, fill=TINT)
boxtext(band, [{"runs": [("The cost of a miss is real: an undervalued player signed elsewhere is a multi-million-euro mistake.",
                          17, PRIMARY, True)], "align": PP_ALIGN.CENTER}])
notes(s, "Three problems: scale, bias, no tooling. Land the closing line: missing a cheap player who becomes great is an expensive error. This is a search-and-evidence problem, not just a modeling one.")

# ============================================================ 3 · SOLUTION
s = slide()
header(s, "02 \u00b7 SOLUTION", "One assistant, three jobs")
flow = [
    ("Scout's request", "in plain language", 1.8, TINT2, LINE, TEXT),
    ("UNDERSTAND", "LLM extracts position, priorities, age filter", 2.65, PRIMARY, PRIMARY, WHITE),
    ("COMPUTE", "deterministic weighted scoring on per-90 stats", 2.65, PRIMARY, PRIMARY, WHITE),
    ("EXPLAIN", "LLM writes the report; RAG adds tactical context", 2.65, PRIMARY, PRIMARY, WHITE),
    ("Ranked shortlist", "+ evidence-backed report", 1.8, TINT2, LINE, TEXT),
]
x = 0.5
xs = []
for (lab, sub, w0, f, l, tc) in flow:
    c = box(s, x, 1.95, w0, 1.45, fill=f, line=l, lw=1.0)
    boxtext(c, [
        {"runs": [(lab, 14.5, tc, True)], "align": PP_ALIGN.CENTER, "space_after": 3},
        {"runs": [(sub, 11.5, tc if f == PRIMARY else MUTED, False)], "align": PP_ALIGN.CENTER}])
    xs.append((x, w0)); x += w0 + 0.19
for i in range(4):
    x1 = xs[i][0] + xs[i][1]; x2 = xs[i + 1][0]
    arrow(s, x1 + 0.02, 2.67, x2 - 0.02, 2.67, color=PMID)
chip = box(s, 0.5, 3.95, 12.33, 0.66, fill=TINT)
boxtext(chip, [{"runs": [("Golden rule \u2014 ", 14, PRIMARY, True),
                         ("the LLM never invents a number. Every stat in every report comes from the data via tools.",
                          14, TEXT, False)], "align": PP_ALIGN.CENTER}])
txt(s, 0.5, 5.0, 12.33, 0.3,
    [{"runs": [("WHAT THE SCOUT SEES", 12, PMID, True)]}])
funcs = ["Search & filter", "Talent ranking", "Player comparison", "Scouting report", "System status"]
for i, f in enumerate(funcs):
    c = box(s, 0.5 + i * 2.5, 5.4, 2.3, 0.55, fill=WHITE, line=LINE, lw=1.0, adj=0.3)
    boxtext(c, [{"runs": [(f, 12.5, TEXT, False)], "align": PP_ALIGN.CENTER}])
txt(s, 0.5, 6.5, 12.33, 0.3,
    [{"runs": [("Ships as a web app: Streamlit UI \u2192 FastAPI \u2192 engine & agent.", 12, MUTED, False)]}])
notes(s, "The product in one picture: understand (LLM), compute (deterministic scoring), explain (LLM + RAG). Emphasize the golden rule - it is our hallucination defense and a design decision, not an afterthought.")

# ============================================================ 4 · SCOPE
s = slide()
header(s, "03 \u00b7 SCOPE", "MVP in six weeks \u2014 sharp on purpose")
p1 = box(s, 0.5, 1.7, 12.33, 4.6, fill=TINT, line=None)
txt(s, 0.85, 1.98, 11.6, 0.35, [{"runs": [("MVP \u2014 WEEKS 1\u20136", 15, PRIMARY, True)]}])
bullet_rows(s, 0.85, 2.85, 5.6, [
    "All positions \u2014 4 groups: GK \u00b7 DEF \u00b7 MID \u00b7 FWD, branching into role profiles in-app",
    "Real per-90 stats aggregated from StatsBomb events",
    "Interpretable weighted scoring \u2014 no black box",
], gap=0.85, size=14)
bullet_rows(s, 6.95, 2.85, 5.6, [
    "LLM agent with tools + RAG-grounded reports",
    "FastAPI backend + Streamlit dashboard",
    "Full MLOps loop: tests, CI/CD, Docker, deploy, tracking",
], gap=0.85, size=14)
txt(s, 0.5, 6.55, 12.33, 0.35,
    [{"runs": [("If time runs short, we cut features \u2014 never tests, integration, or deployment.", 13, PRIMARY, True)]}])
notes(s, "Scope discipline: four position groups with role-specific branching inside the app (goalkeeper deliberately compact). All six commitments land inside the six weeks; deeper ideas live on the risks-and-roadmap slide. The bottom line is our priority rule under schedule pressure.")

# ============================================================ 5 · DATASET
s = slide()
header(s, "04 \u00b7 DATA", "Real match events, aggregated by our pipeline")
steps = [
    ("StatsBomb Open Data", "Millions of tagged match events \u2014 passes, tackles, pressures, duels \u2014 from real competitions."),
    ("Our data pipeline", "Clean \u00b7 deduplicate \u00b7 compute per-player, per-90 statistics \u00b7 DVC-versioned at every step."),
    ("Player table", "One row per player: tackles/90, interceptions/90, pass success %, progression, minutes. Filter: \u2265 900 min, pooled per role."),
]
for i, (lab, body) in enumerate(steps):
    x = 0.5 + i * 4.15
    c = box(s, x, 1.8, 3.94, 3.15, fill=WHITE if i != 1 else TINT, line=LINE if i != 1 else PRIMARY, lw=1.0)
    boxtext(c, [
        {"runs": [(lab, 15.5, PRIMARY, True)], "space_after": 6},
        {"runs": [(body, 12.5, TEXT, False)]}], anchor=MSO_ANCHOR.TOP)
for i in range(2):
    arrow(s, 0.5 + (i + 1) * 4.15 - 0.21 + 0.01, 3.37, 0.5 + (i + 1) * 4.15 - 0.01, 3.37, color=PMID, w=2.0)
band = box(s, 0.5, 5.4, 12.33, 0.85, fill=TINT)
boxtext(band, [{"runs": [("Every snapshot: schema-validated \u00b7 deduplicated \u00b7 per-90 normalized \u00b7 DVC-versioned \u00b7 covered by data-quality tests.",
                          13.5, PRIMARY, True)], "align": PP_ALIGN.CENTER}])
txt(s, 0.5, 6.55, 12.33, 0.35,
    [{"runs": [("Source: StatsBomb Open Data \u2014 github.com/statsbomb/open-data (open license).", 12, MUTED, False)]}])
notes(s, "StatsBomb is event-level, so the aggregation work IS our data pipeline - a real engineering deliverable. The player table is the contract every other component consumes, and the band shows the quality guarantees wrapped around every snapshot of it.")

# ============================================================ 6 · AI APPROACH
s = slide()
header(s, "05 \u00b7 AI APPROACH", "LLM handles language. Code handles math.")
req = box(s, 0.9, 2.0, 2.5, 1.2, fill=TINT2, line=LINE, lw=1.0)
boxtext(req, [{"runs": [("Scout request", 14, TEXT, True)], "align": PP_ALIGN.CENTER, "space_after": 2},
              {"runs": [("\u201cyoung ball-winning DM\u201d", 11.5, MUTED, False)], "align": PP_ALIGN.CENTER}])
llm = box(s, 4.9, 2.0, 3.2, 1.2, fill=PRIMARY, line=None)
boxtext(llm, [{"runs": [("LLM (via API)", 14.5, WHITE, True)], "align": PP_ALIGN.CENTER, "space_after": 2},
              {"runs": [("understands & explains", 11.5, RGBColor(0xB9, 0xD8, 0xC2), False)], "align": PP_ALIGN.CENTER}])
rep = box(s, 9.7, 2.0, 2.8, 1.2, fill=TINT2, line=LINE, lw=1.0)
boxtext(rep, [{"runs": [("Scouting report", 14, TEXT, True)], "align": PP_ALIGN.CENTER, "space_after": 2},
              {"runs": [("numbers + reasons + citations", 11.5, MUTED, False)], "align": PP_ALIGN.CENTER}])
arrow(s, 3.42, 2.6, 4.88, 2.6, color=PMID, w=2.0)
arrow(s, 8.12, 2.6, 9.68, 2.6, color=PMID, w=2.0)
panel = box(s, 0.5, 3.85, 12.33, 2.35, fill=TINT, line=None)
txt(s, 0.8, 4.0, 11.8, 0.3,
    [{"runs": [("GROUNDED COMPUTATION LAYER \u2014 no hallucination possible here", 12.5, PRIMARY, True)]}])
gboxes = [
    ("Agent tools", "search \u00b7 rank \u00b7 compare \u00b7 retrieve"),
    ("Ranking engine", "weighted per-90 scoring, deterministic"),
    ("Player table", "per-90 stats, versioned with DVC"),
    ("RAG store", "tactics docs \u2192 embeddings \u2192 ChromaDB"),
]
for i, (lab, sub) in enumerate(gboxes):
    x = 0.8 + i * 3.0
    c = box(s, x, 4.45, 2.8, 1.45, fill=WHITE, line=LINE, lw=1.0)
    boxtext(c, [{"runs": [(lab, 13.5, PRIMARY, True)], "align": PP_ALIGN.CENTER, "space_after": 3},
                {"runs": [(sub, 11.5, TEXT, False)], "align": PP_ALIGN.CENTER}])
arrow(s, 6.5, 3.22, 6.5, 3.83, color=PMID, w=2.0)
arrow(s, 11.1, 3.83, 11.1, 3.22, color=PMID, w=2.0)
txt(s, 6.62, 3.3, 1.6, 0.3, [{"runs": [("calls", 12, MUTED, False)]}])
txt(s, 9.2, 3.3, 1.85, 0.3, [{"runs": [("evidence", 12, MUTED, False)], "align": PP_ALIGN.RIGHT}])
txt(s, 0.5, 6.55, 12.33, 0.35,
    [{"runs": [("Verification step: every number in the report is checked against tool outputs before the scout sees it.",
                12.5, PRIMARY, True)]}])
notes(s, "Key architectural decision: the LLM is the language interface only. All numbers come from the deterministic layer via tools, and a verification step checks claims before delivery. This is how we control hallucinations.")

# ============================================================ 7 · ARCHITECTURE
s = slide()
header(s, "06 \u00b7 ARCHITECTURE", "System architecture")
def zone(x, w, label):
    z = box(s, x, 1.55, w, 4.05, fill=TINT2, line=LINE, lw=1.0, adj=0.05)
    txt(s, x + 0.25, 1.68, w - 0.5, 0.3, [{"runs": [(label, 12.5, PMID, True)]}])
zone(0.5, 3.6, "DATA")
zone(4.35, 4.4, "SERVICE")
zone(9.0, 3.83, "INTERFACE & KNOWLEDGE")
def cbox(x, y, w, h, lab, sub, dark=False):
    c = box(s, x, y, w, h, fill=PRIMARY if dark else WHITE, line=None if dark else LINE, lw=1.0)
    boxtext(c, [{"runs": [(lab, 13, WHITE if dark else PRIMARY, True)], "align": PP_ALIGN.CENTER, "space_after": 2},
                {"runs": [(sub, 11, RGBColor(0xB9, 0xD8, 0xC2) if dark else MUTED, False)], "align": PP_ALIGN.CENTER}])
    return c
cbox(0.75, 2.15, 3.1, 0.85, "StatsBomb JSON", "open match-event data")
cbox(0.75, 3.25, 3.1, 0.85, "Data pipeline", "clean \u00b7 aggregate \u00b7 DVC")
cbox(0.75, 4.35, 3.1, 0.85, "Player store", "SQLite / Parquet")
arrow(s, 2.3, 3.0, 2.3, 3.23, color=PMID, w=1.6)
arrow(s, 2.3, 4.1, 2.3, 4.33, color=PMID, w=1.6)
cbox(4.6, 2.15, 3.9, 0.85, "FastAPI", "REST \u00b7 Pydantic validation", dark=True)
cbox(4.6, 3.25, 3.9, 0.85, "Ranking engine", "weighted per-90 scoring")
cbox(4.6, 4.35, 3.9, 0.85, "Agent \u00b7 LangGraph", "LLM + tools workflow")
arrow(s, 6.55, 3.0, 6.55, 3.23, color=PMID, w=1.6)
arrow(s, 6.55, 4.1, 6.55, 4.33, color=PMID, w=1.6)
cbox(9.25, 2.15, 3.33, 0.85, "Streamlit UI", "6 dashboard pages")
cbox(9.25, 3.25, 3.33, 0.85, "ChromaDB", "RAG vector store")
cbox(9.25, 4.35, 3.33, 0.85, "MLflow", "experiments & runs")
arrow(s, 9.23, 2.57, 8.52, 2.57, color=PMID, w=1.6)          # UI -> API
arrow(s, 9.23, 4.77, 8.52, 4.77, color=PMID, w=1.6)          # Chroma -> Agent
arrow(s, 3.87, 4.77, 4.58, 3.67, color=PMID, w=1.6)          # store -> ranking
rail = ["GitHub\nbranches + PRs", "GitHub Actions\nCI: tests \u00b7 CD: build", "Docker\nimage per service",
        "Render / HF Spaces\nrunning app"]
for i, t in enumerate(rail):
    ch = s.shapes.add_shape(MSO_SHAPE.CHEVRON, Inches(0.5 + i * 3.07), Inches(5.85), Inches(3.1), Inches(0.95))
    ch.fill.solid(); ch.fill.fore_color.rgb = PRIMARY if i in (1, 3) else PMID
    ch.line.fill.background(); ch.shadow.inherit = False
    boxtext(ch, [{"runs": [(t.split("\n")[0], 12.5, WHITE, True)], "align": PP_ALIGN.CENTER, "space_after": 1},
                 {"runs": [(t.split("\n")[1], 10.5, RGBColor(0xD5, 0xE8, 0xDA), False)], "align": PP_ALIGN.CENTER}])
txt(s, 0.5, 7.0, 12.33, 0.3,
    [{"runs": [("Feedback loop: logs & experiment results \u2192 new data version \u2192 retrain weights \u2192 redeploy.",
                12, MUTED, False)]}])
notes(s, "Walk left to right: data becomes a versioned player table; the service layer (API, ranking, agent) consumes it; the right column is what the user touches plus knowledge and tracking. The bottom rail is the delivery path: GitHub to Actions to Docker to a live URL.")

# ============================================================ 8 · WORKFLOW
s = slide()
header(s, "07 \u00b7 WORKFLOW", "One scouting request, seven controlled steps")
steps = [
    ("Receive", "scout writes the request in plain language"),
    ("Understand", "LLM extracts position, priorities, age filter"),
    ("Search & rank", "tools query the table; scoring ranks candidates"),
    ("Retrieve", "RAG pulls tactical context with sources"),
    ("Draft", "LLM writes ranking, reasons, comparisons"),
    ("Verify", "every number checked against tool outputs"),
    ("Deliver", "shortlist + cited report in the dashboard"),
]
def stepcard(x, y, n, lab, sub, w=2.9):
    c = box(s, x, y, w, 1.75, fill=WHITE, line=LINE, lw=1.0)
    circ = s.shapes.add_shape(MSO_SHAPE.OVAL, Inches(x + 0.18), Inches(y + 0.18), Inches(0.5), Inches(0.5))
    circ.fill.solid(); circ.fill.fore_color.rgb = PRIMARY; circ.line.fill.background(); circ.shadow.inherit = False
    boxtext(circ, [{"runs": [(str(n), 14, WHITE, True)], "align": PP_ALIGN.CENTER}])
    txt(s, x + 0.82, y + 0.24, w - 0.95, 0.4, [{"runs": [(lab, 14, PRIMARY, True)]}])
    txt(s, x + 0.18, y + 0.85, w - 0.36, 0.8, [{"runs": [(sub, 12, TEXT, False)]}])
for i in range(4):
    stepcard(0.5 + i * 3.11, 1.75, i + 1, *steps[i])
    if i < 3:
        arrow(s, 0.5 + i * 3.11 + 2.92, 2.62, 0.5 + (i + 1) * 3.11 - 0.02, 2.62, color=PMID)
arrow(s, 11.35, 3.52, 11.35, 4.12, color=PMID)
for i in range(3):
    stepcard(2.05 + i * 3.11, 4.15, i + 5, *steps[i + 4])
    if i < 2:
        arrow(s, 2.05 + i * 3.11 + 2.92, 5.02, 2.05 + (i + 1) * 3.11 - 0.02, 5.02, color=PMID)
txt(s, 0.5, 6.35, 12.33, 0.35,
    [{"runs": [("Implemented as a LangGraph workflow \u2014 a fixed route with tool calls, not a free-roaming agent.",
                12.5, PRIMARY, True)]}])
notes(s, "This is the LangGraph workflow: seven steps, fixed order. Steps 3 and 4 are pure retrieval/computation; step 6 is the anti-hallucination gate. Fixed route = predictable, testable behavior.")

# ============================================================ 9 · MLOPS LOOP
s = slide()
header(s, "08 \u00b7 MLOps PIPELINE", "The pipeline around the product")
loop = [
    ("Pull request", "feature branch + review", "GitHub"),
    ("CI gate", "lint \u00b7 unit \u00b7 integration tests", "Actions + pytest"),
    ("Merge to main", "protected branch", "GitHub"),
    ("CD \u2014 build & push", "image per service", "Actions + Docker"),
    ("Deploy", "public URL, env secrets", "Render / HF Spaces"),
    ("Run & track", "logs \u00b7 runs \u00b7 metrics", "MLflow"),
]
for i, (lab, sub, tool) in enumerate(loop):
    x = 0.5 + i * 2.06
    c = box(s, x, 2.1, 1.9, 1.5, fill=PRIMARY if i in (1, 4) else TINT2,
            line=None if i in (1, 4) else LINE, lw=1.0)
    boxtext(c, [{"runs": [(lab, 12.5, WHITE if i in (1, 4) else PRIMARY, True)], "align": PP_ALIGN.CENTER, "space_after": 3},
                {"runs": [(sub, 10.5, RGBColor(0xD5, 0xE8, 0xDA) if i in (1, 4) else MUTED, False)], "align": PP_ALIGN.CENTER}])
    txt(s, x, 3.7, 1.9, 0.3, [{"runs": [(tool, 11.5, PMID, True)], "align": PP_ALIGN.CENTER}])
    if i < 5:
        arrow(s, x + 1.91, 2.85, x + 2.05, 2.85, color=PMID, w=1.6)
arrow(s, 11.45, 3.6, 11.45, 4.5, color=PMID, w=1.6, dash=True)
arrow(s, 11.45, 4.5, 1.45, 4.5, color=PMID, w=1.6, dash=True)
arrow(s, 1.45, 4.5, 1.45, 3.62, color=PMID, w=1.6, dash=True)
txt(s, 3.0, 4.62, 7.0, 0.35,
    [{"runs": [("drift \u00b7 new data \u00b7 better weights \u2192 next iteration", 12.5, PRIMARY, True)],
      "align": PP_ALIGN.CENTER}])
guarantees = [
    ("CI gate", "nothing untested reaches main"),
    ("CD", "every merge ships automatically"),
    ("Tracking", "every experiment is comparable & reproducible"),
]
for i, (g, d) in enumerate(guarantees):
    c = box(s, 0.5 + i * 4.15, 5.35, 3.94, 1.0, fill=TINT)
    boxtext(c, [{"runs": [(g + " \u2014 ", 13.5, PRIMARY, True), (d, 13.5, TEXT, False)], "align": PP_ALIGN.CENTER}])
notes(s, "The MLOps loop: PR, CI gate, merge, CD build+deploy, run and track, then feedback. Each stage has a named tool and a guarantee. The dashed arrow is the iteration path - new data or better weights restart the loop.")

# ============================================================ 10 · TOOLS TABLE
s = slide()
header(s, "09 \u00b7 TOOLS & TECHNOLOGIES", "Chosen for a reason")
rows = [
    ("Tool", "Job", "Why we picked it"),
    ("Python + pandas", "data wrangling + scoring", "team fluency; fastest path on tabular data"),
    ("LangChain + LangGraph", "agent + tools wiring", "standard framework; controllable graph, not a free-roaming agent"),
    ("LLM via API", "understand & explain", "language skill with zero training cost"),
    ("ChromaDB", "vector store for RAG", "embedded, zero-ops, free"),
    ("FastAPI", "backend service", "async, Pydantic validation, auto OpenAPI docs"),
    ("Streamlit", "web dashboard", "credible UI in pure Python"),
    ("pytest", "testing", "the safety net that gates CI"),
    ("GitHub + Actions", "version control + CI/CD", "one home for code, reviews and automation"),
    ("Docker", "containerization", "identical local and production environments"),
    ("MLflow + DVC", "tracking + data versioning", "every run comparable; every dataset recoverable"),
]
tbl = s.shapes.add_table(len(rows), 3, Inches(0.5), Inches(1.5), Inches(12.33), Inches(5.3)).table
tbl.columns[0].width = Inches(3.1); tbl.columns[1].width = Inches(3.1); tbl.columns[2].width = Inches(6.13)
for r, row in enumerate(rows):
    tbl.rows[r].height = Inches(0.46)
    for c_i, val in enumerate(row):
        cell = tbl.cell(r, c_i)
        cell.fill.solid()
        cell.fill.fore_color.rgb = PRIMARY if r == 0 else (WHITE if r % 2 == 1 else TINT2)
        cell.margin_left = Inches(0.12); cell.margin_right = Inches(0.08)
        cell.margin_top = Inches(0.03); cell.margin_bottom = Inches(0.03)
        cell.vertical_anchor = MSO_ANCHOR.MIDDLE
        tf = cell.text_frame; tf.word_wrap = True
        p = tf.paragraphs[0]
        run = p.add_run(); run.text = val
        run.font.name = FONT
        run.font.size = Pt(12.5 if r else 13)
        run.font.bold = (r == 0)
        run.font.color.rgb = WHITE if r == 0 else TEXT
notes(s, "Ten deliberate choices. If asked why no Kubernetes or Postgres: the stack is sized for a 6-week MVP - we add infrastructure only when a real need appears.")

# ============================================================ 11 · IMPLEMENTATION
s = slide()
header(s, "10 \u00b7 IMPLEMENTATION PLAN", "Every practice, done concretely")
cards = [
    ("Version control", "feature branches \u00b7 pull-request review \u00b7 protected main branch"),
    ("Testing", "unit tests per module \u00b7 API contract tests \u00b7 answer-quality tests \u00b7 \u2265 80% coverage"),
    ("CI / CD", "Actions on every PR (lint + tests, blocking) \u00b7 merge auto-builds & deploys"),
    ("Containerization", "Docker image per service \u00b7 docker-compose: local equals production"),
    ("Deployment", "Render / HF Spaces free tier \u00b7 public URL \u00b7 secrets via environment"),
    ("Monitoring", "structured request logs \u00b7 scheduled drift check on player-table stats"),
]
for i, (lab, body) in enumerate(cards):
    x = 0.5 + (i % 3) * 4.15; y = 1.75 + (i // 3) * 2.45
    c = box(s, x, y, 3.94, 2.2, fill=TINT2, line=LINE, lw=1.0)
    boxtext(c, [
        {"runs": [(lab, 15.5, PRIMARY, True)], "space_after": 6},
        {"runs": [(body, 12.5, TEXT, False)]}], anchor=MSO_ANCHOR.TOP)
txt(s, 0.5, 6.6, 12.33, 0.35,
    [{"runs": [("Each member writes the tests for their own module \u2014 quality is owned, not assigned to one person.",
                12.5, PRIMARY, True)]}])
notes(s, "Map each rubric practice to one concrete behavior. Stress the last line: testing is distributed - the data owner tests the pipeline, the agent owner tests answer quality, and so on.")

# ============================================================ 12 · EVALUATION
s = slide()
header(s, "11 \u00b7 EVALUATION", "Measured honestly, where it can be measured")
rows = [
    ("Layer", "Metric", "Target / note"),
    ("Ranking quality", "agreement with expert baseline + weight-sensitivity analysis", "consistent, explainable order \u2014 no fake ground truth"),
    ("Shortlist (if labels built)", "Precision@K on a labeled test set", "reported only if we actually build labels"),
    ("RAG retrieval", "relevance on a fixed question set", "\u2265 80% top-3 relevant (target)"),
    ("LLM reports", "% of claims backed by tool output \u00b7 citation accuracy", "100% of numbers traceable"),
    ("System", "p95 latency \u00b7 uptime \u00b7 test coverage", "< 300 ms \u00b7 stable demo \u00b7 \u2265 80%"),
    ("Process", "CI pass rate \u00b7 deploy frequency \u00b7 reproducibility", "green main \u00b7 ships on merge \u00b7 one-command rerun"),
]
tbl = s.shapes.add_table(len(rows), 3, Inches(0.5), Inches(1.5), Inches(12.33), Inches(4.5)).table
tbl.columns[0].width = Inches(2.9); tbl.columns[1].width = Inches(5.3); tbl.columns[2].width = Inches(4.13)
for r, row in enumerate(rows):
    tbl.rows[r].height = Inches(0.52)
    for c_i, val in enumerate(row):
        cell = tbl.cell(r, c_i)
        cell.fill.solid()
        cell.fill.fore_color.rgb = PRIMARY if r == 0 else (WHITE if r % 2 == 1 else TINT2)
        cell.margin_left = Inches(0.12); cell.margin_right = Inches(0.08)
        cell.margin_top = Inches(0.03); cell.margin_bottom = Inches(0.03)
        cell.vertical_anchor = MSO_ANCHOR.MIDDLE
        tf = cell.text_frame; tf.word_wrap = True
        run = tf.paragraphs[0].add_run(); run.text = val
        run.font.name = FONT; run.font.size = Pt(12.5 if r else 13)
        run.font.bold = (r == 0 or c_i == 0)
        run.font.color.rgb = WHITE if r == 0 else TEXT
band = box(s, 0.5, 6.3, 12.33, 0.75, fill=TINT)
boxtext(band, [{"runs": [("Expected result: a defensible, reproducible shortlist \u2014 with limitations stated, not hidden.",
                          14, PRIMARY, True)], "align": PP_ALIGN.CENTER}])
notes(s, "Honesty is the design principle: no Precision@K without ground truth, LLM reports measured by claim traceability, system and process metrics included. The band is the message we want the grader to remember.")

# ============================================================ 13 · CHALLENGES & FUTURE
s = slide()
header(s, "12 \u00b7 RISKS & ROADMAP", "What can go wrong, what comes next")
p1 = box(s, 0.5, 1.7, 6.0, 4.7, fill=WHITE, line=LINE, lw=1.0)
txt(s, 0.85, 1.95, 5.4, 0.35, [{"runs": [("CHALLENGES & LIMITATIONS", 14, PRIMARY, True)]}])
bullet_rows(s, 0.85, 2.5, 5.45, [
    "Aggregating events \u2192 per-player stats is real engineering work",
    "No ground truth for the \u2018perfect\u2019 ranking \u2192 we compare against baselines",
    "LLMs can hallucinate \u2192 tool-only numbers + claim verification",
    "Free-tier hosting cold starts \u2192 local docker-compose demo as backup",
    "LLM API cost discipline \u2192 cache tool outputs, cap requests",
], gap=0.62, size=13)
p2 = box(s, 6.85, 1.7, 5.98, 4.7, fill=TINT, line=None)
txt(s, 7.2, 1.95, 5.4, 0.35, [{"runs": [("FUTURE IMPROVEMENTS", 14, PMID, True)]}])
bullet_rows(s, 7.2, 2.5, 5.4, [
    "Deeper role variants (inverted wing-back, false nine)",
    "Train an ML ranking model once labels accumulate",
    "Automated retraining + drift triggers",
    "Richer knowledge base, user accounts",
    "Live / in-game data feeds",
], gap=0.62, size=13)
txt(s, 0.5, 6.65, 12.33, 0.35,
    [{"runs": [("Every limitation above has a mitigation we have already planned for.", 12.5, PRIMARY, True)]}])
notes(s, "Left: risks each paired with its mitigation. Right: future work, clearly separated from the 6-week scope - exactly what the rubric asks us to distinguish.")

# ============================================================ 14 · TEAM
s = slide()
header(s, "13 \u00b7 TEAM", "Five owners, one pipeline \u2014 equal load by design")
team = [
    ("Ahmed Medhat", "Data & Football Domain",
     ["StatsBomb pipeline + DVC", "role profiles + data dictionary", "per-90 stats + position tagging"]),
    ("Ramez Emad", "Ranking & Evaluation",
     ["weighted scoring engine", "comparison + sensitivity", "evaluation + MLflow"]),
    ("Abdulrahman Ismail", "Agent & RAG",
     ["LangGraph + tools + LLM", "ChromaDB retrieval", "answer-quality tests"]),
    ("Omar Amr", "API, UI & Integration",
     ["FastAPI contracts", "Streamlit dashboard", "integration tests + demo"]),
    ("Youssef Helmy", "MLOps & Platform",
     ["CI/CD + Docker", "deployment + secrets", "monitoring + drift check"]),
]
for i, (name, role, items) in enumerate(team):
    x = 0.5 + i * 2.51
    c = box(s, x, 1.75, 2.28, 3.7, fill=TINT2, line=LINE, lw=1.0)
    boxtext(c, [
        {"runs": [(name, 13.5, TEXT, True)], "align": PP_ALIGN.CENTER, "space_after": 2},
        {"runs": [(role, 11, PMID, True)], "align": PP_ALIGN.CENTER, "space_after": 10},
        *[{"runs": [("\u25AA ", 10.5, PMID, True), (it, 10.5, TEXT, False)],
           "space_after": 6} for it in items]], anchor=MSO_ANCHOR.TOP)
txt(s, 0.5, 5.75, 12.33, 0.75,
    [{"runs": [("Everyone tests their own module \u00b7 reviews rotate weekly \u00b7 each week a different member explains the "
               "architecture \u00b7 the final demo is split five ways.", 13.5, PRIMARY, True)]}])
notes(s, "Five owners, five subsystems. Ahmed is the football-domain owner: the event-to-metric mapping, role profiles and data dictionary are football decisions, not just code. Youssef owns the delivery platform. The bottom line is our team-understanding rule set - it directly addresses the rubric's requirement that every member can explain the whole workflow.")

# ============================================================ 15 · TIMELINE
s = slide()
header(s, "14 \u00b7 TIMELINE", "Six weeks, six gates")
weeks = [
    ("W1", "Dataset gate", "StatsBomb audit \u00b7 repo + CI setup \u00b7 scope frozen"),
    ("W2", "Ranking gate", "data pipeline \u00b7 scoring v1 \u2014 midfield line first"),
    ("W3", "AI gate", "RAG store \u00b7 agent tools \u00b7 LangGraph \u00b7 all role profiles"),
    ("W4", "Integration gate", "FastAPI wiring \u00b7 end-to-end path works"),
    ("W5", "Delivery gate", "Streamlit complete \u00b7 Docker \u00b7 deployed"),
    ("W6", "Release gate", "evaluation \u00b7 fixes \u00b7 demo + documentation"),
]
for i, (wk, gate, desc) in enumerate(weeks):
    x = 0.5 + i * 2.06
    ch = s.shapes.add_shape(MSO_SHAPE.CHEVRON, Inches(x), Inches(1.8), Inches(2.12), Inches(0.95))
    ch.fill.solid(); ch.fill.fore_color.rgb = PRIMARY if i % 2 == 0 else PMID
    ch.line.fill.background(); ch.shadow.inherit = False
    boxtext(ch, [{"runs": [(wk + " \u00b7 " + gate, 12.5, WHITE, True)], "align": PP_ALIGN.CENTER}])
    txt(s, x + 0.1, 2.95, 1.85, 1.9, [{"runs": [(desc, 12, TEXT, False)]}])
txt(s, 0.5, 5.3, 12.33, 0.7,
    [{"runs": [("A gate not passed = scope is cut \u2014 never quality, never integration.", 15, PRIMARY, True)]}])
txt(s, 0.5, 6.1, 12.33, 0.6,
    [{"runs": [("Load per member is balanced: heavy weeks differ per role (data early, platform late) \u2014 "
               "every week all four have work, no one idles.", 12.5, MUTED, False)]}])
notes(s, "Six one-week sprints, each ending in a gate. Explain the load-balancing logic: the data owner is heavy in weeks 1-2, the platform owner in weeks 4-5 - so the team total stays even every week.")

# ============================================================ 16 · CLOSING
s = slide(DARK)
for (cx, cy, d, lw) in [(-1.6, 3.4, 5.0, 1.4), (-0.7, 4.3, 3.2, 0.9)]:
    ring = s.shapes.add_shape(MSO_SHAPE.OVAL, Inches(cx), Inches(cy), Inches(d), Inches(d))
    ring.fill.background(); ring.line.color.rgb = DARKLN; ring.line.width = Pt(lw)
    ring.shadow.inherit = False
txt(s, 1.6, 2.3, 10.2, 1.0, [{"runs": [("Thank you", 50, WHITE, True)]}])
txt(s, 1.6, 3.5, 10.2, 0.9,
    [{"runs": [("Questions welcome \u2014 every member can walk you through any part of the pipeline.",
                17, DARKTXT, False)]}])
txt(s, 1.6, 5.3, 10.2, 0.4,
    [{"runs": [("Ahmed Medhat \u00b7 Ramez Emad \u00b7 Abdulrahman Ismail \u00b7 Omar Amr", 13.5, WHITE, True)]}])
txt(s, 1.6, 5.8, 10.2, 0.35,
    [{"runs": [("AI Football Scouting Agent \u00b7 MLOps \u00b7 Phase 1 \u2014 October 2026", 12,
                RGBColor(0x8A, 0xA3, 0x93), False)]}])
notes(s, "Close by offering depth: architecture, MLOps loop, or evaluation - any member can take the question.")

prs.save(OUT)
print("Saved:", OUT, "| slides:", len(prs.slides.__iter__.__self__._sldIdLst))
