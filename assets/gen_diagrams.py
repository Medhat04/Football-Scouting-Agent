"""Generate architecture and pipeline diagrams for the ScoutAI proposal (GO-1 palette)."""
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, FancyArrowPatch
import os

OUT = os.path.dirname(os.path.abspath(__file__))

NAVY = "#1A2330"      # GO-1 dark background / primary
ACCENT = "#D4875A"    # GO-1 accent
SURFACE = "#F8F0EB"   # GO-1 surface
GRAY = "#5A6472"
TEXT = "#1A2330"
ZONE_EDGE = "#E0D2C8"


def box(ax, x, y, w, h, text, fill="white", edge=NAVY, tcolor=TEXT, fs=10, lw=1.3, bold=False):
    ax.add_patch(FancyBboxPatch((x, y), w, h,
                                boxstyle="round,pad=0.03,rounding_size=0.12",
                                facecolor=fill, edgecolor=edge, linewidth=lw, zorder=3))
    ax.text(x + w / 2, y + h / 2, text, ha="center", va="center", fontsize=fs,
            color=tcolor, zorder=4, fontweight="bold" if bold else "normal", linespacing=1.35)


def zone(ax, x, y, w, h, title):
    ax.add_patch(FancyBboxPatch((x, y), w, h,
                                boxstyle="round,pad=0.03,rounding_size=0.16",
                                facecolor=SURFACE, edgecolor=ZONE_EDGE, linewidth=1.4, zorder=1))
    ax.text(x + w / 2, y + h - 0.28, title, ha="center", va="center", fontsize=11.5,
            color=NAVY, fontweight="bold", zorder=2)


def arrow(ax, x1, y1, x2, y2, color=GRAY, dashed=False, lw=1.6):
    ax.add_patch(FancyArrowPatch((x1, y1), (x2, y2), arrowstyle="-|>", mutation_scale=15,
                                 color=color, linewidth=lw, zorder=2,
                                 linestyle=(0, (5, 3)) if dashed else "solid",
                                 shrinkA=2, shrinkB=2))


# ============================================================ Diagram 1: System architecture
fig, ax = plt.subplots(figsize=(12.6, 7.4), dpi=200)
ax.set_xlim(0, 12.6)
ax.set_ylim(0, 7.4)
ax.axis("off")

zone(ax, 0.35, 0.45, 3.9, 6.55, "Development")
zone(ax, 4.55, 0.45, 3.5, 6.55, "CI/CD Automation")
zone(ax, 8.35, 0.45, 3.9, 6.55, "Production  (Render / HF Spaces)")

# Development chain
box(ax, 0.65, 5.35, 3.3, 0.95, "Kaggle dataset\n(FIFA 2015 \u2013 FC 24 editions)")
box(ax, 0.65, 4.00, 3.3, 0.95, "DVC \u2014 versioned datasets\n(Google Drive remote)")
box(ax, 0.65, 2.65, 3.3, 0.95, "Training job\nXGBoost + Optuna")
box(ax, 0.65, 1.10, 3.3, 0.95, "MLflow \u2014 experiments\n+ model registry", fill=ACCENT, tcolor="white", edge=ACCENT)
arrow(ax, 2.3, 5.35, 2.3, 4.95)
arrow(ax, 2.3, 4.00, 2.3, 3.60)
arrow(ax, 2.3, 2.65, 2.3, 2.05)

# CI/CD chain
box(ax, 4.85, 5.35, 2.9, 0.95, "GitHub repo\nbranches + PR reviews")
box(ax, 4.85, 4.00, 2.9, 0.95, "GitHub Actions \u2014 CI\nlint \u00b7 tests \u00b7 build check")
box(ax, 4.85, 2.65, 2.9, 0.95, "GitHub Actions \u2014 CD\nbuild \u00b7 push \u00b7 deploy")
box(ax, 4.85, 1.10, 2.9, 0.95, "Docker Hub\n(image registry)", fill=ACCENT, tcolor="white", edge=ACCENT)
arrow(ax, 6.3, 5.35, 6.3, 4.95)
arrow(ax, 6.3, 4.00, 6.3, 3.60)
arrow(ax, 6.3, 2.65, 6.3, 2.05)

# Production stack
box(ax, 8.65, 5.35, 3.3, 0.95, "Streamlit container\nscouting web UI (F1\u2013F5)")
box(ax, 8.65, 3.85, 3.3, 0.95, "FastAPI container\nmodel + business endpoints")
box(ax, 8.65, 2.20, 3.3, 0.95, "Evidently monitoring\ndata + prediction drift")
arrow(ax, 10.3, 5.35, 10.3, 4.80)
ax.text(10.55, 5.08, "REST", fontsize=8.5, color=GRAY, ha="left", va="center")
arrow(ax, 10.3, 3.85, 10.3, 3.15)
ax.text(10.55, 3.50, "logs", fontsize=8.5, color=GRAY, ha="left", va="center")

# Cross-zone arrows
arrow(ax, 7.75, 1.57, 8.65, 1.57)                     # Docker Hub -> production (deploy)
ax.text(8.20, 1.75, "deploy", fontsize=8.5, color=GRAY, ha="center")
arrow(ax, 3.95, 1.57, 8.65, 4.20, lw=1.8, color=ACCENT)   # MLflow -> FastAPI (staged model)
ax.text(6.05, 2.60, "production-staged model", fontsize=9, color=ACCENT,
        ha="center", rotation=17, fontweight="bold")
arrow(ax, 8.65, 2.55, 1.05, 4.35, dashed=True, color=ACCENT)  # Evidently -> DVC/retrain
ax.text(4.85, 3.78, "drift report \u2192 retrain (new data version)", fontsize=9, color=ACCENT,
        ha="center", rotation=-19, style="italic")
arrow(ax, 3.95, 5.80, 4.85, 5.80)                     # dev <-> github code flow
ax.text(4.40, 5.97, "code", fontsize=8.5, color=GRAY, ha="center")

fig.savefig(os.path.join(OUT, "architecture.png"), bbox_inches="tight", facecolor="white")
plt.close(fig)

# ============================================================ Diagram 2: MLOps pipeline loop
fig, ax = plt.subplots(figsize=(12.6, 5.0), dpi=200)
ax.set_xlim(0, 12.6)
ax.set_ylim(0, 5.0)
ax.axis("off")

W, H = 2.75, 1.05
top_y, bot_y = 3.30, 1.15
xs = [0.35, 3.55, 6.75, 9.95]

steps_top = [
    ("1. Data ingestion", "Kaggle EA Sports FC\nmulti-edition player data"),
    ("2. Data versioning", "DVC + Google Drive\nraw / processed snapshots"),
    ("3. Validation &\npreprocessing", "schema checks, cleaning,\nposition mapping"),
    ("4. Feature engineering", "per-position subsets,\nage, log-value transform"),
]
steps_bot = [
    ("8. Monitoring", "Evidently drift reports\n+ structured API logs"),
    ("7. CI/CD deployment", "GitHub Actions \u2192 Docker Hub\n\u2192 Render / HF Spaces"),
    ("6. Model registry", "MLflow staging \u2192 production\npromotion criteria"),
    ("5. Training & tracking", "baseline vs XGBoost (Optuna),\nevery run logged to MLflow"),
]

for i, (title, sub) in enumerate(steps_top):
    box(ax, xs[i], top_y, W, H, "", fs=10)
    ax.text(xs[i] + W / 2, top_y + H - 0.26, title, ha="center", va="center",
            fontsize=10.5, color=NAVY, fontweight="bold", zorder=4)
    ax.text(xs[i] + W / 2, top_y + 0.30, sub, ha="center", va="center",
            fontsize=8.8, color=TEXT, zorder=4, linespacing=1.3)
for i, (title, sub) in enumerate(steps_bot):
    fill = ACCENT if title.startswith(("5", "7")) else "white"
    tcol = "white" if fill == ACCENT else NAVY
    box(ax, xs[i], bot_y, W, H, "", fill=fill, tcolor=tcol, fs=10)
    tc = "white" if fill == ACCENT else NAVY
    ax.text(xs[i] + W / 2, bot_y + H - 0.26, title, ha="center", va="center",
            fontsize=10.5, color=tc, fontweight="bold", zorder=4)
    ax.text(xs[i] + W / 2, bot_y + 0.30, sub, ha="center", va="center",
            fontsize=8.8, color="white" if fill == ACCENT else TEXT, zorder=4, linespacing=1.3)

for i in range(3):
    arrow(ax, xs[i] + W, top_y + H / 2, xs[i + 1], top_y + H / 2)
    arrow(ax, xs[i + 1], bot_y + H / 2, xs[i] + W, bot_y + H / 2)
arrow(ax, xs[3] + W / 2, top_y, xs[3] + W / 2, bot_y + H)             # 4 -> 5
arrow(ax, xs[0] + W / 2, bot_y + H, xs[0] + W / 2, top_y, dashed=True, color=ACCENT, lw=1.8)  # 8 -> 1
ax.text(xs[0] + W / 2 + 0.12, (top_y + bot_y + H) / 2, "drift / new edition \u2192 retrain",
        fontsize=9.5, color=ACCENT, ha="left", va="center", rotation=90, style="italic")

fig.savefig(os.path.join(OUT, "ml_pipeline.png"), bbox_inches="tight", facecolor="white")
plt.close(fig)

print("Diagrams written to", OUT)
