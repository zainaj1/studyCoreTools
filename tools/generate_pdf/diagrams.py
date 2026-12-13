"""Render validated diagram data into crisp PDF vectors without external assets."""

from math import atan2, cos, sin
from textwrap import wrap

from reportlab.graphics.shapes import Drawing, Line, Polygon, Rect, String
from reportlab.lib import colors

from shared.diagrams import Diagram
from tools.generate_pdf.text import scientific_text

INK = colors.HexColor("#24465b")
FILL = colors.HexColor("#e8f3f4")


def render_diagram(diagram: Diagram) -> Drawing:
    drawing = Drawing(516, 340)
    if diagram.kind == "flowchart":
        labeled = [e for e in diagram.edges if e.label]
        legend_height = ((len(labeled) + 1) // 2) * 24
        drawing.height += legend_height
        positions = {n.id: (54 + n.x * 408, 36 + (1 - n.y) * 228) for n in diagram.nodes}
        points = list(positions.values())
        if any(
            abs(x1 - x2) < 120 and abs(y1 - y2) < 76
            for i, (x1, y1) in enumerate(points)
            for x2, y2 in points[i + 1 :]
        ):
            # Keep the model's rough arrangement but assign distinct, spaced cells.
            cells = [(x, y) for y in (260, 160, 60) for x in (54, 190, 326, 462)]
            for node in sorted(diagram.nodes, key=lambda n: (n.y, n.x, n.id)):
                x, y = positions[node.id]
                cell = min(cells, key=lambda p: (p[0] - x) ** 2 + (p[1] - y) ** 2)
                positions[node.id] = cell
                cells.remove(cell)
        positions = {key: (x, y + legend_height) for key, (x, y) in positions.items()}
        label_index = 0
        for edge in diagram.edges:
            x1, y1 = positions[edge.source]
            x2, y2 = positions[edge.target]
            dx, dy = x2 - x1, y2 - y1
            if dx == 0 and dy == 0:
                continue
            factor = min(
                52 / abs(dx) if dx else float("inf"), 28 / abs(dy) if dy else float("inf"), 0.45
            )
            sx, sy = x1 + dx * factor, y1 + dy * factor
            tx, ty = x2 - dx * factor, y2 - dy * factor
            angle = atan2(dy, dx)
            drawing.add(Line(sx, sy, tx, ty, strokeColor=INK))
            drawing.add(
                Polygon(
                    [
                        tx,
                        ty,
                        tx - 8 * cos(angle - 0.4),
                        ty - 8 * sin(angle - 0.4),
                        tx - 8 * cos(angle + 0.4),
                        ty - 8 * sin(angle + 0.4),
                    ],
                    fillColor=INK,
                    strokeColor=INK,
                )
            )
            if edge.label:
                label_index += 1
                drawing.add(
                    String(
                        (x1 + x2) / 2,
                        (y1 + y2) / 2 + 9,
                        str(label_index),
                        fontSize=8,
                        textAnchor="middle",
                        fillColor=INK,
                    )
                )
                for row, line in enumerate(
                    wrap(f"{label_index}. {scientific_text(edge.label)}", 45)
                ):
                    drawing.add(
                        String(
                            6 + ((label_index - 1) % 2) * 258,
                            legend_height - 12 - ((label_index - 1) // 2) * 24 - row * 10,
                            line,
                            fontSize=8,
                            fillColor=INK,
                        )
                    )
        for node in diagram.nodes:
            x, y = positions[node.id]
            drawing.add(Rect(x - 52, y - 28, 104, 56, rx=6, ry=6, fillColor=FILL, strokeColor=INK))
            lines = wrap(scientific_text(node.label), 19)
            for i, line in enumerate(lines):
                drawing.add(
                    String(
                        x,
                        y + (len(lines) - 1) * 5 - i * 10 - 3,
                        line,
                        fontSize=9,
                        textAnchor="middle",
                        fillColor=INK,
                    )
                )
    else:
        values = [v.value for v in diagram.values]
        low, high = min(0, min(values)), max(0, max(values))
        if low == high:
            high = low + 1
        scale = 205 / (high - low)

        def y(value):
            return 90 + (value - low) * scale

        baseline = y(0)
        drawing.add(Line(55, 90, 55, 295, strokeColor=INK))
        drawing.add(Line(55, baseline, 505, baseline, strokeColor=INK))
        drawing.add(String(55, 320, scientific_text(diagram.y_label), fontSize=9, fillColor=INK))
        for index in range(5):
            value = low + (high - low) * index / 4
            drawing.add(
                String(
                    48, y(value) - 3, f"{value:.3g}", fontSize=8, textAnchor="end", fillColor=INK
                )
            )
        step = 450 / len(values)
        previous = None
        for index, item in enumerate(diagram.values):
            x, top = 55 + step * (index + 0.5), y(item.value)
            if diagram.kind == "bar":
                drawing.add(
                    Rect(
                        x - step * 0.3,
                        min(baseline, top),
                        step * 0.6,
                        max(abs(top - baseline), 0.5),
                        fillColor=FILL,
                        strokeColor=INK,
                    )
                )
            else:
                if previous:
                    drawing.add(Line(*previous, x, top, strokeColor=INK, strokeWidth=2))
                drawing.add(Rect(x - 2, top - 2, 4, 4, fillColor=INK, strokeColor=INK))
                previous = x, top
            for row, line in enumerate(wrap(scientific_text(item.label), max(4, int(step / 5)))):
                drawing.add(String(x, 77 - row * 9, line, fontSize=7, textAnchor="middle"))
    return drawing
