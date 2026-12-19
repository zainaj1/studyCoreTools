"""Writes sample_guide.json: a hand-made StudyGuideV2 used as the render fixture.
The two SVGs below show the target look for visual-library output."""
import json

FONT = "font-family='Nunito' font-size='12'"
HAND = "font-family='Caveat' font-size='17'"

io_svg = f"""<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 520 175' width='440'>
<circle cx='52' cy='42' r='17' fill='#FAC775' stroke='#BA7517' stroke-width='1.5'/>
<g stroke='#BA7517' stroke-width='1.5' stroke-linecap='round'><line x1='52' y1='15' x2='52' y2='7'/><line x1='52' y1='69' x2='52' y2='77'/><line x1='25' y1='42' x2='17' y2='42'/><line x1='79' y1='42' x2='87' y2='42'/><line x1='33' y1='23' x2='27' y2='17'/><line x1='71' y1='61' x2='77' y2='67'/></g>
<text x='52' y='98' text-anchor='middle' {HAND} fill='#633806'>light</text>
<rect x='22' y='110' width='60' height='22' rx='11' fill='#E6F1FB' stroke='#185FA5'/><text x='52' y='125' text-anchor='middle' {FONT} fill='#0C447C'>H<tspan baseline-shift='sub' font-size='9'>2</tspan>O</text>
<rect x='22' y='140' width='60' height='22' rx='11' fill='#EFEFEF' stroke='#5E5E5E'/><text x='52' y='155' text-anchor='middle' {FONT} fill='#444'>CO<tspan baseline-shift='sub' font-size='9'>2</tspan></text>
<path d='M100 88 L168 88' stroke='#2C2C2C' stroke-width='1.6' fill='none'/><path d='M162 83 L170 88 L162 93' stroke='#2C2C2C' stroke-width='1.6' fill='none'/>
<path d='M188 88 Q262 8 344 88 Q262 168 188 88 Z' fill='#C0DD97' stroke='#3B6D11' stroke-width='2'/>
<path d='M188 88 L338 88 M238 88 L262 64 M272 88 L298 66 M238 88 L262 112 M272 88 L298 110' stroke='#3B6D11' stroke-width='1.2' fill='none'/>
<text x='266' y='168' text-anchor='middle' {HAND} fill='#27500A'>chloroplast</text>
<path d='M358 88 L420 88' stroke='#2C2C2C' stroke-width='1.6' fill='none'/><path d='M414 83 L422 88 L414 93' stroke='#2C2C2C' stroke-width='1.6' fill='none'/>
<rect x='430' y='56' width='82' height='26' rx='6' fill='#CECBF6' stroke='#534AB7'/><text x='471' y='73' text-anchor='middle' {FONT} fill='#3C3489'>glucose</text>
<rect x='430' y='94' width='82' height='26' rx='6' fill='#B5D4F4' stroke='#185FA5'/><text x='471' y='111' text-anchor='middle' {FONT} fill='#0C447C'>O<tspan baseline-shift='sub' font-size='9'>2</tspan></text>
</svg>"""

flow_svg = f"""<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 520 150' width='440'>
<rect x='20' y='35' width='170' height='70' rx='10' fill='#FAEEDA' stroke='#BA7517' stroke-width='1.5'/>
<text x='105' y='64' text-anchor='middle' font-family='Nunito' font-weight='700' font-size='13' fill='#633806'>Light reactions</text>
<text x='105' y='84' text-anchor='middle' {FONT} fill='#854F0B'>thylakoid membrane</text>
<rect x='330' y='35' width='170' height='70' rx='10' fill='#E1F5EE' stroke='#1D9E75' stroke-width='1.5'/>
<text x='415' y='64' text-anchor='middle' font-family='Nunito' font-weight='700' font-size='13' fill='#085041'>Calvin cycle</text>
<text x='415' y='84' text-anchor='middle' {FONT} fill='#0F6E56'>stroma</text>
<path d='M195 55 L322 55' stroke='#534AB7' stroke-width='1.8' fill='none'/><path d='M316 50 L324 55 L316 60' stroke='#534AB7' stroke-width='1.8' fill='none'/>
<text x='258' y='47' text-anchor='middle' {HAND} fill='#3C3489'>ATP + NADPH</text>
<path d='M322 88 L198 88' stroke='#878787' stroke-width='1.5' stroke-dasharray='5 4' fill='none'/><path d='M204 83 L196 88 L204 93' stroke='#878787' stroke-width='1.5' fill='none'/>
<text x='258' y='108' text-anchor='middle' font-family='Caveat' font-size='15' fill='#5E5E5E'>recycled ADP, NADP⁺</text>
<text x='105' y='132' text-anchor='middle' {FONT} fill='#5E5E5E'>in: light, H₂O · out: O₂</text>
<text x='415' y='132' text-anchor='middle' {FONT} fill='#5E5E5E'>in: CO₂ · out: G3P → glucose</text>
</svg>"""

leaf_icon = "<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24' fill='none' stroke='#534AB7' stroke-width='2' stroke-linecap='round' stroke-linejoin='round'><path d='M5 21c.5 -4.5 2.5 -8 7 -10'/><path d='M9 18c6.218 0 10.5 -3.288 11 -12v-2h-4.014c-9 0 -11.986 4 -12 9c0 1 0 3 2 5h3z'/></svg>"
bolt_icon = "<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24' fill='none' stroke='#534AB7' stroke-width='2' stroke-linecap='round' stroke-linejoin='round'><path d='M13 3l0 7l6 0l-8 11l0 -7l-6 0l8 -11'/></svg>"

guide = {
  "schema_version": "2.0",
  "title": "Photosynthesis",
  "subtitle": "How plants turn sunlight into sugar",
  "course": "BIO 101 · Lecture 7",
  "date": "Dec 19, 2026",
  "tldr": "Plants capture light energy in the **chloroplast** and store it in glucose. It happens in two linked stages: the light reactions make ATP and NADPH, and the Calvin cycle uses them to fix CO_{2}.",
  "sources": [
    {"key": "S1", "kind": "slide", "short": "S1", "label": "Lecture 7 slides.pdf, p.3"},
    {"key": "S2", "kind": "slide", "short": "S2", "label": "Lecture 7 slides.pdf, p.6"},
    {"key": "N1", "kind": "notes", "short": "N1", "label": "my notes week 7.txt"},
    {"key": "W1", "kind": "web",   "short": "W1", "label": "https://openstax.org/books/biology-2e/pages/8-3-using-light-energy-to-make-organic-molecules"}
  ],
  "claims_index": {"c1": ["S1"], "c2": ["S1","N1"], "c3": ["S2"], "c4": ["S2"], "c5": ["N1"], "c6": ["W1"], "c7": ["S2"], "c8": ["S1"]},
  "sections": [
    {"id": "sec1", "title": "The big picture", "icon_svg": leaf_icon,
     "summary": "Light in, sugar out — all inside the chloroplast.",
     "cue_questions": ["Where does photosynthesis happen?", "What goes in and what comes out?"],
     "blocks": [
       {"type": "bullets", "items": [
         {"kind": "fact", "text": "Takes place in the **chloroplast** of leaf cells", "claims": ["c1"]},
         {"kind": "result", "text": "Converts light energy into chemical energy stored in glucose", "claims": ["c2"]},
         {"kind": "exam", "text": "Know the overall equation by heart", "claims": ["c8"]}]},
       {"type": "formula", "expression": "6CO_{2} + 6H_{2}O + light → C_{6}H_{12}O_{6} + 6O_{2}", "label": "overall equation"},
       {"type": "visual", "svg": io_svg, "caption": "Inputs and outputs of a leaf", "claims": ["c1","c2"]},
       {"type": "definition", "term": "Chloroplast", "definition": "Organelle containing chlorophyll where photosynthesis occurs.", "example": "Mesophyll cells hold 30–40 each.", "claims": ["c6"]}
     ]},
    {"id": "sec2", "title": "Two stages", "icon_svg": bolt_icon,
     "summary": "Stage one charges the batteries; stage two spends them.",
     "cue_questions": ["How do the two stages differ?", "Why is the Calvin cycle called light-independent?"],
     "blocks": [
       {"type": "visual", "svg": flow_svg, "caption": "Energy carriers shuttle between stages", "claims": ["c3","c4"]},
       {"type": "comparison_table", "columns": ["Light reactions", "Calvin cycle"],
        "rows": [{"label": "Where", "cells": ["**thylakoid** membrane", "**stroma**"]},
                 {"label": "Needs", "cells": ["light, H_{2}O", "CO_{2}, ATP, NADPH"]},
                 {"label": "Makes", "cells": ["ATP, NADPH, O_{2}", "G3P → glucose"]}],
        "caption": "Side-by-side", "claims": ["c3","c4"]},
       {"type": "steps", "steps": [
         {"text": "Photons excite electrons in photosystem II", "claims": ["c3"]},
         {"text": "Electrons pass down the transport chain, pumping H^{+} into the thylakoid", "claims": ["c3"]},
         {"text": "ATP synthase uses the H^{+} gradient to make ATP", "claims": ["c7"]}]},
       {"type": "callout_row", "callouts": [
         {"type": "callout", "variant": "memory", "text": "Photo = light, synthesis = make. Light first, then make.", "claims": []},
         {"type": "callout", "variant": "warning", "text": "\"Dark reactions\" still depend on light indirectly — they need its ATP and NADPH.", "claims": ["c4"]}]},
       {"type": "callout", "variant": "check_with_prof", "text": "Your notes say the Calvin cycle runs only at night; the slides say it runs whenever ATP/NADPH are available. Slides were used here.", "claims": ["c5","c4"]},
       {"type": "takeaways", "items": [
         {"text": "Light reactions → ATP, NADPH, O_{2}", "claims": ["c3"]},
         {"text": "Calvin cycle → fixes CO_{2} into G3P", "claims": ["c4"]}]}
     ]}
  ],
  "summary": "The light reactions capture energy as ATP and NADPH and release O_{2}. The Calvin cycle spends that energy to build sugar from CO_{2}.",
  "self_quiz": [
    {"question": "Where in the chloroplast do the light reactions occur?", "answer": "The thylakoid membrane."},
    {"question": "What two molecules link the two stages?", "answer": "ATP and NADPH."},
    {"question": "Why does the Calvin cycle stop in prolonged darkness?", "answer": "It runs out of ATP and NADPH from the light reactions."}
  ]
}
json.dump(guide, open("sample_guide.json", "w"), indent=2, ensure_ascii=False)
print("wrote sample_guide.json")
