"""Every visual is drawn cleanly, looks as approved, and is refused when it cannot be clean.

After a deliberate change of appearance: UPDATE_GOLDEN=1 .venv/bin/pytest tests/unit/test_visuals.py
"""

import copy
import os
from pathlib import Path
from typing import get_args
from xml.etree import ElementTree

import pypdfium2
import pytest
from PIL import Image, ImageChops, ImageFilter, ImageStat
from pydantic import TypeAdapter, ValidationError
from weasyprint import HTML

from shared.notes.visuals import VisualError, icon_svg, render_visual
from shared.notes.visuals.canvas import PALETTE, Canvas, Rect, box_height
from shared.notes.visuals.catalog import ILLUSTRATION_PARTS, Icon, Illustration
from shared.notes.visuals.illustrations import draw, part_point
from shared.notes.visuals.layout import LAYOUTS
from shared.notes.visuals.specs import VisualSpec
from tests.fixtures.visuals import VISUALS

SPEC = TypeAdapter(VisualSpec)
FONTS = Path(__file__).parents[2] / "tools" / "generate_pdf" / "fonts"
GOLDEN = Path(__file__).parents[1] / "fixtures" / "golden"


def svg_for(spec):
    return render_visual(SPEC.validate_python(spec))


def texts(svg):
    return [node.text for node in ElementTree.fromstring(svg).iter() if node.tag.endswith("text")]


def picture(svg):
    size = ElementTree.fromstring(svg).attrib
    css = (FONTS / "fonts.css").read_text() + "body { margin: 0 } svg { display: block }"
    css += f"@page {{ size: {size['width']}px {size['height']}px; margin: 0 }}"
    html = HTML(string=f"<style>{css}</style>{svg}", base_url=f"{FONTS}/")
    page = pypdfium2.PdfDocument(html.write_pdf())[0]
    return page.render(scale=96 / 72).to_pil().convert("RGB")


def test_every_kind_has_a_fixture():
    assert {spec["kind"] for spec in VISUALS.values()} == set(LAYOUTS)


@pytest.mark.parametrize("name", VISUALS)
def test_visual_is_clean_and_looks_as_approved(name):
    svg = svg_for(VISUALS[name])  # Raises if anything overlaps or falls outside.
    assert svg == svg_for(VISUALS[name])
    found, path = picture(svg), GOLDEN / f"{name}.png"
    if os.environ.get("UPDATE_GOLDEN"):
        GOLDEN.mkdir(exist_ok=True)
        found.quantize(32).save(path, optimize=True)
    approved = Image.open(path).convert("RGB")
    assert found.size == approved.size
    # Blur hides antialiasing differences between machines; moved shapes still stand out.
    pair = [image.convert("L").filter(ImageFilter.GaussianBlur(2)) for image in (found, approved)]
    difference = ImageChops.difference(*pair)
    assert ImageStat.Stat(difference).mean[0] < 0.8
    assert difference.getextrema()[1] < 48


LONG = {
    "process_flow": lambda: {"steps": [
        {"label": "Electron transport chain step", "sublabel": "inner membrane of mitochondria",
         "arrow": "NADH and FADH_{2}"} for _ in range(8)]},
    "cycle": lambda: {"center": "Carbon and nitrogen loop", "stages": [
        {"label": "Nitrogen fixing bacteria in soil"} for _ in range(8)]},
    "input_output": lambda: {"inputs": ["carbon dioxide from air"] * 5,
        "process": "Light independent reaction cycle", "outputs": ["glyceraldehyde phosphate"] * 5},
    "comparison": lambda: {"left_title": "A fairly long title for this", "left": ["word " * 13] * 5,
        "right_title": "Another long title over there", "right": ["word " * 13] * 5,
        "shared": ["word " * 13] * 3},
    "hierarchy": lambda: {"root": "Classification of living things", "branches": [
        {"label": "Prokaryotic organisms here", "children": ["Single celled without nucleus"] * 5}
        for _ in range(4)]},
    "timeline": lambda: {"events": [
        {"date": "12 November 1989", "label": "word " * 17} for _ in range(8)]},
    "concept_map": lambda: {"nodes": [
        {"id": f"n{n}", "label": "Opportunity cost of capital"} for n in range(8)],
        "edges": [{"source": f"n{a}", "target": f"n{(a + 1) % 8}", "label": "word " * 8}
                  for a in range(8)]},
}  # fmt: skip


@pytest.mark.parametrize("kind", LONG)
def test_the_longest_realistic_text_still_fits(kind):
    svg = svg_for({"kind": kind, **LONG[kind]()})
    assert "…" not in "".join(texts(svg))


def test_collisions_are_refused():
    canvas = Canvas()
    canvas.text(100, 50, "one label")
    canvas.text(110, 52, "another")
    with pytest.raises(VisualError, match="labels overlap"):
        canvas.svg(100)
    canvas = Canvas()
    canvas.box(Rect(50, 10, 150, 50), "main", "Box")
    canvas.path([(0, 30), (300, 30)])
    with pytest.raises(VisualError, match="line crosses"):
        canvas.svg(100)
    canvas = Canvas()
    canvas.text(5, 50, "cut off at the side")
    with pytest.raises(VisualError, match="outside"):
        canvas.svg(100)


def test_a_word_that_cannot_fit_is_refused_not_clipped():
    with pytest.raises(VisualError, match="wider"):
        svg_for({"kind": "process_flow", "steps": [{"label": "x" * 40}] * 8})


def test_crowded_concept_map_is_drawn_cleanly_or_refused():
    names = [f"n{n}" for n in range(5)]
    edges = [
        {"source": a, "target": b, "label": f"{a} to {b}"}
        for i, a in enumerate(names)
        for b in names[i + 1 :]
    ]
    spec = {"kind": "concept_map", "nodes": [{"id": n, "label": n} for n in names], "edges": edges}
    try:
        svg = svg_for(spec)
    except VisualError:
        return
    assert "n3 to n4" in "".join(texts(svg))


def test_subscripts_are_small_and_lowered():
    svg = svg_for(VISUALS["input_output"])
    nodes = [n for n in ElementTree.fromstring(svg).iter() if n.tag.endswith("text")]
    h, two = next((a, b) for a, b in zip(nodes, nodes[1:], strict=False) if a.text == "H")
    assert two.text == "2"
    assert float(two.get("font-size")) < float(h.get("font-size"))
    assert float(two.get("y")) > float(h.get("y"))
    assert svg_for({**VISUALS["input_output"], "inputs": ["light", "H₂O", "CO₂"]}) == svg


def test_relationship_labels_are_numbered_and_listed():
    found = texts(svg_for(VISUALS["concept_map"]))
    assert found.count("1") == 2
    assert "raises, for normal goods" in found


def test_text_is_escaped():
    spec = copy.deepcopy(VISUALS["cycle"])
    spec["center"] = "<script>&"
    svg = svg_for(spec)
    assert "<script" not in svg and "&lt;script&gt;&amp;" in svg


def test_glyphs_the_fonts_lack_are_refused():
    with pytest.raises(VisualError, match="No glyph"):
        svg_for({"kind": "cycle", "stages": [{"label": "水"}, {"label": "b"}, {"label": "c"}]})


@pytest.mark.parametrize(
    "spec",
    [
        {"kind": "process_flow", "steps": [{"label": "one"}]},
        {"kind": "process_flow", "steps": [{"label": f"{n}"} for n in range(9)]},
        {"kind": "process_flow", "steps": [{"label": "a", "role": "purple"}, {"label": "b"}]},
        {"kind": "process_flow", "steps": [
            {"label": r, "role": r} for r in ("main", "input", "output", "energy")]},
        {"kind": "bar_chart", "y_label": "Mass", "points": [
            {"label": "a", "value": 1}, {"label": "b", "value": 2}]},
        {"kind": "venn", "sets": [{"label": "a"}, {"label": "b"}],
         "overlaps": [{"sets": [0, 2], "items": ["x"]}]},
        {"kind": "labeled_structure", "illustration": "leaf", "labels": [
            {"part": "tip", "text": "a"}, {"part": "wheel", "text": "b"}]},
        {"kind": "svg", "markup": "<svg/>"},
    ],
)  # fmt: skip
def test_invalid_specs_are_rejected(spec):
    with pytest.raises(ValidationError):
        SPEC.validate_python(spec)


def test_every_illustration_and_icon_is_drawn():
    assert set(get_args(Illustration)) == set(ILLUSTRATION_PARTS)
    for name, parts in ILLUSTRATION_PARTS.items():
        ElementTree.fromstring(f"<svg>{draw(name, 0, 0, 100)}</svg>")
        for part in parts:
            x, y = part_point(name, part, 0, 0, 100)
            assert 0 <= x <= 100 and 0 <= y <= 100
    for name in get_args(Icon):
        ElementTree.fromstring(icon_svg(name))


def test_palette_text_is_readable_on_its_fill():
    def luminance(colour):
        channels = [int(colour[i : i + 2], 16) / 255 for i in (1, 3, 5)]
        linear = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in channels]
        return sum(w * c for w, c in zip((0.2126, 0.7152, 0.0722), linear, strict=True))

    for colour in PALETTE.values():
        light, dark = luminance(colour.fill), luminance(colour.text)
        assert (light + 0.05) / (dark + 0.05) >= 4.5


def test_box_height_grows_with_wrapped_text():
    assert box_height(100, "a much longer label than fits") > box_height(100, "short")


def test_long_words_make_rows_shorter_instead_of_losing_the_drawing():
    labels = ["Dilute side", "Semipermeable membrane", "Electronmicroscopically"]
    steps = [
        {"label": x, "sublabel": "Many solute particles", "arrow": "Water moves"} for x in labels
    ]
    spec = TypeAdapter(VisualSpec).validate_python({"kind": "process_flow", "steps": steps})
    assert "Semipermeable" in render_visual(spec)
