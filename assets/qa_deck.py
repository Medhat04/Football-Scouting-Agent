"""Quick overflow / bounds QA for the generated deck."""
from pptx import Presentation
from pptx.util import Emu

P = r"D:\NU\Semester 7\MLOps\Project\Presentation - AI Football Scouting Agent v4.pptx"
prs = Presentation(P)
W, H = 13.333, 7.5
issues = 0

def inch(v): return v / 914400 if v is not None else None

for i, s in enumerate(prs.slides, 1):
    for sh in s.shapes:
        try:
            x, y, w, h = inch(sh.left), inch(sh.top), inch(sh.width), inch(sh.height)
        except Exception:
            continue
        if None in (x, y, w, h):
            continue
        if x < -0.05 or y < -0.05 or x + w > W + 0.05 or y + h > H + 0.05:
            print(f"S{i}: OUT OF BOUNDS {sh.shape_type} at ({x:.2f},{y:.2f},{w:.2f},{h:.2f})")
            issues += 1
        if not sh.has_text_frame:
            continue
        tf = sh.text_frame
        text_len = sum(len(p.text) for p in tf.paragraphs)
        if text_len == 0:
            continue
        # estimate: widest paragraph line count vs box height
        est_h = 0.0
        for p in tf.paragraphs:
            t = p.text
            if not t:
                est_h += 0.14
                continue
            sz = max([(r.font.size.pt if r.font.size else 13) for r in p.runs] or [13])
            cap = max(int((w - 0.12) / (0.52 * sz / 72)), 1)
            lines = max(1, -(-len(t) // cap))
            est_h += lines * (sz * 1.22 / 72) + 0.045
        if est_h > h * 1.12 + 0.06:
            print(f"S{i}: POSSIBLE OVERFLOW est {est_h:.2f}in > box {h:.2f}in | "
                  f"text: {tf.paragraphs[0].text[:48]!r}")
            issues += 1

print("slides:", len(prs.slides._sldIdLst), "| issues:", issues)
