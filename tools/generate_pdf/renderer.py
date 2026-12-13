"""Pure PDF layout: no S3, arbitrary paths, HTML, URLs, or model calls."""

import warnings
from collections.abc import Callable
from io import BytesIO

from PIL import Image as PillowImage
from PIL import UnidentifiedImageError
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.pdfgen.canvas import Canvas
from reportlab.platypus import (
    Image,
    KeepTogether,
    LongTable,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    TableStyle,
)

from shared.exceptions import ToolError, too_large
from shared.models import StudyGuide, VisualReference
from tools.generate_pdf.diagrams import render_diagram
from tools.generate_pdf.text import scientific_text

PAGE_WIDTH = 612
PAGE_HEIGHT = 792
MARGIN = 48
CONTENT_WIDTH = PAGE_WIDTH - 2 * MARGIN
MAX_IMAGE_PIXELS = 20_000_000


class BoundedBuffer(BytesIO):
    def __init__(self, limit: int):
        super().__init__()
        self.limit = limit

    def write(self, data: bytes) -> int:
        if self.tell() + len(data) > self.limit:
            raise too_large()
        return super().write(data)


def render_image(data: bytes, reference: VisualReference) -> Image:
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", PillowImage.DecompressionBombWarning)
            with PillowImage.open(BytesIO(data)) as source:
                expected = "PNG" if reference.extension == "png" else "JPEG"
                if source.format != expected or source.width * source.height > MAX_IMAGE_PIXELS:
                    raise ValueError("Invalid image format or dimensions")
                source.load()
                normalized = source.convert("RGB")
                normalized.thumbnail((1600, 1600))
                output = BytesIO()
                normalized.save(output, format="PNG")
                output.seek(0)
                scale = min(CONTENT_WIDTH / normalized.width, 280 / normalized.height, 1)
                return Image(
                    output, width=normalized.width * scale, height=normalized.height * scale
                )
    except (
        ValueError,
        OSError,
        UnidentifiedImageError,
        PillowImage.DecompressionBombWarning,
        PillowImage.DecompressionBombError,
    ) as exc:
        raise ToolError(
            "invalid_content", "Visual must be a valid bounded PNG or JPEG image"
        ) from exc


def render_pdf(
    guide: StudyGuide, load_visual: Callable[[VisualReference], bytes], limit: int
) -> bytes:
    output = BoundedBuffer(limit)
    styles = getSampleStyleSheet()
    styles["BodyText"].fontSize = 10
    styles["BodyText"].leading = 15
    styles["BodyText"].spaceAfter = 8
    styles.add(
        ParagraphStyle("Caption", parent=styles["BodyText"], alignment=TA_CENTER, fontSize=9)
    )

    def paragraph(text: str, style: str = "BodyText") -> Paragraph:
        # ReportLab parses a small markup language; escaping makes all user text literal.
        return Paragraph(scientific_text(text, markup=True).replace("\n", "<br/>"), styles[style])

    story = [paragraph(guide.title, "Title"), Spacer(1, 12)]
    if guide.introduction:
        story.append(paragraph(guide.introduction))
    for section in guide.sections:
        story.append(paragraph(section.heading, "Heading1"))
        story.extend(paragraph(text) for text in section.paragraphs)
        story.extend(
            Paragraph(scientific_text(text, markup=True), styles["BodyText"], bulletText="\u2022")
            for text in section.bullet_points
        )
        for concept in section.key_concepts:
            story.append(paragraph(concept.term, "Heading3"))
            story.append(paragraph(concept.explanation))
        for example in section.examples:
            story.append(paragraph("Example", "Heading3"))
            story.append(paragraph(example))
        for table in section.tables:
            rows = [[paragraph(value) for value in table.headers]]
            rows.extend([paragraph(value) for value in row] for row in table.rows)
            rendered_table = LongTable(
                rows,
                colWidths=[CONTENT_WIDTH / len(table.headers)] * len(table.headers),
                repeatRows=1,
                splitInRow=1,
            )
            rendered_table.setStyle(
                TableStyle(
                    [
                        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e8eef5")),
                        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#c4cdd6")),
                        ("VALIGN", (0, 0), (-1, -1), "TOP"),
                        ("LEFTPADDING", (0, 0), (-1, -1), 8),
                        ("RIGHTPADDING", (0, 0), (-1, -1), 8),
                    ]
                )
            )
            story.extend([rendered_table, Spacer(1, 12)])
        for diagram in section.diagrams:
            story.append(
                KeepTogether(
                    [
                        paragraph(diagram.title, "Heading3"),
                        render_diagram(diagram),
                        paragraph(
                            diagram.caption + " Sources: " + ", ".join(diagram.source_ids),
                            "Caption",
                        ),
                    ]
                )
            )
        for reference in section.visuals:
            image = render_image(load_visual(reference), reference)
            story.append(KeepTogether([image, paragraph(reference.caption, "Caption")]))
        if section.summary:
            story.extend([paragraph("Section summary", "Heading3"), paragraph(section.summary)])
    if guide.summary:
        story.extend([paragraph("Summary", "Heading1"), paragraph(guide.summary)])
    if guide.references:
        story.append(paragraph("References", "Heading1"))
        story.extend(
            paragraph(f"{index}. {text}") for index, text in enumerate(guide.references, 1)
        )

    def page_number(canvas, document):
        canvas.saveState()
        canvas.setFont("Helvetica", 9)
        canvas.setFillColor(colors.HexColor("#536273"))
        canvas.drawRightString(PAGE_WIDTH - MARGIN, 26, f"Page {document.page}")
        canvas.restoreState()

    document = SimpleDocTemplate(
        output,
        pagesize=(PAGE_WIDTH, PAGE_HEIGHT),
        rightMargin=MARGIN,
        leftMargin=MARGIN,
        topMargin=MARGIN,
        bottomMargin=MARGIN,
        title=guide.title,
        author="StudyCore",
    )

    def deterministic_canvas(*args, **kwargs):
        kwargs["invariant"] = 1
        return Canvas(*args, **kwargs)

    document.build(
        story, onFirstPage=page_number, onLaterPages=page_number, canvasmaker=deterministic_canvas
    )
    return output.getvalue()
