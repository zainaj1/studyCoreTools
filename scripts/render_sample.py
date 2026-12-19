"""Render the sample guides offline, for a quick look at the template."""

import json
from io import BytesIO
from pathlib import Path

from PIL import Image

from shared.notes.guide import StudyGuideV2
from shared.notes.visuals.canvas import PAPER
from tools.generate_pdf.note import render_note

ROOT = Path(__file__).resolve().parents[1]


def placeholder(figure_id):
    output = BytesIO()
    Image.new("RGB", (640, 420), PAPER).save(output, "JPEG")
    return output.getvalue()


def main():
    folder = ROOT / "build" / "samples"
    folder.mkdir(parents=True, exist_ok=True)
    for source in sorted((ROOT / "tests" / "fixtures" / "guides").glob("*.json")):
        guide = StudyGuideV2.model_validate(json.loads(source.read_text()))
        target = folder / f"{source.stem}.pdf"
        target.write_bytes(render_note(guide, placeholder))
        print(target.relative_to(ROOT))


if __name__ == "__main__":
    main()
