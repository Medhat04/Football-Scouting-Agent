"""Build the LTR English proposal docx (compact 10-section version + architecture figure)."""
from docx import Document
from docx.shared import Pt, Cm, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_LINE_SPACING
from docx.oxml.ns import qn
from docx.oxml import OxmlElement

OUT = r"D:\NU\Semester 7\MLOps\Project\Proposal - AI Football Scouting Agent.docx"
FIG = r"D:\NU\Semester 7\MLOps\Project\assets\architecture_v2.png"
TNR = "Times New Roman"
BLACK = RGBColor(0, 0, 0)
GRAY = RGBColor(0x60, 0x60, 0x60)

doc = Document()
doc.core_properties.title = "AI Football Scouting & Player Recruitment Agent - Project Proposal"
doc.core_properties.author = "Ahmed Medhat, Ramez Emad, Abdulrahman Ismail, Omar Amr, Youssef Helmy"

# page + base styles
sec = doc.sections[0]
sec.page_width, sec.page_height = Cm(21.0), Cm(29.7)
sec.top_margin = sec.bottom_margin = Cm(2.5)
sec.left_margin, sec.right_margin = Cm(3.0), Cm(2.5)

normal = doc.styles["Normal"]
normal.font.name = TNR
normal.font.size = Pt(12)
normal.font.color.rgb = BLACK
normal.paragraph_format.line_spacing = 1.3
normal.paragraph_format.space_after = Pt(6)

h1 = doc.styles["Heading 1"]
h1.font.name = TNR
h1.font.size = Pt(16)
h1.font.bold = True
h1.font.color.rgb = BLACK
h1.paragraph_format.space_before = Pt(14)
h1.paragraph_format.space_after = Pt(6)
h1.paragraph_format.keep_with_next = True

lb = doc.styles["List Bullet"]
lb.font.name = TNR
lb.font.size = Pt(12)
lb.font.color.rgb = BLACK
lb.paragraph_format.line_spacing = 1.3
lb.paragraph_format.space_after = Pt(3)

def para(text, justify=True):
    p = doc.add_paragraph(text)
    p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY if justify else WD_ALIGN_PARAGRAPH.LEFT
    return p

def bullets(items):
    for it in items:
        doc.add_paragraph(it, style="List Bullet")

# footer page number (centered)
fp = sec.footer.paragraphs[0]
fp.alignment = WD_ALIGN_PARAGRAPH.CENTER
run = fp.add_run()
for el, attrs in (("w:fldChar", {"w:fldCharType": "begin"}), ("w:instrText", None),
                  ("w:fldChar", {"w:fldCharType": "end"})):
    e = OxmlElement(el)
    if el == "w:instrText":
        e.set(qn("xml:space"), "preserve"); e.text = " PAGE "
    else:
        for k, v in (attrs or {}).items():
            e.set(qn(k), v)
    run._r.append(e)
run.font.name = TNR; run.font.size = Pt(10)

# ---- title block ----
t = doc.add_paragraph()
t.alignment = WD_ALIGN_PARAGRAPH.CENTER
r = t.add_run("AI Football Scouting & Player Recruitment Agent")
r.font.name = TNR; r.font.size = Pt(18); r.font.bold = True
t.paragraph_format.space_after = Pt(2)

st = doc.add_paragraph()
st.alignment = WD_ALIGN_PARAGRAPH.CENTER
r = st.add_run("Project Proposal  \u2014  MLOps  \u2014  [University Name]  \u2014  October 2026")
r.font.name = TNR; r.font.size = Pt(12)
st.paragraph_format.space_after = Pt(14)

# ---- 1 ----
doc.add_heading("1. Project Title and Team Members", level=1)
para("A web application that helps football scouts search, rank, compare, and evaluate players "
     "across all positions using real match-event data, with an LLM agent for natural-language "
     "interaction and a full MLOps pipeline (testing, CI/CD, Docker, deployment, tracking) around it.")
bullets([
    "Ahmed Medhat \u2014 Data & Football Domain: StatsBomb pipeline (DVC), role feature profiles, data dictionary, per-90 aggregation and position tagging.",
    "Ramez Emad \u2014 Ranking & Evaluation: weighted scoring engine, comparison, sensitivity analysis, MLflow tracking.",
    "Abdulrahman Ismail \u2014 Agent & RAG: LangGraph workflow, agent tools, LLM integration, ChromaDB retrieval, answer-quality tests.",
    "Omar Amr \u2014 Backend, Frontend & Integration: FastAPI, Streamlit dashboard, integration tests, demo script.",
    "Youssef Helmy \u2014 MLOps & Platform: CI/CD pipelines, Docker images, deployment and secrets, monitoring and drift checks.",
])

# ---- 2 ----
doc.add_heading("2. Problem Statement", level=1)
para("Football has tens of thousands of players in hundreds of leagues, but no scouting network "
     "can watch more than a fraction \u2014 talented players outside famous leagues are systematically "
     "missed and mispriced. Manual comparison is also analytically unfair (raw totals across "
     "different roles and minutes). And since football data changes every season, a one-off "
     "notebook is not enough: the task needs a tested, versioned, deployed, and monitored system.")

# ---- 3 ----
doc.add_heading("3. Objectives and Scope", level=1)
para("Objectives: (1) a web app with search, position-aware ranking, comparison, and AI-generated "
     "scouting reports with citations; (2) all positions covered as four groups \u2014 GK, DEF, MID, "
     "FWD \u2014 each branching inside the app into specialized role profiles; (3) full MLOps lifecycle "
     "around the system; (4) reproducibility and at least 80% test coverage.")
para("In scope: the above, on StatsBomb Open Data, deployed on a free-tier cloud platform.")
para("Out of scope (future work): trained ML ranking model, video analysis, user accounts, live data feeds.")
para("Six weeks: W1 dataset audit + repo/CI. W2 data pipeline + scoring v1 (midfield first). "
     "W3 RAG + agent + all role profiles. W4 API integration. W5 Docker + deployment. "
     "W6 evaluation + demo. Each week ends with a quality gate; a failed gate cuts scope, never quality.")

# ---- 4 ----
doc.add_heading("4. Proposed Solution", level=1)
para("The assistant splits intelligence into three layers under one golden rule: the LLM never "
     "invents a number. (1) Understand: the LLM parses the scout's request into position, "
     "priorities, and filters. (2) Compute: a deterministic weighted-scoring engine ranks players "
     "using per-90 statistics normalized within each role, so comparisons are always fair and "
     "explainable. (3) Explain: the LLM writes the report from tool outputs, retrieves tactical "
     "context from a RAG knowledge base (ChromaDB), and a verification step checks that every "
     "number in the report traces to real data before delivery.")

# ---- 5 ----
doc.add_heading("5. Dataset", level=1)
para("StatsBomb Open Data: public, open-licensed match-event data (passes, shots, dribbles, "
     "pressures, duels, goalkeeping events) for selected competitions. Our pipeline aggregates "
     "events into a player table \u2014 one row per player with per-90 statistics, age, league, "
     "minutes, and a minutes-weighted position. Preprocessing: schema validation, deduplication, "
     "per-90 normalization, within-role scaling (0\u2013100), a documented data dictionary, and "
     "data-quality tests in pytest; datasets versioned with DVC. Filter: at least 900 minutes, "
     "pooled per role.")

# ---- 6 ----
doc.add_heading("6. Proposed Architecture", level=1)
para("Data layer: StatsBomb JSON, then the data pipeline (DVC), then the player store "
     "(SQLite/Parquet, role-based pools). Service layer: FastAPI orchestrating the ranking "
     "engine and the LangGraph agent (LLM + tools). Interface and knowledge layer: Streamlit "
     "dashboard, ChromaDB RAG store, MLflow. Delivery rail: GitHub, GitHub Actions (CI/CD), "
     "Docker, Render/HF Spaces. Request flow: Streamlit, then FastAPI, then agent, then tools, "
     "then ranking engine + player store, then a verified report.")
pic_p = doc.add_paragraph()
pic_p.alignment = WD_ALIGN_PARAGRAPH.CENTER
pic_p.add_run().add_picture(FIG, width=Cm(15.2))
cap = doc.add_paragraph()
cap.alignment = WD_ALIGN_PARAGRAPH.CENTER
r = cap.add_run("Figure 1: System architecture \u2014 the same diagram used in the presentation.")
r.font.name = TNR; r.font.size = Pt(10); r.font.color.rgb = GRAY

# ---- 7 ----
doc.add_heading("7. MLOps Workflow", level=1)
bullets([
    "Version control: feature branches, protected main, reviewed pull requests.",
    "Data versioning: DVC with a cloud remote; any experiment reproducible exactly.",
    "Testing (pytest): data-quality, scoring units, API contracts, and answer-quality tests (every claim traceable).",
    "CI: lint + tests on every pull request, blocking merge.",
    "CD: on merge, build Docker images, push to Docker Hub, redeploy automatically.",
    "Containerization: one image per service; docker-compose gives local equal to production.",
    "Deployment: Render/HF Spaces, public URL, secrets via environment.",
    "Tracking and monitoring: MLflow logs every scoring configuration and evaluation; structured logs plus a scheduled drift check on the player table.",
])
para("These practices close the loop: versioned code and data, gated by tests, deployed automatically, monitored for drift.")

# ---- 8 ----
doc.add_heading("8. Tools and Technologies", level=1)
para("Python + pandas (team fluency, tabular data). LangChain/LangGraph (controlled agent "
     "workflow, not free-roaming). LLM via API (language skill, zero training). ChromaDB "
     "(embedded, zero-ops RAG store). FastAPI (validation + auto docs). Streamlit (working "
     "dashboard in pure Python). pytest (the CI safety net). GitHub + Actions (code, review, "
     "CI/CD in one place). Docker (identical environments). MLflow + DVC (comparable "
     "experiments, recoverable data). Render/HF Spaces (free hosting).")

# ---- 9 ----
doc.add_heading("9. Evaluation Metrics", level=1)
bullets([
    "Ranking: agreement with a simple expert baseline + weight-sensitivity analysis (no fabricated ground truth; Precision@K only if labels are built).",
    "RAG: top-3 retrieval relevance on a fixed question set (target at least 80%).",
    "Reports: percentage of claims backed by tool output (target 100%).",
    "System: p95 latency under 300 ms, uptime, test coverage at least 80%.",
    "Process: green CI on main, deploy-on-merge, one-command reproducibility.",
])

# ---- 10 ----
doc.add_heading("10. Expected Deliverables", level=1)
bullets([
    "GitHub repository with CI history and tagged release.",
    "Reproducible data pipeline (DVC).",
    "Documented role profiles with MLflow experiment history.",
    "Dockerized services on Docker Hub.",
    "Deployed web app (public URL).",
    "Test suite with coverage report.",
    "Documentation (README, data dictionary, demo script).",
    "Final presentation with recorded backup demo.",
])

doc.save(OUT)

# validity check: reopen and walk
d2 = Document(OUT)
n_paras = len(d2.paragraphs)
print("Saved:", OUT)
print("paragraphs:", n_paras, "| sections:", len(d2.sections))
