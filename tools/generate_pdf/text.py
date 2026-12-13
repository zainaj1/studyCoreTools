"""Readable scientific notation using PDF's built-in font glyphs."""

import re
from xml.sax.saxutils import escape

SUBSCRIPTS = str.maketrans("₀₁₂₃₄₅₆₇₈₉₊₋₌₍₎", "0123456789+-=()")
SUPERSCRIPTS = str.maketrans("⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻⁼⁽⁾", "0123456789+-=()")


def scientific_text(text: str, *, markup: bool = False) -> str:
    if markup:
        text = escape(text)
        text = re.sub(
            r"[₀-₉₊₋₌₍₎]+", lambda m: "<sub>" + m[0].translate(SUBSCRIPTS) + "</sub>", text
        )
        return re.sub(
            r"[⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻⁼⁽⁾]+",
            lambda m: "<super>" + m[0].translate(SUPERSCRIPTS) + "</super>",
            text,
        )
    text = text.translate(SUBSCRIPTS)
    return re.sub(r"[⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻⁼⁽⁾]+", lambda m: "^(" + m[0].translate(SUPERSCRIPTS) + ")", text)
