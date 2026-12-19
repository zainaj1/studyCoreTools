"""Reference renderer: StudyGuideV2 JSON -> PDF using note.html.j2 + note.css (WeasyPrint).

Usage:  python render_note.py sample_guide.json out.pdf

This is the reference implementation to port into the generate_pdf Lambda.
It trusts only `svg`, `icon_svg` and `image_data_uri` fields, which must come
from StudyCore's own visual library / image-cleanup tool, never from model text.
"""
import json
import re
import sys
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, select_autoescape
from markupsafe import Markup, escape
from weasyprint import HTML

HERE = Path(__file__).parent

CALLOUT_TITLES = {
    "tip": "Tip", "memory": "Memory trick", "side_note": "Side note",
    "warning": "Watch out", "check_with_prof": "Check with your prof",
}

_TERM = re.compile(r"\*\*(.+?)\*\*")
_SUB = re.compile(r"_\{(.+?)\}")
_SUP = re.compile(r"\^\{(.+?)\}")


def richtext(text):
    """Escape, then apply the writer's tiny inline grammar: **term**, x_{2}, x^{2}."""
    out = str(escape(text or ""))
    out = _TERM.sub(r'<span class="term">\1</span>', out)
    out = _SUB.sub(r"<sub>\1</sub>", out)
    out = _SUP.sub(r"<sup>\1</sup>", out)
    return Markup(out)


def render(guide: dict, out_path: str):
    sources = {s["key"]: s for s in guide.get("sources", [])}
    claims_index = guide.get("claims_index", {})

    def cite(claim_ids):
        keys = []
        for cid in claim_ids or []:
            for k in claims_index.get(cid, []):
                if k in sources and k not in keys:
                    keys.append(k)
        return Markup("".join(
            f'<span class="src{" web" if sources[k]["kind"] == "web" else ""}">[{escape(sources[k]["short"])}]</span>'
            for k in keys))

    env = Environment(loader=FileSystemLoader(HERE), autoescape=select_autoescape(["html", "j2"]))
    env.filters["richtext"] = richtext
    env.filters["cite"] = cite
    html = env.get_template("note.html.j2").render(
        guide=guide, sources=sources, callout_titles=CALLOUT_TITLES)
    HTML(string=html, base_url=str(HERE)).write_pdf(out_path)


if __name__ == "__main__":
    render(json.loads(Path(sys.argv[1]).read_text()), sys.argv[2])
    print("wrote", sys.argv[2])
