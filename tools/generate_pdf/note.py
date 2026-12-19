"""Turn a validated StudyGuideV2 into a PDF with the bundled template, styles and fonts."""

import base64
import os
import re
from collections.abc import Callable
from functools import lru_cache
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, StrictUndefined
from markupsafe import Markup, escape
from pydantic import TypeAdapter
from weasyprint import HTML
from weasyprint.urls import FatalURLFetchingError, URLFetcher

from shared.exceptions import ToolError
from shared.logging import logger
from shared.notes.guide import StudyGuideV2
from shared.notes.visuals import VisualError, icon_svg, render_visual
from shared.notes.visuals.specs import VisualSpec
from shared.notes.visuals.text import normalize, widths

HERE = Path(__file__).resolve().parent
# Font subsets carry a date. Fixing it makes the same guide always give the same file.
os.environ.setdefault("SOURCE_DATE_EPOCH", "0")
CALLOUT_TITLES = {
    "tip": "Tip",
    "memory": "Memory trick",
    "side_note": "Side note",
    "warning": "Watch out",
    "check_with_prof": "Check with your prof",
}
OPENING_ITEMS = 2  # Bullets kept with a section heading; the rest of the list may break.
TERM = re.compile(r"\*\*(.+?)\*\*")
SUBSCRIPT, SUPERSCRIPT = re.compile(r"_\{(.+?)\}"), re.compile(r"\^\{(.+?)\}")
SPEC = TypeAdapter(VisualSpec)


class BundledFiles(URLFetcher):
    """The renderer may open its own styles and fonts, and nothing else."""

    def fetch(self, url, headers=None):
        allowed = (f"{HERE.as_uri()}/fonts/", f"{HERE.as_uri()}/templates/")
        if url.startswith("data:image/jpeg;base64,") or (
            url.startswith(allowed) and ".." not in url and "%" not in url[len(HERE.as_uri()) :]
        ):
            return super().fetch(url, headers)
        raise FatalURLFetchingError("The guide tried to load an outside file")


def rich(text: str) -> Markup:
    """Escape, then apply the inline grammar: **term**, x_{2} and x^{2}."""
    out = str(escape(normalize(text)))
    out = TERM.sub(r'<span class="term">\1</span>', out).replace("**", "")
    out = SUBSCRIPT.sub(r"<sub>\1</sub>", out)
    return Markup(SUPERSCRIPT.sub(r"<sup>\1</sup>", out))


@lru_cache(maxsize=1)
def template():
    environment = Environment(
        loader=FileSystemLoader(HERE / "templates"), autoescape=True, undefined=StrictUndefined
    )
    environment.filters["rich"] = rich
    return environment


def draw(spec) -> Markup:
    try:
        return Markup(render_visual(SPEC.validate_python(spec)))
    except VisualError as exc:
        # The text still stands on its own, so a drawing is never worth failing a guide for.
        logger.warning("visual_dropped kind=%s reason=%s", spec["kind"], exc)
        return Markup("")


def missing_glyphs(value) -> set[str]:
    """Characters none of the bundled fonts can show."""
    if isinstance(value, dict):
        return set().union(*map(missing_glyphs, value.values()))
    if isinstance(value, list):
        return set().union(*map(missing_glyphs, value))
    if not isinstance(value, str):
        return set()
    return {c for c in normalize(value) if c not in widths()["body"] and not c.isspace()}


def with_opening(section: dict) -> dict:
    """Split off what must stay with the heading, so long first lists can still break."""
    rest = list(section["blocks"])
    opening = [rest.pop(0)]
    if opening[0]["type"] == "subheading" and rest:
        opening.append(rest.pop(0))
    last = opening[-1]
    if last["type"] == "bullets" and len(last["items"]) > OPENING_ITEMS:
        rest.insert(0, {**last, "items": last["items"][OPENING_ITEMS:]})
        opening[-1] = {**last, "items": last["items"][:OPENING_ITEMS]}
    return {**section, "opening": opening, "blocks": rest}


def note_html(guide: StudyGuideV2, load_figure: Callable[[str], bytes]) -> str:
    content = guide.model_dump()
    sources = {source["key"]: source for source in content["sources"]}
    claims_index = content["claims_index"]
    if missing := missing_glyphs(content):
        codes = " ".join(sorted(f"U+{ord(c):04X}" for c in missing)[:20])
        logger.warning("glyphs_missing characters=%s", codes)

    def cite(claims, shown_source=None):
        """Each source once, in the order the claims name them."""
        keys = dict.fromkeys(key for claim in claims for key in claims_index[claim])
        if shown_source:
            keys[shown_source] = None
        return Markup("").join(
            Markup('<span class="src{}">[{}]</span>').format(
                " web" if sources[key]["kind"] == "web" else "", key
            )
            for key in keys
        )

    def figure(figure_id):
        data = base64.b64encode(load_figure(figure_id)).decode("ascii")
        return f"data:image/jpeg;base64,{data}"

    environment = template().overlay()
    environment.filters = {**environment.filters, "cite": cite}
    content["sections"] = [with_opening(section) for section in content["sections"]]
    return environment.get_template("note.html.j2").render(
        guide=content,
        callout_titles=CALLOUT_TITLES,
        has_web=any(source["kind"] == "web" for source in sources.values()),
        draw=draw,
        icon=lambda name: Markup(icon_svg(name)),
        figure=figure,
    )


def render_note(guide: StudyGuideV2, load_figure: Callable[[str], bytes]) -> bytes:
    html = HTML(
        string=note_html(guide, load_figure),
        base_url=f"{HERE.as_uri()}/",
        url_fetcher=BundledFiles(),
    )
    try:
        return html.write_pdf(pdf_identifier=b"studycore", dpi=200)
    except FatalURLFetchingError as exc:  # Not an Exception, so nothing else would catch it.
        raise ToolError("internal_error", str(exc)) from exc
