# StudyCore v2: leaner pipeline, trustworthy notes, beautiful visuals

> Paste everything below this line into Claude Code from the StudyCore repo root.
> First copy this whole kit folder into the repo at `docs/notes-v2/`.

---

You are working in the StudyCore monorepo (`studyCoreRuntime/`, `studyCoreTools/`, `studyCoreBackend/`, `studyCoreFrontend/`). StudyCore turns a student's quick notes, phone photos of lecture slides and other uploads into a reviewed study-guide PDF, using Strands agents on AWS Bedrock AgentCore Runtime, with tools exposed through an AgentCore Gateway (MCP → Lambda → S3).

There are three goals, in priority order:

1. **Quality.** No contradictions, no off-topic "weird" information, every fact traceable to a source.
2. **Cost.** Fewer model calls and no agent tool loops. Target at least a 40% reduction in total tokens per job, measured, not guessed.
3. **Visual design.** Notes that look hand-crafted: a colour system, a Cornell cue column, callouts, comparison tables, clean vector diagrams and illustrations, using the template in `docs/notes-v2/templates/`.

Read `docs/notes-v2/` first. It contains:
- `templates/note.html.j2`, `templates/note.css`, `templates/fonts/`: the target visual template (Jinja2 + WeasyPrint)
- `templates/render_note.py`: the reference renderer
- `templates/sample_guide.json`: a fixture in the new block format (also shows the target SVG style)
- `reference_output.pdf`: what the fixture should look like when rendered

## Ground rules

- **Investigate before changing anything.** Read `studyCoreRuntime/README.md`, `agents/orchestrator.py`, `composition_agent.py`, `review_agent.py`, `diagram_agent.py`, `document_agent.py`, `services/job_intake.py`, `tools/`, `studyCoreTools/shared/diagrams.py`, the current study-guide schema, and the PDF Lambda. Then write `docs/notes-v2/PLAN.md` containing: current data flow, the files you will change, the schema migration, and the risks. Stop and show me the plan before Phase 1.
- **Keep these guarantees intact:** trusted user/job scoping (agents never pick IDs or paths), the `{userId, jobId}` payload and `ACCEPTED` response, the `status.json` lifecycle (STARTING → PROCESSING → COMPLETED/FAILED, PDF verified before COMPLETED), and per-job budgets. Never render content that failed verification.
- **Work in phases.** After each phase the offline tests pass (`.venv/bin/python -m unittest discover -s tests` in `app/agent`, plus the tools tests). Add tests for everything new. Make small, reviewable commits on a branch `notes-v2`.
- **Do not deploy.** AWS deployment stays manual. Don't touch IAM or CDK except where a phase needs it, and list every infrastructure change in `PLAN.md`.
- Keep model IDs configurable per role (`BEDROCK_<ROLE>_MODEL_ID`), as today.

## Phase 0: baseline measurement

Add per-stage token and latency logging (input, output and cache-read tokens per model call, tagged by stage and job). Write a small script that runs the pipeline offline against recorded fixtures, or reads logs, and prints a per-stage table. Record the current numbers in `PLAN.md`. All later savings are measured against this.

## Phase 1: replace the orchestrator agent with deterministic code

The Haiku orchestrator adds tokens and an "early return" failure mode, while Python already enforces stage order (`JobWorkflow`, `finish_pending`). Replace `create_orchestrator` and `run_job` with a plain pipeline function:

```
intake → plan → research → write → verify (→ patch failing sections, ≤2 rounds) → render
```

Each stage is a function with typed inputs and outputs (Pydantic), saved to `intermediate/` in S3 as it does today. Remove the orchestrator model role and its env var (keep backward-compatible env parsing so old configs don't crash). Keep the structured logs for incomplete or failed workflows.

## Phase 2: intake, one structured call per file

- One single-shot structured-output call per input file (no agent loop), run in parallel with bounded concurrency.
- Cache each extraction by content hash in `intermediate/extractions/{sha256}.json` so revisions and retries never re-extract.
- Each extraction records: source key (`S1`, `N1`…), filename, page or slide number, text content, figures found (each with a bounding box in image coordinates, a figure type, and a description detailed enough to redraw it: labels, arrows, axes, units), and image quality flags (blur, glare, skew).

## Phase 3: plan, the fact ledger (main quality fix)

One structured call, no tools. Input: all extractions. Output `LessonPlan`:

```python
class Claim(BaseModel):
    id: str                      # "c1"…
    text: str                    # one atomic, checkable statement
    sources: list[str]           # source keys, e.g. ["S2", "N1"]
    source_kind: Literal["slide", "notes", "document", "web"]
    topic: str                   # section id it belongs to

class Conflict(BaseModel):
    claim_ids: list[str]
    description: str
    resolution: Literal["slides_win", "notes_win", "unresolved"]

class Gap(BaseModel):
    id: str
    question: str                # specific, answerable, in scope of this lesson
    section_id: str
    why_needed: str

class OutlineSection(BaseModel):
    id: str; title: str; goal: str
    claim_ids: list[str]
    suggested_visuals: list[str] # visual-library kinds, see Phase 6

class LessonPlan(BaseModel):
    title: str; course: str | None; scope: str   # one sentence: what this lesson covers, and does not
    sections: list[OutlineSection]
    claims: list[Claim]
    conflicts: list[Conflict]
    gaps: list[Gap]              # at most 4, matching the research budget
```

Rules the prompt must enforce: precedence is slides > notes > uploaded documents > web. Every conflict is recorded rather than silently resolved. Gaps must stay inside `scope`, so no advanced enrichment the lesson doesn't cover. Validate in code: unique IDs, every claim's sources exist, every outline claim exists.

## Phase 4: research as code, not an agent

- Python runs exactly the planned `gaps` queries through the existing `JobGateway.search_web` and `WebResearch` (keep its budget, cache, URL validation and sanitization).
- One cheap structured call (Haiku) turns results into new `Claim`s with `source_kind="web"` and `W1…` source keys, only answering the listed gap questions, or returns "unresolved". Unresolved gaps become a `check_with_prof` callout later. Never fabricate.
- Remove web-search tool access from the writer.

## Phase 5: block schema v2 and the section writer

Replace the study-guide schema with **StudyGuideV2**. `templates/sample_guide.json` is the canonical example and `note.html.j2` is the canonical renderer contract. Define it in Pydantic in `studyCoreTools/shared/` (the runtime and PDF Lambda share it, as `diagrams.py` does today), and generate its JSON schema.

Block types: `subheading`, `bullets` (items have `kind`: fact | result | question | exam | example, plus `level` 1–3), `definition`, `callout` (variant: tip | memory | side_note | warning | check_with_prof), `callout_row`, `comparison_table`, `steps`, `formula`, `visual`, `slide_figure`, `takeaways`. Guide-level fields: `title, subtitle, course, date, tldr, sections[{id, title, icon, summary, cue_questions, blocks}], summary, self_quiz, sources, claims_index`.

Every fact-bearing item carries `claims: list[str]`. The inline text grammar is only `**key term**`, `x_{2}` and `x^{2}`: no HTML, no markdown beyond that.

Writer:
- One structured call **per section**, run in parallel, no tools. Input: lesson scope, that section's outline entry, its claims (plus conflicts and unresolved gaps touching it), and the house-style rules below. Put the shared prefix (scope, style rules, schema) in a Bedrock prompt-cache point.
- A final small call writes `tldr`, `summary` and `self_quiz` from the finished sections.
- The writer **does not draw**. For visuals it emits a `visual` block holding a *spec* (Phase 6). The renderer turns specs into SVG.

House style (put this in the prompt, then enforce it in code in Phase 7):
- Start each section with a one-sentence `summary` and 2–3 `cue_questions`.
- Paragraph-like text is at most 3 lines; prefer bullets with the correct `kind`.
- Any comparison of two or more things → `comparison_table`. Any ordered process → `steps` or a `process_flow` visual. Definitions → `definition` blocks.
- At most 3 callouts per section. Use `check_with_prof` for every unresolved conflict or gap.
- At least one visual per section when the content allows. Visuals must explain something, never decorate.
- Never state anything not in the given claims.

## Phase 6: the visual library (illustrations without image generation)

Build `studyCoreTools/shared/visuals/`: a deterministic Python library that turns typed specs into clean SVG in the style of `sample_guide.json` (rounded shapes, 1.5pt strokes, the fixed palette, Caveat labels for annotations, Nunito for node text). Absorb and replace the existing flowchart/chart code in `diagrams.py` and the PDF Lambda. Keep what works there (subscript rendering, node collision spacing, numbered edge-label legends) and don't regress it.

Required primitives (each spec is a Pydantic model; the writer picks a `kind`):

| kind | use for | spec essentials |
|---|---|---|
| `process_flow` | ordered steps, pipelines | nodes (label, sublabel, role), edges (label), direction |
| `cycle` | loops (Krebs, water cycle, event loop) | stages, center label. Lay out as a linear row plus a curved return arrow when there are more than 5 stages, so labels never collide |
| `input_output` | "what goes in / what comes out" | inputs, process label, outputs, optional `illustration` |
| `comparison` | visual A vs B (complements tables) | two columns of short points, shared traits |
| `hierarchy` | taxonomy, classification, mind map | tree of labels, max depth 3 |
| `timeline` | history, sequences with dates | events (date, label) |
| `labeled_structure` | parts of a thing | a base `illustration` + callout labels with leader lines, all labels on one side |
| `venn` | overlap of 2–3 sets | sets, items per region |
| `bar_chart` / `line_chart` | numeric data | **requires** measurement claims with units; reject otherwise |
| `concept_map` | relationships | nodes, labelled edges, max 8 nodes |

**Illustrations:** a small built-in library of simple, recognisable SVG "illustration primitives" that compose into specs, e.g. `leaf`, `cell`, `sun`, `neuron`, `beaker`, `atom`, `heart`, `gear`, `globe`, `server`, `person`, `book`, `lightbulb`, `water_drop`, `dna`, `magnet`. Each is a function taking `(x, y, size, palette_role)`, built from basic shapes (≤ ~8 path segments, like the leaf in the fixture). Start with ~16 and design for easy additions. Also bundle a Tabler-icons subset (MIT) for section icons: the writer picks an icon name from an allowlist and the renderer inlines the SVG.

Library requirements:
- Automatic layout with text measurement (use the bundled font metrics, e.g. via `fonttools`) so labels never overflow boxes or collide. Write collision tests.
- Colour encodes meaning, not sequence: one role per node type, at most 3 colour roles per visual.
- Validate specs: max node counts, label length limits. On failure the visual is dropped with a logged warning, not the job (keep the current nonfatal diagram behaviour).
- Golden tests: render every primitive from fixtures to SVG, then to PNG, and compare with a tolerance. Also produce `docs/notes-v2/visual_gallery.pdf` showing every primitive and illustration so I can review them.

### Slide figures: cleaned crops only, never raw phone photos

Using real slide figures is fine when a figure can't reasonably be redrawn (micrographs, photos, complex real-world diagrams), but pasting phone photos of slides into the document is not allowed: it looks lazy and cluttered. Rules:

1. **Default: redraw.** If a figure can be expressed with a visual-library primitive, redraw it from the intake description. This should be the common case.
2. **Otherwise: a cleaned crop.** Build an `image_cleanup` step (in the PDF Lambda or a new tool Lambda, using OpenCV + Pillow) that:
   - detects the slide/screen quadrilateral and perspective-corrects it (deskew),
   - crops to the figure's bounding box from intake, with a small padding, **never the whole slide**,
   - fixes white balance and contrast, removes the background tint and glare where possible, and lightly denoises and sharpens,
   - rejects images that are still too blurry or low-resolution (variance-of-Laplacian threshold, minimum pixel size), in which case it falls back to a redraw or omits the figure,
   - downsizes and compresses (max ~1200 px on the long side, JPEG/WebP) and returns a data URI.
3. A `slide_figure` block requires: a caption, alt text, a source key and page, and `size` ("half" by default). The template frames it consistently (`.slide-frame`).
4. Limits: at most 1 slide figure per section and at most 4 per guide. Never two in a row.
5. Update the current "reject slide-image embedding" checks so that they allow **only** `slide_figure` blocks produced by `image_cleanup` (verified by a server-side signature or a manifest written by the cleanup step), and keep rejecting everything else. Add tests for both directions.

## Phase 7: verification, mostly code

Deterministic checks first (free):
- the schema validates; every `claims` ID exists in the ledger; no fact-bearing item lacks claims (callouts like memory tricks are exempt)
- every web claim is shown with a web source chip
- house-style limits (callouts per section, chunk length, slide-figure limits, cue questions present)
- visual specs validate and render; numeric charts cite measurement claims
- no unresolved conflict is missing its `check_with_prof` callout

Then **one model check per section** (default Haiku 4.5, configurable). Input: the section's blocks plus the exact claim texts they cite. Question: does each item say only what its cited claims say, and do any two items contradict each other? Output: a list of item-level issues with a suggested fix.

Failing sections are re-written alone (the section writer receives its previous blocks plus the exact issues), at most 2 rounds. If a section still fails, drop the offending items and add a `check_with_prof` note rather than failing the job, unless the problem is factual and affects more than a third of the section, in which case FAIL as today. Never render unverified content.

## Phase 8: rendering

Port `docs/notes-v2/templates/` into the `generate_pdf` Lambda: Jinja2 + WeasyPrint with the bundled fonts (OFL, licence included), rendering StudyGuideV2 to PDF. WeasyPrint needs Pango/Cairo in Lambda, so use a container image or a layer and document the choice. `render_note.py` is the reference: keep its rule that only `svg`, `icon_svg` and `image_data_uri` fields are trusted markup, and only when produced by our own code (the renderer generates them from specs at render time; the model never supplies SVG or HTML). Keep PDF verification before COMPLETED.

Rendering acceptance: render `sample_guide.json` and the golden fixtures, rasterise each page, and check visually (look at the PNGs) that nothing overlaps or clips, headings never end a page, and long sections break across pages cleanly. Fix the template if needed; it is a starting point, not sacred.

## Phase 9: cleanup and report

- Delete the dead code (orchestrator agent, diagram specialist agent, the old composition tool loop, the old schema) once v2 passes. Update `studyCoreRuntime/README.md` and the setup guide.
- Update the frontend/backend only if a contract changed (it shouldn't; it's still `{userId, jobId}` → PDF).
- Write `docs/notes-v2/RESULTS.md` with: the before/after token and latency table per stage (Phase 0 method), test counts, the visual gallery, three rendered sample guides from realistic fixtures (include a messy phone-photo slide set), and the open questions.

## Definition of done

- Offline tests green; new tests cover the ledger validation, research gating, every visual primitive, image cleanup accept/reject, the verifier checks and the template render.
- A sample job produces a PDF that matches the look of `reference_output.pdf`, with every fact cited, conflicts surfaced as callouts, no raw slide photos, and at least one generated visual per section where the content allows.
- Measured token reduction reported (goal ≥40%), with no new model roles beyond: intake, plan, research-extract, write, verify.
