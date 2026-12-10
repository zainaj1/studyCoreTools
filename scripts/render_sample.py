from pathlib import Path

from scripts.sample_data import STUDY_GUIDE, slide_image
from shared.models import StudyGuide
from tools.generate_pdf.renderer import render_pdf


def main():
    output = Path("build/sample-study-guide.pdf")
    output.parent.mkdir(exist_ok=True)
    output.write_bytes(
        render_pdf(
            StudyGuide.model_validate(STUDY_GUIDE), lambda reference: slide_image(1), 10_000_000
        )
    )
    print(output)


if __name__ == "__main__":
    main()
