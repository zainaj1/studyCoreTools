"""Rebuild bundled fonts, text widths and icons. Run only when one of them changes.

python -m scripts.build_assets <kit fonts folder> <DejaVu ttf folder> <@tabler/icons package>
"""

import json
import shutil
import sys
from pathlib import Path
from typing import get_args

from fontTools import subset
from fontTools.ttLib import TTFont

from shared.notes.visuals.catalog import Icon

ROOT = Path(__file__).resolve().parents[1]
FONTS = ROOT / "tools/generate_pdf/fonts"
VISUALS = ROOT / "shared/notes/visuals"
# Characters the Latin fonts lack: extended Latin, Greek, Cyrillic, arrows, maths and symbols.
SYMBOL_RANGES = (
    (0x0100, 0x024F), (0x0370, 0x04FF), (0x2000, 0x20BF), (0x2100, 0x22FF), (0x2300, 0x23FF),
    (0x25A0, 0x27BF),
)  # fmt: skip
RENAMED_ICONS = {"wave": "wave-sine"}


def build_fonts(kit, dejavu):
    shutil.rmtree(FONTS, ignore_errors=True)
    FONTS.mkdir(parents=True)
    for source in [*kit.glob("*.woff"), kit / "OFL-LICENSE.txt"]:
        shutil.copy2(source, FONTS / source.name)
    shutil.copy2(dejavu / "LICENSE_DEJAVU", FONTS / "DEJAVU-LICENSE.txt")
    wanted = [code for low, high in SYMBOL_RANGES for code in range(low, high + 1)]
    for source, name in (("DejaVuSans", "symbols-400"), ("DejaVuSans-Bold", "symbols-700")):
        font = TTFont(dejavu / f"{source}.ttf")
        options = subset.Options(flavor="woff", layout_features=[], hinting=False)
        subsetter = subset.Subsetter(options)
        subsetter.populate(unicodes=wanted)
        subsetter.subset(font)
        font.flavor = "woff"
        font.save(FONTS / f"{name}.woff")


def build_widths():
    def widths(name):
        font = TTFont(FONTS / f"{name}.woff")
        scale = 1000 / font["head"].unitsPerEm
        return {
            chr(code): round(font["hmtx"][glyph][0] * scale)
            for code, glyph in font.getBestCmap().items()
            if code >= 32
        }

    table = {}
    for family, files in {
        "body": ("nunito-latin-400-normal", "symbols-400"),
        "bold": ("nunito-latin-700-normal", "symbols-700"),
        "hand": ("caveat-latin-700-normal", "symbols-700"),
    }.items():
        table[family] = {**widths(files[1]), **widths(files[0])}
    text = json.dumps(table, ensure_ascii=True, sort_keys=True, separators=(",", ":"))
    (VISUALS / "font_widths.json").write_text(text + "\n")


def build_icons(package):
    nodes = json.loads((package / "tabler-nodes-outline.json").read_text())
    icons = {}
    for name in get_args(Icon):
        shapes = nodes[RENAMED_ICONS.get(name, name.replace("_", "-"))]
        icons[name] = "".join(
            f"<{tag} " + " ".join(f'{key}="{value}"' for key, value in attributes.items()) + "/>"
            for tag, attributes in shapes
        )
    text = json.dumps(icons, sort_keys=True, indent=1)
    (VISUALS / "icons.json").write_text(text + "\n")
    shutil.copy2(package / "LICENSE", VISUALS / "TABLER-LICENSE.txt")


if __name__ == "__main__":
    build_fonts(Path(sys.argv[1]), Path(sys.argv[2]))
    build_widths()
    build_icons(Path(sys.argv[3]))
