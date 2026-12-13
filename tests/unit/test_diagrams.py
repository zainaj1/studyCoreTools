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
