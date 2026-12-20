"""The v2 renderer: what reaches the page, what is trusted, and how pages break."""

import copy
import hashlib
import json
import logging
import re
from io import BytesIO
from pathlib import Path

import pypdfium2
import pytest
from PIL import Image
from pypdf import PdfReader
from weasyprint import HTML
from weasyprint.urls import FatalURLFetchingError

from shared.handler import handle
from shared.key_resolver import JobKeys
from shared.models import FiguresRequest, JobRequest, SaveArtifactRequest
from shared.notes.guide import StudyGuideV2
from shared.source_names import source_id_for
from tests.fixtures.photos import encoded, photo
from tools.clean_figures.service import execute as clean_figures
from tools.generate_pdf.note import BundledFiles, note_html, render_note, rich
from tools.generate_pdf.service import execute as generate_pdf
from tools.save_artifact.service import execute as save_artifact

NOTE_FOLDER = (Path(__file__).parents[2] / "tools" / "generate_pdf").as_uri()
GUIDES = Path(__file__).parents[1] / "fixtures" / "guides"
NAMES = ("photosynthesis", "membrane_transport", "sorting_algorithms")


def load(name):
    return json.loads((GUIDES / f"{name}.json").read_text())


def picture(figure_id="S2.1"):
    output = BytesIO()
    Image.new("RGB", (640, 480), "#dfeeff").save(output, "JPEG")
    return output.getvalue()


def html_for(content):
    return note_html(StudyGuideV2.model_validate(content), picture)


def pages_of(content):
    pdf = render_note(StudyGuideV2.model_validate(content), picture)
    return pdf, [page.extract_text() for page in PdfReader(BytesIO(pdf)).pages]


def flat(text):
    return re.sub(r"\s+", "", text)


@pytest.mark.parametrize("name", NAMES)
def test_guides_render_completely_and_repeatably(name):
    content = load(name)
    pdf, pages = pages_of(content)
    assert pdf == render_note(StudyGuideV2.model_validate(content), picture)
    text = flat("".join(pages))
    for section in content["sections"]:
        assert flat(section["title"]) in text
        for question in section["cue_questions"]:
            assert flat(re.sub(r"[_^]\{(.+?)\}", r"\1", question))[:20] in text
    for source in content["sources"]:
        assert f"[{source['key']}]" in text and flat(source["label"]) in text
    assert "{" not in text and "**" not in text


@pytest.mark.parametrize("name", NAMES)
def test_only_bundled_fonts_are_embedded(name):
    """A system font would mean a character that production cannot show."""
    pdf, _ = pages_of(load(name))
    fonts = set(re.findall(rb"/BaseFont/(?:[A-Z]{6}\+)?([A-Za-z-]+)", pdf))
    for page in PdfReader(BytesIO(pdf)).pages:
        fonts |= {f["/BaseFont"].split("+")[-1].encode() for f in (
            font.get_object() for font in page["/Resources"]["/Font"].values())}  # fmt: skip
    allowed = (b"Nunito", b"Caveat", b"StudyCore")
    assert fonts and all(font.lstrip(b"/").startswith(allowed) for font in fonts), fonts


@pytest.mark.parametrize("name", NAMES)
def test_nothing_is_cut_off_and_pages_are_used(name):
    pdf, _ = pages_of(load(name))
    document = pypdfium2.PdfDocument(pdf)
    for number, page in enumerate(document):
        image = page.render(scale=1).to_pil().convert("L").point(lambda v: 255 if v < 235 else 0)
        left, _, right, bottom = image.getbbox()
        assert left > 25 and right < image.width - 25 and bottom < image.height - 15
        if number < len(document) - 1:
            # Ignoring the footer, content reaches well down every page but the last.
            body = image.crop((0, 0, image.width, image.height - 50))
            assert body.getbbox()[3] > image.height * 0.6


def test_section_heading_never_ends_a_page():
    base = load("photosynthesis")
    for count in range(1, 11, 3):
        content = copy.deepcopy(base)
        bullets = content["sections"][0]["blocks"][0]
        bullets["items"] = [bullets["items"][0]] * count
        content["sections"] *= 3
        for number, section in enumerate(content["sections"], 1):
            content["sections"][number - 1] = {
                **section, "id": f"sec{number}", "title": f"Heading{number}"}  # fmt: skip
        _, pages = pages_of(content)
        for number in range(1, len(content["sections"]) + 1):
            page = next(flat(text) for text in pages if f"Heading{number}" in flat(text))
            after = page.split(f"Heading{number}", 1)[1]
            assert "chloroplastofleaf" in after or "Calvincycle" in after


def test_text_is_never_markup():
    content = load("photosynthesis")
    content["title"] = "<script>alert(1)</script>"
    content["sections"][0]["blocks"][0]["items"][0]["text"] = (
        '<img src="file:///etc/passwd"> & **x**'
    )
    html = html_for(content)
    assert "<script" not in html and "&lt;img src=" in html
    assert '<span class="term">x</span>' in html


def test_inline_grammar():
    assert rich("**CO_{2}** and x^{n+1}, H₂O") == (
        '<span class="term">CO<sub>2</sub></span> and x<sup>n+1</sup>, H<sub>2</sub>O'
    )
    assert rich("a ** b <i>") == "a  b &lt;i&gt;"


def test_claims_become_source_chips():
    html = html_for(load("membrane_transport"))
    assert '<span class="src web">[W1]</span>' in html
    caption = html.split("Water and solute on two sides of a membrane")[1].split("</figcaption>")[0]
    assert caption.count("[S2]") == 1
    assert "added from the web" in html
    assert "added from the web" not in html_for(load("sorting_algorithms"))


def test_undrawable_visual_is_dropped_with_a_warning(caplog):
    content = load("photosynthesis")
    flow = content["sections"][1]["blocks"][0]
    flow["spec"]["steps"] = [{"label": "Electronmicroscopically" + "x" * 17}] * 8
    with caplog.at_level(logging.WARNING, logger="studycore.tools"):
        html = html_for(content)
    assert "visual_dropped kind=process_flow" in caplog.text
    assert "Electronmicroscopically" not in html and flow["caption"] not in html


def test_missing_characters_are_reported(caplog):
    content = load("photosynthesis")
    content["subtitle"] = "光合作用"
    with caplog.at_level(logging.WARNING, logger="studycore.tools"):
        html_for(content)
    assert "glyphs_missing characters=U+4F5C" in caplog.text


@pytest.mark.parametrize(
    "url",
    ["https://example.com/a.png", "file:///etc/passwd", "data:text/css,body{}",
     "templates/../service.py", "templates/%2e%2e/service.py"],
)  # fmt: skip
def test_renderer_opens_only_its_own_files(url):
    base = Path(note_html.__code__.co_filename).parent.as_uri() + "/"
    html = HTML(string=f'<img src="{url}">', base_url=base, url_fetcher=BundledFiles())
    with pytest.raises(FatalURLFetchingError, match="outside file"):
        html.write_pdf()


def call(deps, name, model, service, **arguments):
    return handle({"job_id": "test-job", **arguments}, None, name, model, service, deps)


def guide_with_figure():
    content = load("membrane_transport")
    assert any(b["type"] == "slide_figure" for s in content["sections"] for b in s["blocks"])
    return content


def test_cleaned_figure_is_rendered_end_to_end(deps):
    keys = JobKeys(deps.authorizer.authorize("test-job"))
    image, box = photo()
    deps.storage.write_binary(
        keys.prefix + "inputs/IMG_2042.jpg", encoded(image), "image/jpeg", 5_000_000
    )
    figure = {"figure_id": "S2.1", "source_id": source_id_for("IMG_2042.jpg"),
              "file_name": "IMG_2042.jpg", "box": box}  # fmt: skip
    result = call(deps, "clean_figures", FiguresRequest, clean_figures, figures=[figure])
    assert result["figures"][0]["accepted"]
    saved = call(
        deps, "save_artifact", SaveArtifactRequest, save_artifact,
        artifact_type="study_guide", content=guide_with_figure(),
    )  # fmt: skip
    assert saved["status"] == "saved"
    assert call(deps, "generate_pdf", JobRequest, generate_pdf)["status"] == "generated"
    pages = PdfReader(BytesIO(deps.storage.objects[keys.pdf()][0])).pages
    assert len({image.data for page in pages for image in page.images}) == 1


@pytest.mark.parametrize("problem", ["no manifest", "unlisted", "changed file", "missing file"])
def test_any_other_image_is_rejected(deps, problem):
    keys = JobKeys(deps.authorizer.authorize("test-job"))
    image = picture()
    listed = {"S2.1": hashlib.sha256(image).hexdigest()}
    if problem != "missing file":
        stored = image + b"x" if problem == "changed file" else image
        deps.storage.write_binary(keys.figure("S2.1"), stored, "image/jpeg", 100_000)
    if problem != "no manifest":
        figures = {} if problem == "unlisted" else listed
        deps.storage.write_json(keys.figure_manifest(), {"figures": figures}, 10_000)
    call(deps, "save_artifact", SaveArtifactRequest, save_artifact,
         artifact_type="study_guide", content=guide_with_figure())  # fmt: skip
    result = call(deps, "generate_pdf", JobRequest, generate_pdf)
    assert result["error"]["code"] == "invalid_content"
    assert keys.pdf() not in deps.storage.objects


@pytest.mark.parametrize("field", ["svg", "image_data_uri", "icon_svg"])
def test_guides_cannot_supply_their_own_markup(deps, field):
    content = load("photosynthesis")
    visual = next(b for b in content["sections"][0]["blocks"] if b["type"] == "visual")
    visual[field] = "<svg/>"
    result = call(deps, "save_artifact", SaveArtifactRequest, save_artifact,
                  artifact_type="study_guide", content=content)  # fmt: skip
    assert result["error"]["code"] == "invalid_content"


@pytest.mark.parametrize(
    ("name", "heading", "first"),
    [("quiz", "Test yourself", "Answer:"), ("sources", "Sources", "[S1]")],
)
def test_closing_heading_never_ends_a_page(name, heading, first):
    html = html_for(load("sorting_algorithms"))
    body = html.index(">", html.index("<body")) + 1
    part = html[html.index(f'<section class="{name}">') :]
    for height in range(560, 720, 10):  # Push the part down across the end of the page.
        content = f'{html[:body]}<div style="height:{height}pt"></div>{part}'
        pdf = HTML(
            string=content, base_url=f"{NOTE_FOLDER}/", url_fetcher=BundledFiles()
        ).write_pdf()
        pages = [page.extract_text() for page in PdfReader(BytesIO(pdf)).pages]
        assert all(first in page for page in pages if heading in page), height


def test_quiz_questions_are_numbered_in_order():
    content = load("sorting_algorithms")
    text = "".join(pages_of(content)[1])
    quiz = text[text.index("Test yourself") :]
    assert re.findall(r"(?m)^\s*(\d)\. ", quiz) == ["1", "2", "3"]


def test_cue_questions_stay_whole_beside_their_heading():
    """They were once split at the end of a page, then printed over each other on the next."""
    questions = [
        "Why does osmosis not require an energy input at all?",
        "How can you identify the direction of osmosis in a diagram?",
        "What is osmosis and what drives the direction of water movement?",
    ]
    content = load("membrane_transport")
    content["sections"][1].update(title="Osmosis heading", cue_questions=questions)
    html = html_for(content)
    body = html.index(">", html.index("<body")) + 1
    starts = [found.start() for found in re.finditer('<section class="section">', html)]
    part = html[starts[1] : starts[2]]
    for height in range(480, 660, 12):  # Push the section down across the end of the page.
        filler = f'{html[:body]}<div style="height:{height}pt"></div>{part}'
        pdf = HTML(
            string=filler, base_url=f"{NOTE_FOLDER}/", url_fetcher=BundledFiles()
        ).write_pdf()
        pages = [flat(page.extract_text()) for page in PdfReader(BytesIO(pdf)).pages]
        home = next(page for page in pages if "Osmosisheading" in page)
        for question in map(flat, questions):
            assert sum(page.count(question) for page in pages) == home.count(question) == 1, height


def test_short_sections_leave_room_for_their_cue_questions():
    content = load("sorting_algorithms")
    claim = next(iter(content["claims_index"]))
    block = {"type": "definition", "term": "T", "definition": "Short", "claims": [claim]}
    question = "How can you tell which way the water moves in a diagram with two sides?"
    content["sections"] = [
        {**content["sections"][0], "id": f"sec{n}", "title": f"Part {n}", "blocks": [block],
         "cue_questions": [question, question, f"Last one{n}?"]}
        for n in range(1, 7)
    ]  # fmt: skip
    for page in pypdfium2.PdfDocument(pages_of(content)[0]):
        layer, marks = page.get_textpage(), []
        for word in ("Ask yourself", "Last one"):
            search = layer.search(word)
            while match := search.get_next():
                marks.append((layer.get_charbox(match[0])[1], word))
        order = [word for _, word in sorted(marks, reverse=True)]
        assert order == ["Ask yourself", "Last one"] * (len(order) // 2)
