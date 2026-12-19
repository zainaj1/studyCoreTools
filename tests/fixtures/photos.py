"""A drawn lecture slide, and a synthetic phone photo of it with known distortions."""

from io import BytesIO

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

SLIDE = (1600, 900)
FIGURE = (860, 250, 1500, 780)  # Pixels on the slide: left, top, right, bottom.


def slide_image():
    image = Image.new("RGB", SLIDE, "white")
    draw = ImageDraw.Draw(image)
    title, text = ImageFont.load_default(64), ImageFont.load_default(34)
    draw.text((80, 60), "Osmosis across a membrane", "#1a3355", title)
    for row, line in enumerate(
        ("Water moves by osmosis", "From dilute to concentrated", "Passive")
    ):
        draw.text((90, 260 + 90 * row), f"-  {line}", "#222222", text)
    left, top, right, bottom = FIGURE
    draw.rectangle(FIGURE, outline="#222222", width=4, fill="#dff1ff")
    middle = (left + right) // 2
    for y in range(top + 10, bottom, 40):
        draw.line((middle, y, middle, y + 22), "#b04a2a", 8)
    rng = np.random.default_rng(1)
    for count, start, stop in ((10, left + 30, middle - 50), (38, middle + 30, right - 40)):
        for _ in range(count):
            x, y = rng.integers(start, stop), rng.integers(top + 70, bottom - 40)
            draw.ellipse((x, y, x + 18, y + 18), fill="#d2691e", outline="#5a2a0a", width=2)
    draw.text((left + 60, top + 14), "dilute", "#111111", text)
    draw.text((middle + 40, top + 14), "concentrated", "#111111", text)
    return np.asarray(image)


def photo(*, blur=0.0, size=(2016, 1512), angle=0.07):
    """Return (RGB photo, box fractions of the figure in it)."""
    slide, (width, height) = slide_image(), size
    h, w = slide.shape[:2]
    quad = np.float32([
        [width * (0.10 + angle), height * 0.20], [width * 0.90, height * (0.12 + angle / 2)],
        [width * (0.95 - angle / 2), height * 0.80], [width * 0.07, height * (0.86 - angle / 3)],
    ])  # fmt: skip
    transform = cv2.getPerspectiveTransform(np.float32([[0, 0], [w, 0], [w, h], [0, h]]), quad)
    room = np.full((height, width, 3), (58, 50, 46), np.uint8)
    scene = cv2.warpPerspective(
        slide, transform, size, dst=room, borderMode=cv2.BORDER_TRANSPARENT, flags=cv2.INTER_AREA
    ).astype(np.float32)
    y, x = np.mgrid[0:height, 0:width]
    light = 0.62 + 0.30 * np.exp(-(((x - width * 0.3) / width) ** 2 + (y / height) ** 2) * 2.5)
    scene *= light[..., None] * np.float32([1.0, 0.93, 0.78])  # Warm, uneven room light.
    if blur:
        scene = cv2.GaussianBlur(scene, (0, 0), blur)
    scene += np.random.default_rng(0).normal(0, 5, scene.shape)
    left, top, right, bottom = FIGURE
    corners = np.float32([[[left, top], [right, top], [right, bottom], [left, bottom]]])
    found = cv2.perspectiveTransform(corners, transform)[0] / np.float32(size)
    (x1, y1), (x2, y2) = found.min(axis=0), found.max(axis=0)
    box = dict(zip(("left", "top", "right", "bottom"), map(float, (x1, y1, x2, y2)), strict=True))
    return np.clip(scene, 0, 255).astype(np.uint8), box


def encoded(image, format="JPEG", **options):
    output = BytesIO()
    Image.fromarray(image).save(output, format, **options)
    return output.getvalue()
