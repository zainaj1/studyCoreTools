# Notes v2: results

v2 is built and passes all offline tests. In an offline replay it uses **48% fewer tokens** than before when the guide is approved first time, and **62% fewer** with one revision. The goal was 40%.

These are estimates. No model has run on v2 yet, so real savings, speed and note quality are unknown until the AWS test.

## Tokens per job

The replay runs the real pipeline on one fixed job: a notes file and a five-slide PDF. Model replies are scripted, and tokens are estimated at 3.5 characters each. Cached tokens are included in every total.

| Stage (old → new) | Before, first time | v2, first time | Before, one revision | v2, one revision |
| --- | ---: | ---: | ---: | ---: |
| Orchestrator → none | 2,288 | 0 | 4,028 | 0 |
| Vision → intake | 18,580 | 16,673 | 18,580 | 16,673 |
| None → plan | 0 | 7,648 | 0 | 7,648 |
| None → research | 0 | 4,767 | 0 | 4,767 |
| Composition → write | 62,663 | 18,474 | 101,286 | 22,448 |
| Diagram → none | 9,939 | 0 | 9,939 | 0 |
| Review → verify | 13,170 | 7,491 | 26,460 | 8,918 |
| **Total tokens** | **106,640** | **55,053 (−48%)** | **160,293** | **60,454 (−62%)** |
| Model calls | 17 | 15 | 22 | 17 |
| Estimated model cost | $0.38 | $0.22 (−41%) | $0.55 | $0.23 (−57%) |

- Cost uses Anthropic list prices per million tokens (Sonnet 4.6: $3 in, $15 out; Haiku 4.5: $1 in, $5 out). Cache reads count at 10% of the input price and writes at 125%. Bedrock prices may differ.
- Cost falls less than tokens because v2 saves mostly input, which is cheaper than output.
- The result depends on reply length. If real sections are twice as long as the scripted ones, the first-time token saving is about 43%.
- Latency is not modelled. v2 runs up to four calls at once, but adds a plan stage.

## Quality

| Problem before | Now |
| --- | --- |
| Facts had no source | Facts cite the slide, page, note or web page they came from. Code rejects unknown citations. |
| Contradictions went unnoticed | The plan records each conflict and picks a side by source rank. The guide shows it under "check with your professor". |
| One bad line caused a full rewrite | Only the failing section is rewritten, at most twice. Lines that still fail are removed; if too much of a section fails, the job fails. |
| Models chose tools and drew diagrams | Models have no tools. They describe a visual, and our code draws it. |
| Raw slide images could be embedded | Only crops made by `clean_figures` can appear, each checked by hash |

## Samples

The guides below are hand-written test data that show the design, not model output.

- [Membrane transport](samples/membrane_transport.pdf): a set of phone photos, with one figure cropped from a synthetic photo
- [Photosynthesis](samples/photosynthesis.pdf)
- [Sorting algorithms](samples/sorting_algorithms.pdf)
- [Visual gallery](visual_gallery.pdf): every drawing type and icon

## Checks

| Check | Result |
| --- | --- |
| Runtime tests | 102 passed (61 before this work) |
| Tools tests | 228 passed (132 before this work) |
| Container image | Renders all three samples with no network and a read-only disk |
| CDK synthesis | Passes with a dummy account; nothing was deployed |

## To check on AWS

1. **Baseline.** Run the same uploads on runtime commit `2f3050f`, with the tools from before this work, and on `staging`. Compare them with `measure_tokens.py --logs`.
2. **Verifier.** See whether Haiku 4.5 catches subtle errors. If not, set `BEDROCK_VERIFY_MODEL_ID` to a stronger model, at a higher cost.
3. **Real photos.** The blur threshold was tuned on synthetic photos, so it may reject good photos or accept poor ones.
4. **Time.** Measure the total time per job and the first render after the container has been idle.

## Limits and open questions

- **Languages:** characters outside the bundled fonts, such as Chinese, do not print. They are only logged. Do you need other scripts?
- **Source figures:** only photos and illustrations are cropped, at most four per guide. Diagrams, charts and tables are redrawn.
- **Deploying:** deploy tools and runtime together, with no jobs running. The new tools reject guides from the old runtime. Docker must be running.
