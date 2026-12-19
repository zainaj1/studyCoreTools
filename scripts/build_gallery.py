"""Draw every visual, illustration and icon into one PDF for review."""

from html import escape
from pathlib import Path
from typing import get_args

from pydantic import TypeAdapter
from weasyprint import HTML

from shared.notes.visuals import icon_svg, render_visual
from shared.notes.visuals.catalog import ILLUSTRATION_PARTS, Icon
from shared.notes.visuals.illustrations import draw
from shared.notes.visuals.specs import VisualSpec
from tests.fixtures.visuals import VISUALS

ROOT = Path(__file__).resolve().parents[1]
FONTS = ROOT / "tools" / "generate_pdf" / "fonts"
CSS = """
@page { size: A4; margin: 14mm; background: #FFFDF8 }
body { font: 10px Nunito, "StudyCore Symbols"; color: #2C2C2C }
h1 { font: 700 30px Caveat; margin: 0 0 8px } h2 { font-size: 11px; margin: 0 0 4px }
.visual { break-inside: avoid; margin-bottom: 18px } svg { display: block }
.small { display: inline-block; text-align: center; margin: 0 10px 12px 0 }
.icons { columns: 4 } .icons div { display: flex; gap: 8px; margin-bottom: 8px }
"""


def gallery_html():
    adapter = TypeAdapter(VisualSpec)
    visuals = "".join(
        f'<div class="visual"><h2>{escape(name.replace("_", " "))}</h2>'
        f"{render_visual(adapter.validate_python(spec))}</div>"
        for name, spec in VISUALS.items()
    )
    drawings = "".join(
        '<div class="small"><svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 110 110" '
        f'width="110" height="110">{draw(name, 5, 5, 100)}</svg>{name.replace("_", " ")}</div>'
        for name in ILLUSTRATION_PARTS
    )
    icons = "".join(f"<div>{icon_svg(name)}{name}</div>" for name in get_args(Icon))
    return (
        f"<title>StudyCore visual gallery</title><style>{(FONTS / 'fonts.css').read_text()}{CSS}"
        f"</style><h1>Visuals</h1>{visuals}<h1 style='break-before:page'>Illustrations</h1>"
        f"{drawings}<h1 style='break-before:page'>Section icons</h1>"
        f"<div class='icons'>{icons}</div>"
    )


if __name__ == "__main__":
    target = ROOT / "docs" / "notes-v2" / "visual_gallery.pdf"
    HTML(string=gallery_html(), base_url=f"{FONTS}/").write_pdf(target)
    print(f"Wrote {target.relative_to(ROOT)}")
