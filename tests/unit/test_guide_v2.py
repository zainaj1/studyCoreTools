import json
from copy import deepcopy
from pathlib import Path

import pytest
from pydantic import TypeAdapter, ValidationError

from scripts.sync_shared import SOURCE, TARGET, files
from shared.notes.grammar import describe
from shared.notes.guide import SectionContent, StudyGuideV2, cited_claims
from shared.notes.visuals.specs import VisualSpec

SAMPLE = json.loads(Path("tests/fixtures/guides/photosynthesis.json").read_text())
visual = TypeAdapter(VisualSpec)


def test_sample_is_valid_and_published_schema_is_current():
    guide = StudyGuideV2.model_validate(SAMPLE)
    assert cited_claims(guide.model_dump()) <= set(guide.claims_index)
    published = json.loads(Path("docs/study_guide_v2.schema.json").read_text())
    assert published == StudyGuideV2.model_json_schema()


@pytest.mark.parametrize("field", ["svg", "icon_svg", "image_data_uri", "html"])
def test_markup_and_image_fields_are_rejected(field):
    for place in ("section", "block"):
        guide = deepcopy(SAMPLE)
        target = guide["sections"][0] if place == "section" else guide["sections"][0]["blocks"][2]
        target[field] = "<svg/>"
        with pytest.raises(ValidationError):
            StudyGuideV2.model_validate(guide)


def test_unknown_claims_and_sources_are_rejected():
    guide = deepcopy(SAMPLE)
    guide["self_quiz"][0]["claims"] = ["c99"]
    with pytest.raises(ValidationError, match="claims index"):
        StudyGuideV2.model_validate(guide)
    guide = deepcopy(SAMPLE)
    guide["claims_index"]["c1"] = ["S9"]
    with pytest.raises(ValidationError, match="known sources"):
        StudyGuideV2.model_validate(guide)


@pytest.mark.parametrize(
    "spec",
    [
        {
            "kind": "labeled_structure",
            "illustration": "leaf",
            "labels": [{"part": "tip", "text": "Tip"}, {"part": "nucleus", "text": "No"}],
        },
        {
            "kind": "venn",
            "sets": [{"label": "A"}, {"label": "B"}],
            "overlaps": [{"sets": [0, 2], "items": ["x"]}],
        },
        {
            "kind": "concept_map",
            "nodes": [{"id": i, "label": i} for i in "ABC"],
            "edges": [
                {"source": "A", "target": "B", "label": "x"},
                {"source": "A", "target": "Z", "label": "y"},
            ],
        },
        {
            "kind": "bar_chart",
            "unit": "J",
            "y_label": "Energy",
            "points": [{"label": "a", "value": float("nan")}, {"label": "b", "value": 1}],
        },
        {
            "kind": "cycle",
            "stages": [
                {"label": role, "role": role} for role in ("main", "input", "output", "warning")
            ],
        },
    ],
)
def test_undrawable_specs_are_rejected(spec):
    with pytest.raises(ValidationError):
        visual.validate_python(spec)


def test_writer_grammar_covers_every_type_at_a_fraction_of_the_size():
    text = describe(SectionContent)
    schema = SectionContent.model_json_schema()
    for name in schema["$defs"]:
        assert f"\n{name} = " in text
    assert len(text) < len(json.dumps(schema)) / 3


def test_runtime_copy_is_identical():
    if TARGET.parent.is_dir():
        assert files(TARGET) == files(SOURCE), "Run: python -m scripts.sync_shared"
