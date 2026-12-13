from io import BytesIO
from pathlib import Path

import pytest
from pydantic import ValidationError
from pypdf import PdfReader

from shared.diagrams import Diagram
from shared.models import StudyGuide
from tools.generate_pdf.renderer import render_pdf


def diagram(kind):
    common = dict(kind=kind, title="Energy flow", caption="Redrawn from source A", source_ids=["A"])
    if kind == "flowchart":
        return Diagram(
            **common,
            nodes=[
                {"id": "A", "label": "Sunlight", "x": 0, "y": 0},
                {"id": "B", "label": "Plant growth", "x": 1, "y": 1},
            ],
            edges=[{"source": "A", "target": "B", "label": "supports"}],
        )
    return Diagram(
        **common,
        values=[{"label": "A", "value": -5}, {"label": "B", "value": 10}],
        y_label="Energy (J)",
    )


@pytest.mark.parametrize("kind", ["flowchart", "bar", "line"])
def test_diagrams_render_as_pdf_vectors_without_loading_slides(kind):
    guide = StudyGuide(title="Guide", sections=[{"heading": "Energy", "diagrams": [diagram(kind)]}])

    def no_images(_):
        raise AssertionError("Slide images must not be loaded")

    pdf = render_pdf(guide, no_images, 2_000_000)
    text = "".join(page.extract_text() for page in PdfReader(BytesIO(pdf)).pages)
    assert "Energy flow" in text
    assert "Redrawn from source A" in text
    assert ("Plant growth" if kind == "flowchart" else "Energy (J)") in text


def test_invalid_diagram_edges_and_nonfinite_data_rejected():
    data = diagram("flowchart").model_dump()
    data["edges"][0]["target"] = "missing"
    with pytest.raises(ValidationError):
        Diagram.model_validate(data)
    data = diagram("bar").model_dump()
    data["values"][0]["value"] = float("nan")
    with pytest.raises(ValidationError):
        Diagram.model_validate(data)


def test_runtime_diagram_contract_stays_in_sync():
    runtime = (
        Path(__file__).resolve().parents[3]
        / "studyCoreRuntime/app/agent/studycore_runtime/models/diagrams.py"
    )
    if runtime.exists():
        assert runtime.read_text() == Path("shared/diagrams.py").read_text()


def test_overlapping_model_positions_are_separated():
    from reportlab.graphics.shapes import Rect

    from tools.generate_pdf.diagrams import render_diagram

    value = diagram("flowchart")
    value.nodes[1].x = value.nodes[0].x
    value.nodes[1].y = value.nodes[0].y
    boxes = [s for s in render_diagram(value).contents if isinstance(s, Rect)]
    a, b = boxes
    assert abs(a.x - b.x) >= a.width or abs(a.y - b.y) >= a.height


def test_scientific_notation_is_readable_and_markup_stays_literal():
    from tools.generate_pdf.text import scientific_text

    assert scientific_text("CO₂ and 10²") == "CO2 and 10^(2)"
    assert scientific_text("<b>H₂O</b>", markup=True) == "&lt;b&gt;H<sub>2</sub>O&lt;/b&gt;"
    guide = StudyGuide(title="CO₂", sections=[{"heading": "H₂O", "paragraphs": ["NADP⁺ and 10²"]}])
    pdf = render_pdf(guide, lambda _: b"", 2_000_000)
    text = "".join(p.extract_text() for p in PdfReader(BytesIO(pdf)).pages)
    assert "■" not in text
    assert "CO2" in text and "H2O" in text and "NADP+" in text
