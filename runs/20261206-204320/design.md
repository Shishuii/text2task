# Design: med_dosing (v0.2.0, revised after review.md)

Measurement benchmark only, not medical guidance. The dataset card carries a visible "not for
dosing" line. Drug names and strengths are fictional and screened against a brand blocklist.

## Reuse decision
reuse_generator: null. The brief asks for one new generator, med_dosing, with an instrument knob
(oral_syringe, dosing_cup, dropper). Borrowed patterns (not classes): the meniscus band and
sub-pixel surface gate of measuring_cylinder, the Blender scene of gauge_3d, and the helpers in
generators/common.py. No MeasureBench code. Blender geometry is procedural; HDRIs are CC0 with a
credits file.

## Backend
- Level 0: PIL 2D, 3x supersampled (centre at x*ss + (ss-1)/2), clean, fixed 640 x 800 canvas.
- Level 1: PIL 2D plus nuisance (blur, jpeg, noise, lighting gradient, clutter, fictional label
  text, finger occluder, roll). The instrument is scaled so minor spacing is the same with and
  without roll, and the canvas size never changes, so the image size does not leak the level.
- Level 2: Blender 4.2 Cycles, 1024 x 1024, camera aimed at the reading height.
- All rendering, gating, contract tests and builds run on vtf-worker (VTF_REMOTE=1, sync.sh,
  pipeline_med_dosing.sh modelled on pipeline_meters.sh).

## Instruments (capacity/major/minor in mL)
| instrument | reading edge (named in prompt) | L0 | L1 | L2 | secondary scale |
|---|---|---|---|---|---|
| oral_syringe | stopper ring nearest the nozzle | 5/1/0.2, 10/2/0.5, 3/0.5/0.1 | 3/0.5/0.1, 5/1/0.2, 10/1/0.5, 5/1/0.25 | 1/0.2/0.05, 3/0.5/0.1, 5/1/0.1, 10/2/0.2 | tsp on 5 and 10 mL; mg (printed concentration) on 1 and 3 mL |
| dosing_cup | meniscus bottom at centre | 30/5/2.5, 60/10/5, 30/10/2 | 30/5/2.5, 30/10/2, 50/10/2.5 | 30/5/2.5, 30/10/2, 60/10/5 | tsp and tbsp column on the same front face |
| dropper | meniscus bottom at column top | 1/0.25/0.1, 2/0.5/0.1, 1/0.2/0.05 | 1/0.25/0.05, 2/0.5/0.1, 3/0.5/0.1 | 1/0.2/0.05, 3/0.5/0.1, 2/0.5/0.05 | mg (printed concentration) |

Every cell has at least 3 scales, 2 distinct minors, 4 labelled majors and 12 reachable values.
Wrong edges are physical: stopper length 3 to 6 mm (rear ring), meniscus rise 1.5 to 2.5 mm in
cups and capped at the tube radius in droppers. Syringe graduations extend past capacity by the
stopper length. The cup is a frustum with floor thickness; line heights come from the exact
volume to height inverse.

## Question families (answers only from Family.program(spec); every family applies to every spec)
| family | answer_type | program | tolerance |
|---|---|---|---|
| read_dose | number_unit | volume_ml | 0.5 minor |
| read_secondary | number_unit | volume_ml times the unit factor (1/5 tsp, 1/15 tbsp, mg_per_ml) | min(0.5 secondary minor, 0.5 minor times factor) |
| minor_division | number_unit | minor_ml (prompt says "on the mL scale") | exact |
| to_target | number_unit | target_ml - volume_ml, delta uniform over [2 minor, 0.4 capacity] | 0.5 minor |
| at_or_above_target | yes_no | volume_ml >= decision_ml, sign drawn 50/50, margin >= 2 minor | exact |
| nearest_labelled_dose | label | letter of the printed major nearest volume_ml, nearest gap >= 2 minor | exact |

Templates are written in design.json; each ends with an "Answer:" line in the factory format.

## Knobs
Semantic: instrument, scale_set, value_snap (minor, quarter minor, continuous: never on a
tolerance boundary), secondary_unit, stopper_length_mm.
Nuisance: roll (0, +/-20, +/-30), label_text, finger_occluder (0, 0.3, 0.5), liquid_colour
(translucent saturated only: pink, amber, red, purple), background, lighting, blur (0, 0.5, 0.9),
jpeg (95, 80, 60), camera (L2: elevation bounded per spec so parallax <= 0.1 minor).

## Sampler constraints (deterministic, so they cannot fail at gate time)
S1 margins (2 minor); S2 minimum LOCAL minor spacing >= 5 px 2D / 4 px 3D; S3 occluder outside the
protected zone (reading edge +/- 2 minor, bracketing majors, ticks between them, unit text,
nearby secondary labels); S4 parallax <= 0.1 minor; S5 answer spread per cell.

## Gates (final degraded image against the SPEC)
- G1 reading_edge_recovered: within 0.2 minor (with parallax 0.1, worst case 0.3 < 0.5 tolerance).
- G2 tick_positions: unoccluded tick count and positions within 0.15 local minor_px.
- G3 wrong_edge_present: only where the spec offset >= 0.5 minor, within 0.3 minor.
- G6 secondary_scale_consistent. G7 label_ink within 20% of a clean render after undoing roll.
- G8 photo_edge_and_visibility (L2): the edge is found in the photo pixels, not the object mask;
  the mask is a cross-check (within 0.3 minor) that catches refraction or lens shift.
- G10 tick_contrast_after_degrade: minor ticks near the reading stay above a contrast floor.

Contract test (on the worker): determinism; pass rate >= 0.99 joint over image gates per
instrument and level; nuisance invariance of all answers and of the G1 measurement (< 0.1 minor);
balance (yes rate 0.4 to 0.6, MC letters uniform, no minor value > 50% in a cell, read_dose < 40%
on majors); negative tests for G1, G2, S3 and G10.

Sizes: pilot 50, full 600 (as the brief sets). Results are reported as marginals per instrument,
level and family, not per full cell, plus a 60-item level 1 ablation with nuisance sampled
independently of difficulty.

## Novelty versus prior art
- MeasureBench page (docs/sources/measurebench_page.txt): "wrong minor-tick count or reading the
  wrong edge of the meniscus". Edge choice is a known failure, so it is not claimed as new. We add
  control: the wrong-edge reading is stored in the spec and gated as visible, so the share of
  errors equal to it can be reported.
- MeasureBench: "Our pipeline procedurally generates a specified type of gauge with controllable
  visual appearance, enabling scalable variation in key details such as pointers, scales, fonts,
  lighting, and clutter." The saved MeasureBench texts do not mention syringes, cups or droppers
  (absence in saved text only). We add dose-specific families: secondary-unit reading including
  mg via a printed concentration, dose arithmetic, at-or-above decisions, nearest labelled dose.
- Linear-scale lab module: "a series of features were extracted like the major makers, the
  corresponding digits, and the level indicator location, from which the final reading was
  calculated." That is a feature-extraction reader, tested on "reading level from a syringe and a
  measuring cylinder"; ours is a VLM benchmark with programmatic answers, adding tapered cups and
  droppers. Its "For a randomly oriented syringe we carry out transformations to correct the
  orientation." becomes our gated roll nuisance.
- TickTockVQA: "struggling under common visual conditions such as occlusion, lighting variation,
  and cluttered backgrounds". Same axes, but the occluder never hides the evidence.
- Gauge VLM study: "robustness tests identify Gaussian blur as the strongest tested corruption".
  Blur is graded and bounded by G10.

## Response to review
| item | change |
|---|---|
| B1 cup parallax | camera aimed at reading height; per-spec elevation bound (S4); cup 30/10/1 dropped |
| B2 G8 mask | edge measured in photo pixels; mask only cross-checks |
| B3 guessable | 3+ scales and 2+ minors per cell, 12+ values, 4+ majors; targets drawn as deltas from the reading |
| B4 occluder vs G2 | G2 ignores occluded rows; S3 protects ticks, labels and unit text |
| B5 contract | answer types yes_no and label; every spec has a secondary scale, so no per-spec availability; templates written |
| M1 margin | G1 0.2, parallax 0.1; quarter-minor snap |
| M2 MC gap | 2 minor |
| M3 secondary | secondary_minor in spec; tolerance never looser than mL; same front face |
| M4 offsets | physical stopper length and meniscus rise; G3 only when offset >= 0.5 minor |
| M5 liquids | translucent saturated colours only |
| M6 mg | mg scale with printed fictional concentration on droppers and small syringes |
| M7 rotation | roll +/-20 (2D) and +/-30 (3D) on a fixed canvas; G7 checks labels after roll |
| M8 invariance | G1 evidence invariance plus G10 contrast gate |
| M9 pass rate | deterministic rules moved into the sampler; pixel floors raised |
| M10 sample size | marginal reporting; size kept at 600 as the brief sets |
| m1 to m6 | ablation split; stopper ring named in prompt and scale extended; "on the mL scale"; local spacing at cup top; CC0 credits and brand blocklist; quotes to be copied into docs/sources; "not for dosing" line |
