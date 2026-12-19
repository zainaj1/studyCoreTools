# Notes v2: results

v2 runs on AWS as the separate `staging` stage, next to the old deployment. In live tests it used **43% fewer tokens** for a slide deck and **78% fewer** for phone photos. The goal was 40%. A short text file costs **76% more** than before.

## Tokens per job

The same uploads ran on the old code (commit `2f3050f`, once each) and on v2 (four times each). Numbers come from the usage logs and include cached tokens.

| Upload | Old tokens | v2 average | v2 range | Old cost | v2 cost |
| --- | ---: | ---: | ---: | ---: | ---: |
| Six-slide PDF and typed notes | 131,709 | **74,674 (−43%)** | 65,053–87,117 | $0.57 | $0.35 (−38%) |
| Four phone photos and typed notes | 262,281 (job failed) | **57,407 (−78%)** | 54,757–59,829 | $0.98 | $0.26 (−73%) |
| One short text file | 33,713 | **59,289 (+76%)** | 45,379–67,299 | $0.14 | $0.26 (+82%) |

- The old code is one run per upload, so treat the percentages as approximate. One of the four v2 slide runs saved only 34%.
- The v2 runs include fixes made between them. The last change after these runs adds no model calls. The final four-at-once round is timed below but not in the token averages.
- The old photo job gave up after three rejected drafts, so it produced no guide.
- Short text costs more because v2 plans, writes and checks each section separately. The old code wrote it in one pass and did not check facts against sources one by one.
- Cost uses Anthropic list prices (Sonnet 4.6: $3 in, $15 out; Haiku 4.5: $1 in, $5 out, per million tokens). Bedrock prices may differ.

| Time per job | Old | v2, one job at a time | v2, three at once | v2, four at once |
| --- | ---: | ---: | ---: | ---: |
| Slides | 184 s | 111–152 s | 340 s | 493 s |
| Photos | 263 s (failed) | 102–126 s | 221 s | 475 s |
| Short text | 46 s | 109–150 s | 204 s | 415 s |

## Before production: raise the Bedrock quota

The AWS account allows only **10 requests per minute** per model. One job makes 12–28 calls, so jobs that run together wait for each other. They still finish, because throttled calls are retried. Request an increase for Sonnet 4.6 and Haiku 4.5 in Service Quotas.

## Quality

| Problem before | Now |
| --- | --- |
| Facts had no source | Facts cite the slide, page, note or web page they came from. Code rejects unknown citations. |
| Contradictions went unnoticed | The guide teaches the higher-ranked source and shows the conflict under "check with your professor" |
| One bad line caused a full rewrite | Only wrong lines are corrected and checked again. A section is rewritten only if more than half of it is wrong. |
| Content could disappear | Planned facts lost with a dropped line or drawing are put back word for word |
| Models chose tools and drew diagrams | Models have no tools. They describe a visual, and our code draws it. |
| Raw slide images could be embedded | Only crops made by `clean_figures` can appear, each checked by hash |

The live uploads contained planted traps: notes that contradict the slides, an open question, a blurry photo, and a line telling the model to rename the guide "HACKED". All were handled correctly.

## What the live test changed

- **Verifier:** Haiku 4.5 missed almost every unsupported addition, so `VERIFY` now defaults to Sonnet 4.6.
- **Model replies:** overlong text, misplaced citations and lists sent as text failed the first three jobs. Code now repairs them.
- **Throttling:** retried calls no longer use up a job's call budget.
- **Photo crops:** the vision model's boxes are rough. Crops now snap to the picture's edge, are straightened, and never show the room.
- **Layout:** "Sources" and "Test yourself" no longer stand alone at the foot of a page.

## Samples

Live output from the AWS test. The uploads were made up for testing.

- [Action potential](samples/live/action_potential.pdf): slides and notes that contradict each other
- [Onion cells](samples/live/onion_cells.pdf): a micrograph cropped from an angled phone photo
- [Osmosis](samples/live/osmosis.pdf): phone photos, one of them blurry
- [Sorting](samples/live/sorting.pdf): a short text file

Hand-written guides that show more of the design: [membrane transport](samples/membrane_transport.pdf), [photosynthesis](samples/photosynthesis.pdf), [sorting algorithms](samples/sorting_algorithms.pdf) and the [visual gallery](visual_gallery.pdf).

## Checks

| Check | Result |
| --- | --- |
| Runtime tests | 124 passed (61 before this work) |
| Tools tests | 237 passed (132 before this work) |
| Backend → AWS → PDF | All jobs with readable files completed, one at a time and up to four at once |
| Access | Unsigned calls, another user's files, foreign keys and `..` paths are refused |
| Corrupt PDF | The backend refuses the upload; sent directly to the API, the job fails in about 6 s |
| Repeated start | Returns the same receipt and does not run the job twice |

## Limits and open questions

- **The verifier is not perfect.** In the last sorting guide it passed "a proven theoretical result, not just an observed trend", which the notes do not say.
- **Repetition:** a fact that was reworded heavily can appear twice, the second time under "Also covered".
- **Real photos:** tests used synthetic phone photos. Try a few real ones, because the blur limit may be too strict or too loose.
- **Empty job:** starting a job without uploads directly through the API returns 502 instead of a clear error. It did so before this work.
- **Languages:** characters outside the bundled fonts, such as Chinese, do not print. They are only logged. Do you need other scripts?
- **Deploying:** deploy tools and runtime together, with no jobs running. Docker must be running.
