"""Architecture diagram for the Agent+RAG direction (matches deck slide 7, deck palette)."""
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, FancyArrowPatch
import os

OUT = os.path.dirname(os.path.abspath(__file__))

NAVY = "#14532D"; PMID = "#2E7D4F"; SURFACE = "#EDF6EF"
ZONE_EDGE = "#DCE9DF"; GRAY = "#5F7266"; TEXT = "#1B2A20"

def box(ax, x, y, w, h, title, sub, fill="white", edge=NAVY, tcol=TEXT):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.03,rounding_size=0.12",
                                facecolor=fill, edgecolor=edge, linewidth=1.4, zorder=3))
    ax.text(x + w/2, y + h*0.64, title, ha="center", va="center", fontsize=10.5,
            color=tcol, fontweight="bold", zorder=4)
    ax.text(x + w/2, y + h*0.28, sub, ha="center", va="center", fontsize=8.4,
            color=GRAY if fill == "white" else "#D5E8DA", zorder=4, linespacing=1.25)

def zone(ax, x, y, w, h, title):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.03,rounding_size=0.16",
                                facecolor=SURFACE, edgecolor=ZONE_EDGE, linewidth=1.4, zorder=1))
    ax.text(x + w/2, y + h - 0.27, title, ha="center", va="center", fontsize=11.5,
            color=NAVY, fontweight="bold", zorder=2)

def arrow(ax, x1, y1, x2, y2, color=PMID, dashed=False, lw=1.8):
    ax.add_patch(FancyArrowPatch((x1, y1), (x2, y2), arrowstyle="-|>", mutation_scale=15,
                                 color=color, linewidth=lw, zorder=2, shrinkA=2, shrinkB=2,
                                 linestyle=(0, (5, 3)) if dashed else "solid"))

fig, ax = plt.subplots(figsize=(12.9, 7.9), dpi=200)
ax.set_xlim(0, 12.9); ax.set_ylim(0, 7.9); ax.axis("off")

zone(ax, 0.35, 2.6, 3.9, 4.85, "DATA")
zone(ax, 4.55, 2.6, 3.9, 4.85, "SERVICE")
zone(ax, 8.75, 2.6, 3.8, 4.85, "INTERFACE & KNOWLEDGE")

box(ax, 0.65, 5.85, 3.3, 0.95, "StatsBomb JSON", "open match-event data")
box(ax, 0.65, 4.35, 3.3, 0.95, "Data pipeline", "clean \u00b7 aggregate per-90 \u00b7 DVC")
box(ax, 0.65, 2.85, 3.3, 0.95, "Player store", "SQLite / Parquet \u00b7 role-based pools")
arrow(ax, 2.3, 5.85, 2.3, 5.32)
arrow(ax, 2.3, 4.35, 2.3, 3.82)

box(ax, 4.85, 5.85, 3.3, 0.95, "FastAPI", "REST \u00b7 Pydantic validation", fill=NAVY, tcol="white")
box(ax, 4.85, 3.55, 1.6, 1.6, "Ranking engine", "8 profiles \u00b7\nweighted scoring")
box(ax, 6.55, 3.55, 1.6, 1.6, "Agent", "LangGraph \u00b7\nLLM + tools")
arrow(ax, 5.65, 5.85, 5.65, 5.17)
arrow(ax, 7.35, 5.85, 7.35, 5.17)
arrow(ax, 3.95, 3.32, 4.83, 4.25)          # store -> ranking

box(ax, 9.05, 5.85, 3.3, 0.95, "Streamlit UI", "6 dashboard pages")
box(ax, 9.05, 3.85, 3.3, 0.95, "ChromaDB", "RAG vector store")
box(ax, 9.05, 2.35, 3.3, 0.95, "MLflow", "experiments & runs")
arrow(ax, 9.05, 6.32, 8.17, 6.32)          # UI -> FastAPI
ax.text(8.61, 6.52, "REST", fontsize=8.5, color=GRAY, ha="center")
arrow(ax, 9.05, 4.32, 8.17, 4.35)          # Chroma -> Agent
arrow(ax, 8.15, 3.8, 9.03, 3.15, dashed=True)   # agent/ranking runs -> MLflow

rail = [("GitHub", "branches + PRs", PMID), ("GitHub Actions", "CI \u00b7 CD", NAVY),
        ("Docker", "image per service", PMID), ("Render / HF Spaces", "running app", NAVY)]
for i, (t, sub, col) in enumerate(rail):
    x = 0.65 + i * 2.95
    box(ax, x, 0.9, 2.7, 0.95, t, sub, fill=col, tcol="white")
    if i < 3:
        arrow(ax, x + 2.72, 1.37, x + 2.93, 1.37)

ax.text(6.45, 0.42, "Feedback loop: logs & experiment results \u2192 new data version \u2192 next iteration",
        fontsize=10, color=PMID, ha="center", style="italic")

fig.savefig(os.path.join(OUT, "architecture_v2.png"), bbox_inches="tight", facecolor="white")
plt.close(fig)
print("written:", os.path.join(OUT, "architecture_v2.png"))
