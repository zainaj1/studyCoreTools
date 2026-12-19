"""Render the sample guides offline, with a figure cropped from a synthetic phone photo."""

import json
from pathlib import Path

from shared.models import Box
from shared.notes.guide import StudyGuideV2
from tests.fixtures.photos import encoded, photo
from tools.clean_figures.cleanup import clean_figure
from tools.generate_pdf.note import render_note

ROOT = Path(__file__).resolve().parents[1]


def sample_figure(figure_id):
    image, box = photo()
    return clean_figure(encoded(image), "image/jpeg", 1, Box(**box))[0]


def main():
    folder = ROOT / "build" / "samples"
    folder.mkdir(parents=True, exist_ok=True)
    for source in sorted((ROOT / "tests" / "fixtures" / "guides").glob("*.json")):
        guide = StudyGuideV2.model_validate(json.loads(source.read_text()))
        target = folder / f"{source.stem}.pdf"
        target.write_bytes(render_note(guide, sample_figure))
        print(target.relative_to(ROOT))


if __name__ == "__main__":
    main()
