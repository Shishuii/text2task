# doc_3d design (revision 2)

design.json is the source of truth. Revision 2 addresses runs/20261206-190920/review.md; numbers in brackets refer to its issues.

## Decision
No library generator fits, so we build a new `doc_3d` in `src/vtf/generators/doc3d`. gauge_3d serves as a pattern only. A Python JSON job drives Blender 4.2 headless through `BLENDER`, and the gates re-measure the photo against the spec. Curved and folded pages are not planar, so Blender exports a per-pixel UV pass instead of a homography.

## Pipeline
1. `content.py` samples fictional content from a semantic RNG stream; nuisance values come from a separate stream [13]. It enforces unambiguous IDs, item names at edit distance >= 4, distinct amounts, quantities 1 to 40, and tax > 0 with a defined rounding rule [5, 7, 12].
2. `layout.py` places every box at 300 dpi, sized for the widest font, with no wrapping [6, 13].
3. `texture.py` draws the page exactly from the spec.
4. `geometry.py` is a numpy model of the same mesh, camera and props. `sample_spec` uses it to resample the camera, folds, props and lamps (up to 20 seeded tries) until every queried box is predicted visible, in frame, at least 10 px tall and glare-free [2, 8]. This keeps yield high without Blender in `sample_spec`.
5. `blender_scene.py` (our own script) renders a Cycles photo, then a UV AOV with filter width 0 and no denoise. Pixels near UV discontinuities are marked unknown [9]. `render()` caches by spec hash [2].
6. The gates check the photo against the spec; any failure drops the scene.

## Framing [1]
Output is 1200x1600 portrait for A4/Letter and 1000x2000 for receipts. The camera distance is solved so the page's long side fills 80 to 92 % of the frame at L0. Body text is 11 pt. The L2 camera is less steep than in revision 1 (elevation 50 to 62 deg), so queried text stays at least 10 px tall.

## Every document carries every structure
`harness/build.py` asks all 8 families of every scene. Invoices, receipts and forms all have header fields, a table with headers Item / Qty / Unit price / Amount, Subtotal, Tax and Total (forms: Total only), and checkbox groups.
- Option labels are unique across the document, and each label sits next to its own box. Each scene uses one tick style [4].
- Questions use the label printed on that document type (Invoice No., Receipt No., Form No.). Invoices separate "From" from "Bill to" [7].
- There is no row-number column, printed item count, filler row or wrapped name [6].
- Money is printed as $1,234.50 and the question says "in dollars" [7].

## Question families
| family | type | answer | tolerance |
|---|---|---|---|
| read_text_field | label | doc number, issuer or date (YYYY-MM-DD) | normalised exact |
| read_total | number_unit | Total | 0.005 |
| table_lookup | number_unit | Qty or Unit price of a named item | 0 or 0.005 |
| subset_sum | number_unit | Amounts of 2 to min(3, n-1) named items; resampled if it equals any printed money value [5] | 0.005 |
| amount_difference | number_unit | Amount(a) minus Amount(b), positive | 0.005 |
| row_count | number_unit | item rows, header and totals excluded [6] | 0 |
| checkbox_state | yes_no | "Under '{group}', is '{option}' ticked?" [4] | exact |
| checked_option | label | ticked option of a single-choice group | normalised exact |

## Levels
- L0: flat page, frontal camera, even light, matte paper, one font, ISO dates, 3 to 5 rows.
- L1: curl up to 20 deg, angled camera, soft shadows, satin paper, three fonts, two date formats, light blur and JPEG, 3 to 8 rows.
- L2: folds plus curl, a moderate angle, dim hard light, glossy paper with lamps aimed off the queried boxes, props, four fonts, three date formats, blur, JPEG and noise, 6 to 12 rows.

## Gates
| gate | rule |
|---|---|
| spec_consistency | the spec's arithmetic and uniqueness rules hold, and nothing overflows its box |
| render_ok | Blender ran cleanly and the output has the expected size |
| page_corners_in_frame | all four page corners are inside the frame (L0 and L1 only) |
| boxes_in_frame | every queried box is inside the frame |
| ink_visible | 100 % of each queried box's ink texels are visible in the UV AOV [8] |
| fold_clear | no fold within 1.5 mm of a queried box |
| min_text_height | queried text at least 10 px tall, tick glyphs at least 12 px [4] |
| contrast_and_glare | checked per character cell: ink and paper contrast, and saturated pixels [8] |
| crop_identity | see below [3] |

**crop_identity.** Each queried box is rectified from the photo. The clean render is blurred to the PSF estimated from the photo, then fitted to the photo with a per-tile affine. The gate requires NCC >= tau, and NCC above every answer-token mutant by at least delta. Mutants are confusable digit swaps, ID letter swaps and a toggled tick.

**Thresholds.** tau and delta are fitted on a separate 50-scene calibration set and written down before the pilot. If the pilot pass rate is low, the sampler is fixed, not the thresholds [3].

**Negative tests.** Eight scenes must each fail: a mutated Total, a toggled tick, the table out of frame, a prop over the lookup row, a fold through the Total, a half shadow, glare on the Total, and heavy blur [15].

## Balance, determinism, cost
- Balance: scenes are drawn from quota strata, and balance is reported after the gates, with depleted strata topped up [11].
- Determinism: spec and answers are identical everywhere for the same seed. Image bytes are identical only on the same worker with one thread [10].
- Cost: about 20 CPU-hours for 1000 kept scenes (an estimate, to be timed on the worker) [10].

## Prior work
These quotes were checked with grep against sources/; cards_verification.json counted 0 quotes, so it was not relied on.
- Sim2Real Docs:
  - "Sim2Real Docs enables programmatic 3D rendering of documents using Blender"
  - "The library creates a scene and renders a document with varying light, camera and background conditions."
  - The repo page shows "Readme Apache-2.0 license" and says "This repository was archived by the owner on Sep 15, 2022."
  - We copy no code. The saved README does not mention curl or folds.
- DocVQA: "The models need to improve specifically on questions where understanding structure of the document is crucial."
- SROIE: "Key Information Extraction from Scanned Receipts (Task 3)"
- CORD: "over 11,000 Indonesian receipts collected from shops and restaurants"
- Not yet cited: Doc3D/DewarpNet and DocUNet are close prior art, and Doc3D shares our generator's name. Their sources must be fetched and quoted before registration. We make no claim about them yet [14].

Novelty is the combination: exact program answers on deformed, photographed pages; a per-question proof that each queried box is visible, readable and matches the spec; and capture difficulty that varies separately from content.

## Before the pilot
- Confirm the harness label normaliser and currency parsing.
- Fetch the Doc3D and DocUNet sources and the font licences.
- Time one L2 scene.

## Render budget (added at the design checkpoint, approved by the user)
Cycles at 32 samples, OpenImageDenoise on the photo only (never on the UV AOV). The render device comes from
the env var VTF_CYCLES_DEVICE: CPU by default (the cluster worker), OPTIX or CUDA on the local RTX 2080 Ti,
falling back to CPU when no GPU device is available. Threads from VTF_BLENDER_THREADS. Target: under 15 s per
frame, so the 200-scene pilot on the 12-core workstation finishes in well under an hour.
