import hashlib
import json
from io import BytesIO

import cv2
import numpy as np
import pytest
from PIL import Image

from shared.handler import handle
from shared.key_resolver import JobKeys
from shared.models import Box, FiguresRequest
from shared.source_names import source_id_for
from tests.fixtures import photos
from tests.fixtures.photos import FIGURE, SLIDE, encoded, photo, slide_image
from tools.clean_figures.cleanup import FigureRejected, clean_figure
from tools.clean_figures.service import execute


def fractions(left, top, right, bottom):
    width, height = SLIDE
    return {"left": left / width, "top": top / height, "right": right / width,
            "bottom": bottom / height}  # fmt: skip


def clean(image, box, **options):
    data, width, height = clean_figure(
        encoded(image, quality=90), "image/jpeg", 1, Box(**box), **options
    )
    found = Image.open(BytesIO(data)).convert("RGB")
    assert found.size == (width, height)
    return np.asarray(found)


def test_phone_photo_becomes_a_straight_white_crop():
    image, box = photo()
    figure = clean(image, box)
    height, width = figure.shape[:2]
    assert max(width, height) <= 1200
    left, top, right, bottom = FIGURE
    assert width / height == pytest.approx((right - left) / (bottom - top), abs=0.08)
    corner = figure[4:14, 4:14].reshape(-1, 3).mean(axis=0)  # Slide background beside the figure.
    assert corner.min() > 235 and np.ptp(corner) < 12
    # The left border is a straight, upright line: dark at the same column all the way down.
    dark = figure[int(height * 0.1) : int(height * 0.9), : width // 8].sum(axis=2) < 250
    columns = dark.argmax(axis=1)
    assert dark.any(axis=1).mean() > 0.95 and np.ptp(columns) <= 4


def test_room_around_the_slide_is_never_included():
    figure = clean(*photo(angle=0.09))
    border = np.concatenate([figure[:6], figure[-6:]]).reshape(-1, 3)
    assert np.percentile(border, 1) > 150


@pytest.mark.parametrize(
    "shift", [(0, 0, 0.02, 0.14), (-0.06, -0.05, 0, -0.02), (0.05, 0.04, 0.03, 0.05)]
)
def test_rough_box_still_gives_the_straight_picture(shift):
    image, box = photo()
    moved = zip(box, shift, strict=True)
    rough = clean(image, {side: box[side] + change for side, change in moved})
    left, top, right, bottom = FIGURE
    assert rough.shape[1] / rough.shape[0] == pytest.approx(
        (right - left) / (bottom - top), abs=0.08
    )
    border = np.concatenate([rough[:4], rough[-4:]]).reshape(-1, 3)
    assert border.min() > 150  # Slide background, not the room or the title.


@pytest.mark.parametrize(("blur", "accepted"), [(0, True), (2.5, False)])
def test_soft_photograph_is_judged_by_the_text_around_it(monkeypatch, blur, accepted):
    slide = slide_image().copy()
    left, top, right, bottom = FIGURE
    noise = np.random.default_rng(2).normal(0, 1, (bottom - top, right - left)).astype(np.float32)
    soft = cv2.GaussianBlur(noise, (0, 0), 9)
    soft = 130 + 70 * soft / np.abs(soft).max()
    slide[top:bottom, left:right] = soft[..., None] * np.array([1.0, 0.8, 0.9])
    monkeypatch.setattr(photos, "slide_image", lambda: slide)
    image, box = photo(blur=blur)
    if accepted:
        figure = clean(image, box)
        assert figure.shape[1] > 300
        assert figure[2:5, 50:-50].mean() > 225  # The warm light is gone: bare slide is white.
    else:
        with pytest.raises(FigureRejected, match="blurry"):
            clean(image, box)


@pytest.mark.parametrize(
    "image,box,reason",
    [
        (*photo(blur=4), "blurry"),
        (*photo(size=(640, 480)), "too_small"),
        (slide_image(), fractions(10, 10, 1590, 890), "whole_slide"),
        (np.full((900, 1600, 3), 240, np.uint8), fractions(*FIGURE), "blurry"),
    ],
    ids=["blurry", "small", "whole slide", "blank"],
)
def test_unusable_figures_are_rejected(image, box, reason):
    with pytest.raises(FigureRejected, match=reason):
        clean(image, box)


def test_sparse_line_drawings_are_not_mistaken_for_blur():
    image = np.full((900, 1600, 3), 255, np.uint8)
    image[700:704, 880:1480] = 40
    image[270:704, 880:884] = 40
    assert clean(image, fractions(*FIGURE)).shape[1] >= 600


def test_pdf_page_is_cropped_and_bad_files_are_rejected():
    pages = [Image.fromarray(slide_image()), Image.new("RGB", SLIDE, "white")]
    output = BytesIO()
    pages[1].save(output, "PDF", save_all=True, append_images=[pages[0]], resolution=150)
    box = Box(**fractions(*FIGURE))
    _, width, height = clean_figure(output.getvalue(), "application/pdf", 2, box)
    assert width > height
    for data, kind, page, reason in (
        (output.getvalue(), "application/pdf", 3, "missing_page"),
        (b"not a pdf", "application/pdf", 1, "unreadable"),
        (b"not an image", "image/png", 1, "unreadable"),
    ):
        with pytest.raises(FigureRejected, match=reason):
            clean_figure(data, kind, page, box)


def test_rotated_phone_photo_is_read_upright():
    image, box = photo()
    sideways = Image.fromarray(image).rotate(90, expand=True)
    exif = Image.Exif()
    exif[274] = 6  # "Rotate 90 degrees clockwise to view."
    output = BytesIO()
    sideways.save(output, "JPEG", quality=90, exif=exif)
    _, width, height = clean_figure(output.getvalue(), "image/jpeg", 1, Box(**box))
    assert width > height


def request_for(box, name="slide.jpg", figure_id="S1.1", **extra):
    return {"figure_id": figure_id, "source_id": source_id_for(name), "file_name": name,
            "box": box, **extra}  # fmt: skip


def run(deps, *figures):
    return handle(
        {"job_id": "test-job", "figures": list(figures)},
        None, "clean_figures", FiguresRequest, execute, deps,
    )  # fmt: skip


def test_manifest_lists_only_accepted_figures(deps):
    keys = JobKeys(deps.authorizer.authorize("test-job"))
    image, box = photo()
    deps.storage.write_binary(
        keys.prefix + "inputs/slide.jpg", encoded(image), "image/jpeg", 5_000_000
    )
    whole = {"left": 0.0, "top": 0.0, "right": 1.0, "bottom": 1.0}
    result = run(deps, request_for(box), request_for(whole, figure_id="S1.2"))
    good, bad = result["figures"]
    assert good["accepted"] and good["width"] > 300
    assert not bad["accepted"] and bad["reason"]
    manifest = json.loads(deps.storage.objects[keys.figure_manifest()][0])["figures"]
    stored = deps.storage.objects[keys.figure("S1.1")][0]
    assert manifest == {"S1.1": hashlib.sha256(stored).hexdigest()}
    assert keys.figure("S1.2") not in deps.storage.objects
    # A later run withdraws trust from figures it did not accept itself.
    run(deps, request_for(whole))
    assert json.loads(deps.storage.objects[keys.figure_manifest()][0]) == {"figures": {}}


def test_requests_cannot_reach_other_files_or_names(deps):
    _, box = photo()
    for figure in (
        {**request_for(box), "source_id": "other"},
        {**request_for(box), "file_name": "../secret.png"},
        {**request_for(box), "file_name": "notes.txt", "source_id": source_id_for("notes.txt")},
        {**request_for(box), "figure_id": "../S1"},
        {**request_for(box), "artifact_key": "users/x"},
    ):
        assert run(deps, figure)["error"]["code"] == "invalid_request"
    assert run(deps, request_for(box), request_for(box))["error"]["code"] == "invalid_request"
    assert run(deps, request_for(box))["error"]["code"] == "not_found"
