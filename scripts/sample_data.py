"""Synthetic learning material shared by seeding, offline rendering and smoke tests."""

from io import BytesIO

from PIL import Image, ImageDraw

STUDY_GUIDE = {
    "title": "Cell Biology: A Study Guide",
    "introduction": "Compare cell structures and explain how they support life.",
    "sections": [
        {
            "heading": "Cell structures",
            "paragraphs": ["Cells are the basic units of life."],
            "bullet_points": ["Membranes regulate transport.", "Ribosomes build proteins."],
            "key_concepts": [
                {
                    "term": "Nucleus",
                    "explanation": "Stores genetic information in eukaryotic cells.",
                }
            ],
            "examples": ["Plant cells have chloroplasts; animal cells do not."],
            "tables": [
                {
                    "headers": ["Structure", "Function"],
                    "rows": [["Membrane", "Transport"], ["Nucleus", "Genetic information"]],
                }
            ],
            "summary": "Organelles have specialized functions.",
            "visuals": [
                {
                    "location": "input",
                    "source_id": "slide-01",
                    "extension": "png",
                    "caption": "Synthetic cell diagram",
                }
            ],
        }
    ],
    "summary": "Explain each structure in your own words.",
    "references": ["Synthetic StudyCore test notes; not a scientific citation"],
}
EXTRACTED = {
    "concepts": [
        {
            "name": "Cell membrane",
            "explanation": "Regulates transport",
            "source_ids": ["notes"],
            "requires_research": False,
        }
    ],
    "knowledge_gaps": [],
    "suggested_visuals": ["Cell diagram"],
}
RESEARCH = {"topics": ["Cell biology"], "findings": ["Synthetic research fixture"], "sources": []}
NOTES = (
    "Cells are the basic units of life. Membranes control transport. Ribosomes build proteins.\n"
)


def slide_image(index: int) -> bytes:
    image = Image.new("RGB", (800, 450), "#eef4fb")
    draw = ImageDraw.Draw(image)
    draw.text(
        (35, 30), f"StudyCore synthetic slide {index}: Cell biology", fill="#19334d", font_size=26
    )
    draw.ellipse((240, 115, 560, 360), outline="#386d9b", width=5)
    draw.ellipse((350, 190, 450, 280), fill="#b4cce4")
    draw.text((365, 225), "DNA", fill="#19334d", font_size=20)
    output = BytesIO()
    image.save(output, format="PNG")
    return output.getvalue()
