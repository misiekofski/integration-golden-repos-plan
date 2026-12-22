"""Render a slide deck (deck.json + deck.css + slides/*.html) as one static HTML presenter.

The deck sources are the same files the Claude Slides artifact uses, so the artifact and
the GitHub Pages copy come from one source. This renderer is a close approximation of the
artifact: it implements the few custom elements the decks use (``x-shape`` arrows) and
basic presenter keys.

Keys: → / Space / PageDown next · ← / PageUp previous · Home / End · N notes · F fullscreen.

Usage::

    python training/tools/build_slides.py training/day1/slides site/day1/index.html
    python training/tools/build_slides.py --index site training/day1/slides
"""

from __future__ import annotations

import argparse
import html
import json
from pathlib import Path

BASE_CSS = """
html, body { margin: 0; height: 100%; background: #0d1530; overflow: hidden; }
#stage { position: absolute; left: 50%; top: 50%; width: 1920px; height: 1080px; }
#stage > section { position: absolute; left: 0; top: 0; width: 1920px; height: 1080px; overflow: hidden; }
#stage > section:not(.active) { display: none !important; }
h1, h2, h3, p, ul, ol { margin: 0; }
h1 { font-size: 96px; font-weight: 600; } h2 { font-size: 64px; font-weight: 600; }
h3 { font-size: 44px; font-weight: 600; } p { font-size: 32px; }
aside { display: none; }
x-shape { display: block; flex: none; }
x-shape[kind="arrow-right"] { clip-path: polygon(0 30%, 60% 30%, 60% 0, 100% 50%, 60% 100%, 60% 70%, 0 70%); }
table { border-collapse: collapse; }
th, td { padding: 0.35em 0.6em; border-bottom: 1px solid #e0e0e0; text-align: left; vertical-align: top; }
pre { white-space: pre; }
"""

AFTER_CSS = """
.pagenum::after { content: none !important; }
#notes { display: none; position: fixed; left: 0; right: 0; bottom: 0; max-height: 40vh; overflow: auto;
  background: rgba(13, 21, 48, 0.96); color: #e3f2fd; font: 16px/1.5 Roboto, Arial, sans-serif;
  padding: 16px 24px; white-space: pre-wrap; box-sizing: border-box; border-top: 2px solid #2196f3; }
#notes.show { display: block; }
#hint { position: fixed; right: 12px; bottom: 8px; font: 12px Roboto, Arial, sans-serif; color: #5c6a94; }
"""

SCRIPT = """
const slides = [...document.querySelectorAll('#stage > section')];
const stage = document.getElementById('stage');
const notes = document.getElementById('notes');
let i = 0;
slides.forEach((s, n) => { const p = s.querySelector('.pagenum'); if (p) p.textContent = n + 1; });
function fit() {
  const k = Math.min(innerWidth / 1920, innerHeight / 1080);
  stage.style.transform = `translate(-50%, -50%) scale(${k})`;
}
function show(n) {
  i = Math.max(0, Math.min(slides.length - 1, n));
  slides.forEach((s, k) => s.classList.toggle('active', k === i));
  const aside = slides[i].querySelector('aside');
  notes.textContent = aside ? aside.textContent.trim() : '(no notes)';
  if (location.hash !== '#' + (i + 1)) history.replaceState(null, '', '#' + (i + 1));
}
addEventListener('keydown', e => {
  if (['ArrowRight', 'PageDown', ' '].includes(e.key)) show(i + 1);
  else if (['ArrowLeft', 'PageUp'].includes(e.key)) show(i - 1);
  else if (e.key === 'Home') show(0);
  else if (e.key === 'End') show(slides.length - 1);
  else if (e.key === 'n' || e.key === 'N') notes.classList.toggle('show');
  else if (e.key === 'f' || e.key === 'F') document.documentElement.requestFullscreen?.();
  else return;
  e.preventDefault();
});
document.addEventListener('click', e => {
  if (e.target.closest('#notes')) return;
  show(e.clientX > innerWidth / 3 ? i + 1 : i - 1);
});
addEventListener('resize', fit);
addEventListener('hashchange', () => show(parseInt(location.hash.slice(1) || '1', 10) - 1));
fit();
show(parseInt(location.hash.slice(1) || '1', 10) - 1);
"""


def build(deck_dir: Path, out: Path) -> dict[str, str]:
    """Render one deck; return its title and output path."""
    deck = json.loads((deck_dir / "deck.json").read_text(encoding="utf-8"))
    css = (deck_dir / "deck.css").read_text(encoding="utf-8")
    slides = "\n".join(
        (deck_dir / "slides" / f"{sid}.html").read_text(encoding="utf-8") for sid in deck["order"]
    )
    fonts = "\n".join(
        f'<link rel="stylesheet" href="{html.escape(f["href"])}">'
        for f in deck.get("faces", {}).values()
        if f.get("href", "").startswith("https://fonts.googleapis.com/")
    )
    title = html.escape(deck["title"])
    page = f"""<!doctype html>
<html lang="pl">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title}</title>
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
{fonts}
<style>{BASE_CSS}</style>
<style>{css}</style>
<style>{AFTER_CSS}</style>
</head>
<body>
<div id="stage">
{slides}
</div>
<div id="notes"></div>
<div id="hint">← → nawigacja · N notatki · F pełny ekran</div>
<script>{SCRIPT}</script>
</body>
</html>
"""
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(page, encoding="utf-8")
    return {"title": deck["title"], "path": str(out)}


def build_site(site: Path, decks: list[Path]) -> None:
    """Render each deck to site/<dayN>/index.html and write a landing page."""
    links = []
    for deck_dir in decks:
        day = deck_dir.parent.name  # training/day1/slides -> day1
        info = build(deck_dir, site / day / "index.html")
        links.append(f'<li><a href="{day}/">{html.escape(info["title"])}</a></li>')
    (site / "index.html").write_text(
        f"""<!doctype html>
<html lang="pl"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Szkolenie DevOps Evolution</title>
<style>
body {{ font: 18px/1.5 Roboto, Arial, sans-serif; background: #f5f5f5; color: #212121; margin: 0; padding: 48px 16px; }}
main {{ max-width: 720px; margin: 0 auto; }} h1 {{ color: #131e42; font-weight: 500; }} a {{ color: #1976d2; }}
</style></head>
<body><main><h1>Szkolenie DevOps Evolution: slajdy</h1><ul>{"".join(links)}</ul>
<p>Laby i narzędzia są w repozytorium, w katalogu <code>training/</code>.</p></main></body></html>
""",
        encoding="utf-8",
    )


def main() -> None:
    """CLI entry point."""
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--index", type=Path, help="build a site: every deck into <index>/<day>/")
    parser.add_argument("deck", type=Path, nargs="+")
    parser.add_argument("--out", type=Path, help="single-deck output file")
    args = parser.parse_args()
    if args.index:
        build_site(args.index, args.deck)
        print(f"site written to {args.index}")
    else:
        out = args.out or Path("site") / args.deck[0].parent.name / "index.html"
        print(build(args.deck[0], out)["path"])


if __name__ == "__main__":
    main()
