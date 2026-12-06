# Design: linear chart generators (run 20261206-103925), revision 2

Revised after review.md (35 issues). design.json is the full spec; issue numbers in brackets.

## Decision and structure
- reuse_generator: null. The brief wants a new generator and rules out log_bar_chart.
- One package `src/vtf/generators/linchart` with six registered generators: chart_bar,
  chart_grouped_bar, chart_stacked_bar, chart_line, chart_scatter, chart_pie. Each carries only the
  families that apply to it, so harness/build.py (which emits every family per scene) works without
  a contract change [1].
- Levels 0, 1, 2; every chart type at every level; level sets numeric difficulty only [2].
- Item unit is the scene; reports use scene-clustered intervals.

## Backend
PIL at 4x supersampling, BOX downsampling (edges exact to 1/8 px) [9]. Spec-derived affine shared by
render and gates; fixed plot box so px per unit depends only on the axis range [30]. Bundled DejaVu
fonts with hashes in provenance [33].

## Axis and tolerance
4 to 8 major ticks; clean (major, minor_div) pairs; r >= 10 px and t >= 2.5 px [11, 26].
Levels 0 and 1 (values on the grid): t = 0.25 r. Level 2 (continuous): t = 0.5 r [15].
Propagation: two reads 2t, three reads 3t, mean t, stacked segment 2t. Pie: 2.0 pp (level 0),
1.5 pp (levels 1, 2). program returns the unrounded value and a single-token unit [5].
Calibrate on 100 scenes per level with Qwen3-VL before freezing.

## Families
| family | generators | answer_type | tolerance or margin |
|---|---|---|---|
| read_value | bar, grouped, stacked (total), line, scatter (ringed point) | number_unit | t |
| read_segment | stacked | number_unit | 2t, segments >= max(4t, 10 px) |
| pie_share | pie | number_unit (%) | t_pp |
| compare_pair | all six, scope named in the template | yes_no | gap >= max(3t, 12 px, 0.03 plot height) |
| extremum | all six, scope named and tagged | label | runner-up gap >= max(3t, 12 px) |
| trend | line, bar (ordered years) | yes_no | delta >= max(4t, 2r, 12 px) |
| largest_rise | line | label (later x label) | runner-up gap >= max(4t, 12 px) |
| arithmetic | bar, grouped, stacked (totals), line | number_unit | 2t, 3t or t |
| count_above | scatter, bar | number_unit, skill counting | values >= marker radius + 2t from the line |

2 to 4 paraphrases per family from a separate RNG stream [31]. Label answers: "exactly as printed",
vocabulary avoids words the scorer strips [4].

## Knobs
Semantic: level, orientation (bar types), gridlines, legend position (outside only).
Nuisance: theme, palette (tab10, Okabe-Ito, Dark2 with verified subsets, CIEDE2000 >= 25 pairwise and
to background [22]), font, font scale, mark weight, canvas, JPEG (>= 75), blur (<= 0.5).
Semantic and nuisance parts use separate RNG streams; constraints hold at worst-case nuisance.
Headline numbers use one fixed nuisance; the nuisance sweep is a separate paired run [13, 30].

## Sampling and gates
Constructive sampling with balance by construction (alternating yes/no and max/min, uniform
positions, uniform count targets) [14, 27]. Gates on the delivered image: mark_geometry (soft
coverage, 0.5t, never widened) [6], pie_geometry, tick_positions (0.25 px) and tick_labels (glyph
correlation from the spec) [7], theme-aware no_value_labels [8], legend_consistency,
decidability_margins, target_visibility, px_floor, text_layout, per-gate negative tests including a
0.75t shift and a different-spec render [12], nuisance invariance on the delivered images,
determinism, pass rate >= 0.99.

## Evaluation
Pilot 54 scenes (pipeline check), full 1080 (60 per generator x level cell) [34]. Qwen3-VL-30B via the
openai client now, Claude sonnet later. Baselines: blind, mismatched image, majority, constant guess.
150-scene human audit.

## Prior work (quotes verbatim from runs/20261206-103925/sources)
- FigureQA: "We formulate our reasoning task by generating questions from 15 templates". Its figures
  already include "line plots, dot-line plots, vertical and horizontal bar graphs, and pie charts",
  so our approach is borrowed; we also include scatter, grouped and stacked bars.
- PlotQA: "Existing synthetic datasets (FigureQA, DVQA) for reasoning over plots do not contain
  variability in data labels, real-valued data, or complex reasoning questions." We share real-valued
  answers; our data is synthetic, not real-world.
- DVQA: "we present DVQA, a dataset that tests many aspects of bar chart understanding in a question
  answering framework." We cover six types; licence unknown, ideas only.
- ChartQA: "people often ask a variety of complex reasoning questions that involve several logical
  and arithmetic operations". Arithmetic is not new; only spec-computed, tolerance-graded answers are.
- CharXiv: "existing datasets often focus on oversimplified and homogeneous charts with
  template-based questions, leading to an over-optimistic measure of progress." This applies to us; we
  claim no realism.

## Licences
Ideas only from all five priors. Dark2 carries the ColorBrewer notice. Fonts bundled with licence.
Sources are copied to docs/sources/ for the quote test.

## Decisions at checkpoint 2 (user, 2026-12-06)
- Build scope: first wave only, chart_bar, chart_line and chart_scatter. Grouped bar, stacked bar and pie are deferred to a second build; the shared package must allow adding them later.
- Dataset licence CC BY 4.0. Sizes 54 pilot, 1080 full (for the full six-type set).
