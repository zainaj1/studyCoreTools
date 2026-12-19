"""Turn a figure in a slide photo into a straight, evenly lit crop, or refuse it."""

from io import BytesIO

import cv2
import numpy as np
import pypdfium2
from PIL import Image, ImageOps

MAX_PIXELS = 60_000_000
MAX_SIDE = 1200  # Of the finished figure.
WORKING_SIDE = 3000
MIN_WIDTH, MIN_HEIGHT = 280, 160
MIN_SHARPNESS = 0.135  # See sharpness(); labels stop being readable around here.
MAX_SLIDE_SHARE = 0.8  # A crop this large is the slide itself, not a figure on it.
PADDING = 0.015


class FigureRejected(ValueError):
    """The figure cannot be used. The message is a short reason code."""


def load_page(data: bytes, content_type: str, page: int) -> np.ndarray:
    """The upright page as intake saw it, so its box fractions still apply."""
    try:
        if content_type == "application/pdf":
            document = pypdfium2.PdfDocument(data)
            if not 1 <= page <= len(document):
                raise FigureRejected("missing_page")
            sheet = document[page - 1]
            scale = min(WORKING_SIDE / max(sheet.get_size()), 6)
            image = sheet.render(scale=scale).to_pil()
        else:
            if page != 1:
                raise FigureRejected("missing_page")
            image = Image.open(BytesIO(data), formats=("PNG", "JPEG"))
            if image.width * image.height > MAX_PIXELS:
                raise FigureRejected("too_large")
            image = ImageOps.exif_transpose(image)
        if "A" in image.getbands() or "transparency" in image.info:
            layer = image.convert("RGBA")
            image = Image.new("RGB", image.size, "white")
            image.paste(layer, mask=layer.getchannel("A"))
        image = image.convert("RGB")
        image.thumbnail((WORKING_SIDE, WORKING_SIDE))
        return np.asarray(image)
    except FigureRejected:
        raise
    except Exception:  # noqa: BLE001 - any decoder failure means the same thing here
        raise FigureRejected("unreadable") from None


def corners_of(box, width, height):
    left, right = box.left * width, box.right * width
    top, bottom = box.top * height, box.bottom * height
    return np.float32([[left, top], [right, top], [right, bottom], [left, bottom]])


def find_slide(image, corners):
    """The four corners of the slide or screen around the figure, clockwise from top left."""
    height, width = image.shape[:2]
    scale = 800 / max(height, width)
    small = cv2.resize(image, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
    gray = cv2.GaussianBlur(cv2.cvtColor(small, cv2.COLOR_RGB2GRAY), (5, 5), 0)
    _, bright = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    edges = cv2.dilate(cv2.Canny(gray, 40, 120), np.ones((5, 5), np.uint8))
    best = None
    for mask in (edges, bright):
        contours, _ = cv2.findContours(mask, cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)
        for contour in contours:
            hull = cv2.convexHull(contour)
            quad = cv2.approxPolyDP(hull, 0.02 * cv2.arcLength(hull, True), True)
            area = cv2.contourArea(quad)
            if len(quad) != 4 or area < 0.2 * small.shape[0] * small.shape[1]:
                continue
            points = quad.reshape(4, 2).astype(np.float32) / scale
            # The whole figure must lie on the slide, give or take the border line.
            inside = [cv2.pointPolygonTest(points, tuple(map(float, c)), True) for c in corners]
            if min(inside) < -0.02 * max(height, width):
                continue
            if best is None or area > best[0]:
                best = area, points
    if best is None:
        return None
    points = best[1]
    sums, differences = points.sum(axis=1), points[:, 0] - points[:, 1]
    ordered = [sums.argmin(), differences.argmax(), sums.argmax(), differences.argmin()]
    return points[ordered] if len(set(ordered)) == 4 else None


def straighten(image, corners):
    """Undo the camera angle, and move the figure's corners along with the pixels."""
    slide = find_slide(image, corners)
    if slide is None:
        return image, corners
    top_left, top_right, bottom_right, bottom_left = slide
    width = round(
        max(np.linalg.norm(top_right - top_left), np.linalg.norm(bottom_right - bottom_left))
    )
    height = round(
        max(np.linalg.norm(bottom_left - top_left), np.linalg.norm(bottom_right - top_right))
    )
    if min(width, height) < MIN_HEIGHT or not 0.3 < width / height < 4:
        return image, corners
    target = np.float32([[0, 0], [width, 0], [width, height], [0, height]])
    transform = cv2.getPerspectiveTransform(slide, target)
    flat = cv2.warpPerspective(image, transform, (width, height), flags=cv2.INTER_CUBIC)
    return flat, cv2.perspectiveTransform(corners[None], transform)[0]


def crop_to(image, corners):
    height, width = image.shape[:2]
    pad = PADDING * max(width, height)
    left, top = np.maximum(corners.min(axis=0) - pad, 0).astype(int)
    right, bottom = np.minimum(corners.max(axis=0) + pad, (width, height)).astype(int)
    if (right - left) * (bottom - top) > MAX_SLIDE_SHARE * width * height:
        raise FigureRejected("whole_slide")
    if right - left < MIN_WIDTH or bottom - top < MIN_HEIGHT:
        raise FigureRejected("too_small")
    return image[top:bottom, left:right]


def sharpness(image):
    """How abrupt the strongest edges are, relative to the figure's own contrast.

    The plain variance of the Laplacian also falls when a figure is merely sparse or pale.
    """
    gray = cv2.cvtColor(image, cv2.COLOR_RGB2GRAY)
    scale = min(1, 800 / max(gray.shape))
    gray = cv2.resize(gray, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
    gray = cv2.GaussianBlur(gray, (3, 3), 0)  # Stops sensor noise from passing as detail.
    dark, light = np.percentile(gray, (0.5, 99.5))
    if light - dark < 12:
        return 0
    return np.percentile(np.abs(cv2.Laplacian(gray, cv2.CV_64F)), 99.7) / (light - dark)


def even_lighting(image):
    """Turn a tinted or unevenly lit light background white. Photographs are left alone."""
    side = max(image.shape[:2])
    size = max(15, side // 20) | 1
    small = cv2.resize(image, None, fx=0.25, fy=0.25, interpolation=cv2.INTER_AREA)
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (max(5, size // 2) | 1,) * 2)
    background = cv2.morphologyEx(small, cv2.MORPH_CLOSE, kernel)
    background = cv2.GaussianBlur(background, (0, 0), size / 4)
    near = np.abs(small.astype(int) - background).max(axis=2) < 18
    if near.mean() < 0.5 or np.median(background) < 110:
        return image
    paper = np.median(background.reshape(-1, 3), axis=0)
    # Only lighting varies smoothly; a coloured panel should keep its colour.
    uneven = np.abs(background - paper).max(axis=2)
    background = np.where((uneven < 70)[..., None], background, paper).astype(np.float32)
    background = cv2.resize(background, (image.shape[1], image.shape[0]))
    gain = np.clip(250 / np.maximum(background, 1), 0.9, 2.2)
    return np.clip(image * gain, 0, 255).astype(np.uint8)


def clean_figure(data: bytes, content_type: str, page: int, box) -> tuple[bytes, int, int]:
    """Return (JPEG bytes, width, height), or raise FigureRejected."""
    image = load_page(data, content_type, page)
    corners = corners_of(box, image.shape[1], image.shape[0])
    if content_type != "application/pdf":
        image, corners = straighten(image, corners)
    figure = crop_to(image, corners)
    if sharpness(figure) < MIN_SHARPNESS:
        raise FigureRejected("blurry")
    scale = min(1, MAX_SIDE / max(figure.shape[:2]))
    if scale < 1:
        figure = cv2.resize(figure, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
    if content_type != "application/pdf":
        figure = even_lighting(figure)
        figure = cv2.bilateralFilter(figure, 5, 18, 5)
        soft = cv2.GaussianBlur(figure, (0, 0), 1.4)
        figure = cv2.addWeighted(figure, 1.5, soft, -0.5, 0)
    output = BytesIO()
    Image.fromarray(figure).save(output, "JPEG", quality=85, optimize=True)
    return output.getvalue(), figure.shape[1], figure.shape[0]
