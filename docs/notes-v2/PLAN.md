# Notes v2: plan

Status: approved on 2026-12-19. All phases are built and merged into `staging`; nothing is deployed or pushed. Results are in [RESULTS.md](RESULTS.md). Next is the AWS test of `staging`.

## Decisions

- The plan, the container image and the [deviations](#deviations-from-the-brief) are approved.
- The live baseline waits for the AWS test at the end. To measure savings, run one job on the Phase 0 commit (`2f3050f` in `studyCoreRuntime`) and the same job on `staging`. Until then, all savings are estimates.
- The phases were built in the order 0–4, 5a (schema), 6, 8, 5b (writer), 7, 9, so the writer could target a finished schema, visual library and renderer.

## Branches and release

1. Each phase gets its own branch from `staging`, in each repository it touches.
2. It merges into `staging` once its tests pass and the pipeline runs end to end offline.
3. After Phase 9, `staging` is deployed to AWS as a separate stage, beside the current deployment, and tested.
4. If that passes, `staging` merges into `master` (`main` in `studyCoreTools`).
5. The old deployment is removed last. Its storage bucket holds user files, so deleting it is a separate decision.

## What the workspace looks like

- It is four separate Git repositories, not a monorepo. Work happens in `studyCoreRuntime` (started from `image-processing`, 22 commits ahead of `master`) and `studyCoreTools` (started from `main`).
- The workspace's `docs/` folder is in no repository. This plan and the template kit are therefore kept in `studyCoreTools/docs/notes-v2/`, and `docs/notes-v2` links there.
- The kit is at `docs/notes-v2/studycore-notes-kit/`, not directly in `docs/notes-v2/`.
- The runtime cannot import `studyCoreTools/shared`. Today the diagram models and guide schema are copied into the runtime, and a test checks the diagram copy.

## Data flow before this work

```text
{userId, jobId} → claim status.json (STARTING → PROCESSING) → ACCEPTED, work continues in a thread
  Orchestrator agent (Haiku) picks the next tool; Python enforces order and finishes skipped stages
    1. intake    list_inputs; TXT is read as is (no model call)
                 images and PDFs: one Sonnet call per page → intermediate/extracted.json
    2. compose   Sonnet agent loop with research_web (≤4), create_diagram (≤4), save_guide
                 every turn resends all sources, the schema and all earlier turns
    3. review    one Haiku call over all sources and the whole guide
                 rejected → the whole guide is composed again (≤3 compositions in total)
    4. render    generate_pdf Lambda (ReportLab) → outputs/study-guide.pdf
  HEAD check on the PDF → COMPLETED, or FAILED on any error
```

Where quality is lost: the guide has only a free-text `references` list, so no fact links to a source. Conflicts are never recorded. One pass/fail review covers the whole guide, so one bad line triggers a full rewrite that can introduce new errors.

## Baseline (Phase 0)

Every model call now logs stage, job, input, output, cache and latency figures. `studyCoreRuntime/scripts/measure_tokens.py` totals them from real logs (`--logs`) or from an offline run (`--replay`).

The replay runs the real pipeline on a fixed job: one notes file and a five-slide PDF, with two searches and one diagram. Replies are scripted, and tokens are estimated at 3.5 characters per token. Latency is not modelled.

| Stage | Approved first time | One revision |
| --- | ---: | ---: |
| Orchestrator | 2,288 | 4,028 |
| Vision (intake) | 18,580 | 18,580 |
| Composition | 62,663 | 101,286 |
| Diagram | 9,939 | 9,939 |
| Review | 13,170 | 26,460 |
| **Total** | **106,640** (17 calls) | **160,293** (22 calls) |

The recorded traces in `agentcore/.cli/` cannot serve as a baseline: they come from an older pipeline with no review or diagram stage. I used them only to size the scripted replies.

After Phase 1 the same replay gives 104,317 tokens (12 calls) and 156,226 tokens (15 calls). Removing the orchestrator saves 2% to 3% of tokens; the large savings come from Phase 5.

### Can v2 reach 40%?

Yes in the replay: 48% fewer tokens when approved first time, 62% fewer with one revision. Before building it I projected 34% and 53%. Sending each section a compact format description instead of the full schema made most of the difference. See [RESULTS.md](RESULTS.md).

## Target flow

```text
intake → plan → research → figures → write → verify (→ rewrite failing sections, ≤2 rounds) → overview → render
```

Plain Python calls each stage. Every stage has Pydantic input and output and saves its result to `intermediate/`.

| Stage | Model calls | Role and default |
| --- | --- | --- |
| Intake | 1 per image, or per batch of up to 5 PDF pages | `INTAKE`, Sonnet 4.6 |
| Plan | 1 | `PLAN`, Sonnet 4.6 |
| Research | 0 or 1, after ≤4 searches run by code | `RESEARCH`, Haiku 4.5 |
| Figures | 0; the `clean_figures` tool is plain code | none |
| Write | 1 per section, plus 1 for TL;DR, summary and quiz | `WRITE`, Sonnet 4.6 |
| Verify | 1 per section, plus 1 for TL;DR, summary and quiz | `VERIFY`, Haiku 4.5 |

Old settings still work: `VISION` is read as `INTAKE`, `COMPOSITION` as `WRITE`, `REVIEW` as `VERIFY`. `ORCHESTRATOR` and `DIAGRAM` are ignored with a warning. `BEDROCK_MODEL_ID` still applies to every role.

These guarantees do not change: user and job scoping, the request and `ACCEPTED` response, the `status.json` lifecycle, the PDF check before `COMPLETED`, four searches per job, and never rendering content that failed verification. Each role also gets a fixed call limit.

## Schema migration

**Two models instead of one.** `sample_guide.json` contains finished SVG, but the brief says the model must never supply SVG. So:

- `StudyGuideV2` is what the writer produces and S3 stores. Visuals are typed specs, icons are names, and slide figures are IDs.
- `RenderGuide` exists only inside the renderer. It holds the SVG and images that our code generates, and has the same shape as `sample_guide.json`.

Stored guides reject unknown fields, so an `svg` or `image_data_uri` in stored content is an error.

**Order of change**

1. Add v2 beside v1. `save_artifact` and `generate_pdf` choose by `schema_version`; content without one is v1.
2. Switch the runtime to v2.
3. Delete v1 in Phase 9 (done). The tools now reject v1 guides and the old runtime writes only those, so deploy tools and runtime together, with no jobs running.

Finished PDFs are unaffected. Unfinished jobs are not resumed today, so no stored guide needs converting.

**New files under `intermediate/`:** `plan.json`, `extractions/{sha256}.json`, `figures/{id}.jpg` and `figures/manifest.json`. Existing names stay.

## Files to change

### studyCoreRuntime (`app/agent/studycore_runtime/`)

| File | Change | Phase |
| --- | --- | --- |
| `telemetry.py`, `scripts/measure_tokens.py` | Added: token logs and replay | 0 |
| `pipeline.py`, `models/stages.py` | Added: stage order and typed outputs | 1 |
| `agents/common.py` | New roles, old-name support, single structured calls | 1, 2 |
| `services/job_intake.py`, `services/visual_files.py`, `services/parallel.py` | Batched, parallel, cached extraction | 2 |
| `stages/plan.py`, `models/ledger.py` | Added: lesson plan and its checks | 3 |
| `stages/research.py`, `tools/web_research.py` | Planned searches only | 4 |
| `notes/` | Added: copy of the guide format and drawing library | 5a, 6 |
| `stages/write.py`, `stages/checks.py`, `stages/assemble.py` | Added: section writer, code checks, final guide | 5b |
| `stages/figures.py`, `tools/job_gateway.py` | Added: request cleaned figures | 5b |
| `stages/verify.py`, `stages/render.py` | Added: model check and repair, rendering | 7 |
| Orchestrator, composition, review, diagram and document agents, v1 models and schema | Deleted | 1, 9 |

### studyCoreTools

| File | Change | Phase |
| --- | --- | --- |
| `shared/models.py`, `shared/key_resolver.py` | New artifact types and keys; v1 models deleted | 2–9 |
| `shared/notes/guide.py` | Added: guide format v2 | 5a |
| `shared/notes/visuals/` | Added: specs, layout, SVG, illustrations, icons | 6 |
| `tools/clean_figures/` | Added: crop and clean source figures | 6 |
| `tools/generate_pdf/` | WeasyPrint, templates and fonts replace ReportLab | 8, 9 |
| `scripts/` | Schema sync, asset and gallery builds, image packaging, samples, Docker check before deploying | 5a–9 |
| `shared/diagrams.py`, `renderer.py`, v1 schema | Deleted | 9 |

Shared code stays a copy in the runtime, as today. One sync script makes the copy and one test fails if any file differs. Text widths are precomputed from the fonts, so the runtime can check that visuals fit without new dependencies.

The backend and frontend need no changes.

## Infrastructure changes

Nothing is deployed by this work. Each item needs your manual deploy.

| Change | Why |
| --- | --- |
| `generate_pdf` becomes a container image, in a **new stack with a new function name** (`…-render-pdf`, arm64, 2,048 MB) | Lambda cannot switch an existing function from ZIP to image. The gateway target keeps its name, so the runtime sees no change. On an existing stage, delete the old `…-generate-pdf` stack after the gateway has moved. |
| New `clean_figures` function from the same image, and its gateway target | OpenCV is large, and only this function should read uploads and write figures |
| `clean_figures` permissions: read `inputs/*` images and PDFs, write `intermediate/figures/*` | Least access for cropping |
| `generate_pdf` permissions: read `figures/*`; **remove** access to `inputs/*` and `outputs/visuals/*` | It can then never embed a raw upload |
| `save_artifact` and `read_artifact` permissions: add `plan.json` and `extractions/*` | New intermediate files |
| Runtime environment: new model role variables | Roles changed |
| Image storage in ECR, created by CDK bootstrap | Holds the container image |
| Docker on the machine that deploys | Builds the image |

The only writer to `figures/` is `clean_figures`, so its manifest can be trusted without a signing key. `generate_pdf` also checks each image's hash against the manifest.

Considered instead: a ZIP with a Pango layer. It keeps the current function, but we would have to build and update the native libraries ourselves.

## Deviations from the brief

I will do the following unless you object.

| Brief | Problem | Proposal |
| --- | --- | --- |
| One intake call per file | A PDF can have 50 pages, and its output would be cut off | Batches of up to 5 pages |
| A model call for every file | TXT notes cost nothing today | Pass notes to the plan stage word for word |
| Extraction cache helps retries | Files are stored per job and a crashed job is not resumed, so it rarely gets a hit | Build it as specified, but claim no savings from it |
| At most 3 callouts per section, and one for every unresolved conflict or gap | These can contradict | `check_with_prof` does not count towards the 3 |
| Callouts for unresolved conflicts only | The sample also shows one for a conflict the slides won | Show every conflict |
| Every fact is cited | TL;DR, summary, quiz, formula and table rows carry no claims in the sample | Add `claims` to all of them and verify them |
| Notes, slides and documents rank differently | File type alone does not tell a photo of notes from a slide | Intake classifies each page |
| Parallel writers share a prompt cache | Calls started together cannot read a cache that is not written yet | Write one section first, then the rest in parallel |
| Verifier prompts | Haiku 4.5 caches only prefixes of 4,096 tokens or more | Keep these prompts short and uncached |

## Risks

| Risk | Handling |
| --- | --- |
| **Missing characters.** The kit's fonts lack `→ ★ ₂ ⁺`, Greek letters and maths signs. | Fixed: a symbol and maths font is bundled. Scripts outside the fonts, such as Chinese, are still missing and are only logged. |
| **Template layout.** In the kit's reference PDF, page 1 ended about a quarter empty. | Fixed: only a section's heading and first lines are kept together |
| **Missed claims.** Anything the plan stage omits cannot appear in the guide. | Code compares extracted pages with the claims and reports any page with none |
| **Large jobs.** 30 files can produce more claims than one reply or the 150 KB artifact limit allows. | Cap the claims, detect cut-off replies, and retry once with a tighter limit |
| **Figure boxes.** The model sees a resized, rotated copy of the photo. | Store boxes as fractions of the upright image, and crop from the original |
| **Weak verifier.** Haiku may pass subtle errors. | Run code checks first, and test with guides that contain planted errors |
| **Prompt injection** through slides or web text. | No stage has tools. Output is typed, text is escaped, and WeasyPrint may load only bundled files. |
| **Private text in searches.** Search questions now come from a model that has read the notes. | Keep the 200-character limit, require generic questions, and reject names, emails and IDs in code |
| **Throttling** from parallel calls. | At most 4 calls at once, with a fixed retry limit |

## Phases and checks

Each phase ends with both offline test suites passing and small commits. Before this work: 61 runtime tests and 132 tools tests passed.

| Phase | Done when |
| --- | --- |
| 1 Pipeline | No orchestrator; stage order, revision limit and failure logs tested |
| 2 Intake | Batching, cache, concurrency limit and page classification tested |
| 3 Plan | Duplicate IDs, unknown sources and missing claims rejected |
| 4 Research | Only planned questions searched; unresolved gaps kept |
| 5 Writer | v2 schema in both repositories; the writer has no tools |
| 6 Visuals | Every primitive tested for overlap; gallery PDF ready for your review; raw photos rejected |
| 7 Verify | Planted errors caught; only failing sections rewritten |
| 8 Render | Page images checked for overlap, clipping and stranded headings |
| 9 Report | Old code removed; `RESULTS.md` compares v2 with the baseline |

Phases 1 to 4 keep the current writer and PDF renderer working, so the pipeline can run end to end at each step.
