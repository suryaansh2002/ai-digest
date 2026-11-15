"""Build a read-only HTML walkthrough from the phase-one test's sanitized results.

Run after test_area_themes.py passes: python -m integration.theme_preview
No server, browser, dotenv, network access or live database is used here.
"""

import html
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "frontend/test-results/issue-7/phase-1-data.json"
DEST = ROOT / "docs/issue-7/phase-1"


def build():
    if not SOURCE.is_file():
        raise SystemExit(
            "Run the disposable phase-one database tests first; no verified data report exists."
        )
    report = json.loads(SOURCE.read_text(encoding="utf-8"))
    if (
        report.get("source")
        != "Disposable Supabase with real JWT requests; not the app UI"
    ):
        raise ValueError("Expected the sanitized phase-one test report")
    frames = report["frames"]

    def escape(value):
        return html.escape(str(value))

    def label(value):
        names = {
            "wall_default": "Original terracotta walls",
            "wall_yellow": "Sunny yellow walls",
            "wall_mint": "Mint walls",
            "wall_wood": "Wood panelling",
            "floor_default": "Cream tiles",
            "floor_brick": "Red brick",
            "floor_teal": "Teal tiles",
            "floor_grey": "Grey stone",
        }
        return escape(names.get(value, value))

    sections = []
    for index, frame in enumerate(frames, 1):
        cards = []
        for room in frame["rooms"]:
            cards.append(
                f'<article class="room"><h3>{escape(room["name"])}</h3>'
                f"<dl><dt>Walls</dt><dd>{label(room['wall'])}</dd>"
                f"<dt>Floor</dt><dd>{label(room['floor'])}</dd>"
                f"<dt>Style version</dt><dd>{escape(room['revision'])}</dd></dl>"
                f"<details><summary>Exact saved keys</summary><code>{escape(room['wall'])}<br>{escape(room['floor'])}</code></details></article>"
            )
        projection = frame["legacyLiving"]
        sections.append(
            f'<section id="step-{index}"><h2>{index}. {escape(frame["label"])}</h2>'
            f"<p>Shared coins: <strong>{escape(frame['coins'])}</strong></p>"
            f'<div class="grid">{"".join(cards)}</div>'
            '<p class="legacy"><strong>What an older client reads for Living room:</strong> '
            f"{label(projection['wall'])} + {label(projection['floor'])}</p></section>"
        )
    nav = " ".join(
        f'<a href="#step-{i}">Step {i}</a>' for i in range(1, len(frames) + 1)
    )
    document = """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Pocket Home — Phase 1 data preview</title>
<style>
:root{--ink:#2a2145;--paper:#f3efff;--mint:#7fd6b2;--butter:#ffd86b;--muted:#625a70}
*{box-sizing:border-box}html{scroll-behavior:auto}body{margin:0;background:var(--ink);color:var(--paper);font:16px/1.5 system-ui,sans-serif}
main{max-width:1100px;margin:auto;padding:32px 20px 60px}h1{font-size:clamp(28px,5vw,42px);line-height:1.15}
.tag{display:inline-block;color:var(--ink);background:var(--mint);padding:5px 12px;font-weight:700;border-radius:8px}
.intro{max-width:760px}nav{display:flex;flex-wrap:wrap;gap:12px;margin:24px 0}nav a{color:var(--ink);background:var(--butter);padding:10px 16px;min-height:44px;border-radius:8px}
section{margin:32px 0;padding:24px;border:2px solid var(--muted);border-radius:12px;scroll-margin-top:20px}h2{margin-top:0;font-size:24px}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(205px,1fr));gap:14px}.room{padding:18px;background:var(--paper);color:var(--ink);border-radius:8px;min-width:0}
h3{margin:0 0 18px}dl{margin:0}dt{font-size:13px;font-weight:700;color:var(--muted)}dd{margin:0 0 12px;overflow-wrap:anywhere;font-family:ui-monospace,monospace}.legacy{padding:16px;background:var(--ink);border-left:4px solid var(--mint);overflow-wrap:anywhere}
a:focus-visible{outline:3px solid var(--paper);outline-offset:4px}@media(max-width:480px){section{padding:16px}.grid{grid-template-columns:1fr}}
</style></head><body><main><span class="tag">Phase 1 · data foundation</span>
<h1>One house. Independent room styles.</h1>
<p class="intro">This read-only preview shows confirmed results from disposable Supabase tests using real authenticated requests. It is a data walkthrough, not the shipped game interface. Interactive styling comes in Phase 2. No live player data is included.</p>
<p class="intro">Follow the four steps: both client versions agree on Living room, Kitchen can change independently, and styling never spends coins. A revision advances once for a real change.</p>
<nav aria-label="Preview steps">NAVIGATION</nav>
SECTIONS
<footer>Source: <a style="color:var(--mint)" href="data.json">sanitized test data</a>. No server or running services are needed. Close the file when finished.</footer>
</main></body></html>"""
    document = document.replace("NAVIGATION", nav).replace(
        "SECTIONS", "\n".join(sections)
    )
    DEST.mkdir(parents=True, exist_ok=True)
    (DEST / "data.json").write_text(
        json.dumps(report, indent=2) + "\n", encoding="utf-8", newline="\n"
    )
    (DEST / "preview.html").write_text(document + "\n", encoding="utf-8", newline="\n")
    print(f"Read-only phase-one preview: {DEST / 'preview.html'}")


if __name__ == "__main__":
    build()
