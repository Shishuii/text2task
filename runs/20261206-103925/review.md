# Review of design revision 1 (linear_chart, run 20261206-103925)

Files read: design.md, design.json, brief.json, the five usable cards and sources (FigureQA, DVQA, PlotQA, ChartQA, CharXiv), src/vtf/core/contract.py, src/vtf/generators/logbar/generator.py, tests/test_gauge_contract.py, src/vtf/harness/build.py, src/vtf/harness/score.py, tests/test_prior_work_quotes.py. EvoChart ignored as instructed.

All five novelty quotes are verbatim in the saved sources. The problems are in what is claimed from them (issue 32), not in the quoting.

Severity: blocker = the build or the dataset cannot be correct as designed; major = likely wrong answers, confounded results or a rule violation; minor = fix before release but not structural.

---

## A. Build and contract fit

1. **Blocker. Every family is emitted for every scene, but the design makes families chart-type specific.**
   Problem: `harness/build.py::_make` builds `rows` with `for fam in gen.families()` and calls `fam.template(spec)` and `fam.program(spec)` for every family on every spec. That comprehension is outside the try/except. `Family` has no applicability hook. A bar-chart scene would still ask `read_segment` (stacked only), `trend` (line only) and `pie_share` (pie only). These raise inside `_make`, so `pool.map` aborts the whole build. The design also never says that one image carries 5 to 8 questions, whereas "1000 items" reads as 1000 questions.
   Fix: do one of these and state it in the design.
   (a) Add `applies: Callable[[Any], bool] = lambda spec: True` to `Family` and filter in `build.py`. This changes the shared contract, so it needs explicit user approval.
   (b) Without touching the contract, fold the families into chart-agnostic ones that dispatch on `spec.chart_type` (for example `read_value` covers pie share and stacked segment). Each family must then have a defined behaviour for every chart type.
   Either way, define "item" as scene or question, report rows per scene, and use scene-clustered confidence intervals in `report` (several questions share one image and one data table).

2. **Blocker. Level numbering and level semantics do not fit the harness.**
   Problem: the design uses levels 1 to 3. Existing generators use 0 to 2: gauge tests parametrize `[0,1,2]`, and logbar dicts are keyed 0, 1, 2. `build.py` takes a single `--level`, and the pilot command in CLAUDE.md is `--level 1`. So "pilot 50, level 1 to 3 mixed" cannot come from one build call. "About 170 per chart type" cannot be selected at all, because chart type is not a CLI argument and must come from the seed. Level 1 allows only bar and line, level 2 only grouped, stacked, scatter and pie, so level and chart type are almost perfectly confounded (also with n_series, minor ticks and value grid). Any "level 2 is harder than level 1" finding would really be "stacked, scatter and pie vs bar and line".
   Fix: use levels 0 to 2. Draw chart_type from `Random(seed)` with an explicit stratified rule, for example `seed % 6`, and allow every chart type at every level. Let level control only numeric difficulty (reading step, n categories, continuous values, nonzero origin). Make the full 1000 a crossed chart_type x level design (about 55 per cell) so the effects can be separated.

3. **Major. Knob kinds and levels do not match `contract.Knob`.**
   Problem: `Knob.kind` is `"semantic"` or `"nuisance"`, and `levels` is a list with index 0 the easiest. The design uses a third kind, "difficulty", and gives levels as dicts per level or as the string "{1,2,2.5,5} x 10^k". `legend_position` and `gridlines` are labelled difficulty but have no ordering. The generator also needs a `meta` card with `prior_work` entries (source, quote, used_for). The quote test reads `docs/sources/<source>.txt`, but the sources currently sit under `runs/20261206-103925/sources/`.
   Fix: map difficulty to "semantic". Give each knob a list ordered easiest first. Decide explicitly whether orderless options such as legend position are semantic or nuisance (see issue 30). Copy the five sources to `docs/sources/` under the slug names the card uses. Add `meta` (domain, description, tags, status, requires, contract_test, prior_work) and register the generator in `library.py` and `registry.py`.

4. **Minor. Label answers with two names cannot be scored, and `set` is not scorable.**
   Problem: `score.py` implements only yes_no, label, time and number_unit and raises `NotImplementedError` for `set`. The trend label variant ("between which two consecutive x labels", level 3) has a two-name answer. `_label_key` keeps only alphanumerics, so "Feb to Mar", "Feb-Mar" and "Mar, Feb" are different keys, and a correct model fails on format. `_label_key` also strips a leading "bar ", "tag " or "gauge " word, so the vocabulary must not contain names that start with those words.
   Fix: replace the variant with a single-name answer ("The largest rise ends at which x label? Answer with the label exactly as printed"). Add "Answer with the name exactly as printed" to every label question. Do not use `set` unless the scorer is extended with a test.

5. **Major. The number_unit answer format and unit check are underspecified.**
   Problem: the scorer requires `true_u.lower()` to appear in the model's answer and takes the first number found (commas stripped). The design says only "format it to the axis decimals". It does not say that `program` returns `(value, unit)`, and it gives no unit for read_value, arithmetic, count_above or the pie "%". Units such as "M USD" or "uSv/h" are easy to mis-format ("$5M"), so the unit check will inject format failures that look like reading failures. "Axis decimals" rounding also eats the gate margin. Example: major 2.5, minor_div 5, t = 0.125, gate 0.0625, axis decimals 1 gives rounding error up to 0.05, which is 80% of the gate before any pixel error.
   Fix: `program` returns `(float, unit)` with the spec value unrounded, or rounded to 0.05 t or finer. Use short single-token units from a fixed list. The template ends with "Finish with a line 'Answer: <number> <unit>'" and names the unit, as logbar does. Counts use unit "". For pie say "Answer: <number> %". Report `format_error` separately, as the scorer already does.

---

## B. Gates and the "compare against the spec" rule

6. **Major. The mark gate runs on a "clean render", not on the delivered image.**
   Problem: gate 1 says "measure ... from the clean render via exact series colours". `domain_checks(spec, render)` receives only the delivered `Render`. A "clean render" means re-rendering from the spec inside the gate, which compares the spec with itself and never checks the pixels the model sees (JPEG, blur, downsample and resize bugs are invisible). logbar measures the delivered image. Nuisance invariance then "widens the gate for blur", so the shipped image has no 0.5t guarantee. CLAUDE.md allows loosening only with a written reason, and this one hides the failure mode the gate exists for. "Exact series colour" also does not survive JPEG: exact colour matching fails at q60.
   Fix: measure the delivered image with soft colour coverage, as `measure_bars` does (1 minus normalized colour distance, 0.5 crossing, sub-pixel). Keep the gate at 0.5t for every nuisance combination. If blur or JPEG makes that impossible, remove that combination from the ship set or cap blur (for example sigma <= 0.5 at 1024 px) so the gate never needs widening. Document the cap in the card.

7. **Major. The tick-position gate is too loose and does not check tick labels.**
   Problem: tick marks only have to be within 1 px of the spec affine. At level 2/3 the mark gate is 0.5t, which can be about 1 to 1.6 px (issue 11), so a 1 px tick error uses most of the budget. It would also hide the (ss-1)/2 offset class of bug that CLAUDE.md warns about (0.375 px at 4x). Nothing checks that the label text under a tick equals the spec value, and the plot box in aux is shared with the affine, so a mislabelled axis passes every gate while every answer is wrong.
   Fix: measure tick centres to sub-pixel and require <= 0.25 px. Add a label check that re-renders each tick label from the spec with the same font and size and correlates it with the image crop (a spec-vs-pixels test, not an aux echo). Add a negative test that swaps two tick labels and must fail.

8. **Major. `no_value_labels` is not theme-aware and has coverage holes.**
   Problem: "dark cluster" breaks on the dark theme, where text is light. The allowed pixel set (background, gridline, axis, series colour) depends on theme and gridline setting, so the gate needs spec-derived masks. The reference line for count_above (printed tick or dashed line) needs a label, and that label is text inside the plot box. Value text outside the plot box (title, above the box, a data table) is not checked. Text drawn in a series colour is not detected.
   Fix: derive allowed colours per theme from the spec. Place threshold labels outside the plot box on the axis. Extend the check to titles and axis labels (digits may appear only in tick labels, verified by glyph rendering from the spec as in issue 7). Add negative tests in the dark theme and with a series-coloured label.

9. **Minor. Lanczos downsampling biases the edge and fringe tests.**
   Problem: the design uses LANCZOS. Lanczos adds ringing around bars and thin lines, which pollutes the "anti-alias band allowed" classification in gate 4 and the colour coverage in gate 1. logbar uses `Image.BOX`, which makes the sub-pixel edge exact to 1/(2*SS) px, the property its half-tolerance gate relies on.
   Fix: use BOX and keep the 4x supersampling. State in the design that edge positions are exact to 1/8 px.

10. **Major. Line vertex and scatter centre measurement are not reliable at 0.5t.**
    Problem: "measure ... line vertex ... via exact series colour". For a thick polyline the colour centroid at a vertex column is biased when the left and right slopes differ. With "bold" lines and steep slopes the bias can be a few pixels, more than 0.5t. In scatter with 20 to 40 points, touching markers of one colour merge into a blob and give no centre, and overlapping markers of different colours occlude each other. Gate 7 only keeps foreign marks away from the queried point.
    Fix: draw a marker at every line vertex and measure the marker centre, not the polyline. For scatter, require a minimum centre spacing of about 2.5 marker diameters for all points in the sampler (constructively), not only for the target. Cap line width so the vertex test is valid, and run the gate with the boldest nuisance setting.

11. **Major. No pixel floor on tolerance, and the tick count is not specified.**
    Problem: t = 0.25 r is an axis-unit quantity. With a plot box about 400 px tall and 6 to 10 majors, a major is 40 to 65 px. At level 2/3 with minor_div 5 that gives r = 8 to 13 px, t = 2 to 3 px and a mark gate of 1 to 1.6 px. If the sampler picks a range with 12 or more majors, t drops below 2 px, and blur, JPEG and VLM image resizing dominate. The design never gives the number of major ticks, the plot box size, or how `major_step` is chosen from the data range.
    Fix: specify 4 to 8 major ticks. Require r >= 8 px and t >= 2 px at the smallest canvas and largest font scale, else resample. Add the px floor to the gate list.

12. **Major. The negative test is too weak and covers too little.**
    Problem: shifting a mark by 2t trivially trips a 0.5t gate. It would also trip a gate loosened to 1.9t, so it does not prove sensitivity. Only mark_geometry and no_value_labels are covered. pie_geometry, tick_positions, legend_consistency, target_visibility and decidability have no negative test. `test_gauge_contract` renders a different spec and keeps the original spec's claim; the design edits pixels instead.
    Fix: for each chart type, render a different spec and check that the original spec's gates fail (as the gauge test does). Add a shift of 0.75t to 1.0t that must fail. Add per-gate negatives: rotate the pie by 3 percentage points, move a tick, swap legend colours, put a foreign mark within 3 radii.

13. **Major. The nuisance-invariance test is vacuous as designed.**
    Problem: "re-render with every nuisance knob changed; `program(spec)` identical" passes for any generator whose `program` ignores nuisance fields, as in the gauge test. It proves nothing about the image, and the design's "re-render one spec under many styles" goal needs sampling with separate random streams: if nuisance draws share the RNG with data draws, the same seed with another nuisance gives different data. Several sampler rules also depend on nuisance: target_visibility uses marker radius, text_layout uses font scale and canvas, legend placement uses theme. A semantic spec can be valid under one nuisance and invalid under another.
    Fix: split the spec into `semantic` and `nuisance` parts, each with its own `Random` derived from the seed. Evaluate every sampler constraint at the worst-case nuisance (largest markers, largest font scale, smallest canvas, boldest line). Test: the same semantic part under three nuisance draws gives identical answers and all gates pass.

14. **Major. The 0.99 pass rate will not hold if gates do the filtering.**
    Problem: the design says "Failed items are dropped". The contract test asks for >= 0.99 domain pass rate. With 13 gates, and a single scene that must satisfy every family's margin at once (compare gap 3t, extremum runner-up 3t, trend 4t, count_above 2t, stacked segment sizes, scatter spacing, legend free corner), most random draws fail, so the drop rate will exceed 1%. That invites loosening a gate, which CLAUDE.md forbids without a written reason. Dropping also biases knobs (legend inside, dense scatter and 12 categories are dropped more often).
    Fix: sample constructively. Choose targets first, then draw values that meet every margin (as logbar's 2000-try loop does inside `sample_spec`). Report rejection by gate and by knob in `build_report.json`. If a knob combination cannot pass above 0.9, remove it from the grid.

---

## C. Tolerance, decidability, ill-defined combinations

15. **Major. Tolerance at level 3 produces a floor effect, and level 2 allows a snapping shortcut.**
    Problem: at level 3 values are continuous and t = 0.25 r. A perfect "round to the nearest minor tick" strategy is right only 50% of the time (uniform error in +-0.5 r against a window of +-0.25 r). At level 2 the values sit on minor ticks, so snapping to the nearest tick is right 100% of the time. Level 2 therefore tests tick snapping, and level 3 tests sub-tick interpolation to 2 to 3 px, well below one image token for Qwen3-VL (about 32 px). Expect Qwen near 0 on level 3 reads, which gives no discrimination.
    Fix: calibrate before freezing. Run `calibrate` on 100 items per level and look at the error distribution. Report a continuous score (error divided by r) beside pass/fail. Consider t = 0.5 r for continuous values and keep 0.25 r only where values sit on the grid. Write the reason in the card if kept.

16. **Major. Decidability margins are below one minor division at levels 2 and 3.**
    Problem: compare gap 3t = 0.75 r, trend 4t = 1.0 r (one minor step), count_above 2t = 0.5 r. The brief assumes trend uses "monotone or clearly sloped series"; a delta of one minor step (8 to 13 px) is not clearly sloped. The margins are valid against the 0.5t gate error but not for visual decidability of non-adjacent bars. The 3 px floor is stated "at output scale" while the canvas varies between 800x600 and 1024x768, and VLM preprocessing changes it again.
    Fix: express the margin as a fraction of plot height and in px, for example gap >= max(3t, 12 px, 0.03 of plot height). Raise trend to max(4t, 2 r). For count_above use margin >= marker radius + 2t for scatter (issue 21). Keep the t-based margin as a lower bound only.

17. **Major. The scatter `read_value` target is undefined.**
    Problem: "the y value of the <colour> <marker> point" is ambiguous. Groups of 10 to 40 points share a colour and marker shape, so several points match. Gate 7 only keeps foreign marks 3 radii away; it does not check that the description is unique. The brief requires the answer to be visually decidable.
    Fix: the queried point gets a unique cue drawn by the renderer from the spec (for example a black ring), and the question says "the point circled in black". Alternatively ask "the point with x = X" with x values on distinct major gridlines. Add a gate that the cue is unique and does not hide the marker centre, with a negative test using two cues.

18. **Major. Stacked bar: `compare_pair`, `extremum` and `arithmetic` scopes are not defined.**
    Problem: the table says "stacked: totals" for compare_pair and an unspecified "scope" for extremum. In a stacked chart "which series is highest in category C" is about a segment, "which category is highest" is about the total, and `arithmetic` on A and B could be totals or segments. A segment difference needs four boundary reads (error up to 2t, while the table gives 2t, so no safety factor). No minimum segment height is stated, so a segment of a few pixels can be queried; a 4 px sliver is neither identifiable by colour nor measurable.
    Fix: name the scope in the template ("total of ...", "segment of series S in category C"). Keep stacked arithmetic to totals, or give segment arithmetic tolerance 4t and gap margins 6t. Require every segment >= max(4t, 10 px), enforced in the sampler. Make the legend order match the visual stack order (bottom to top) or test the mismatch explicitly.

19. **Major. Grouped bar extremum scope.**
    Problem: "which category | series" is not a single question for grouped bars. "Which series is highest in category C", "which category has the highest value of series S" and "which series has the highest total" have different gaps. The design's gate 6 says only "runner-up gap >= 3t".
    Fix: define the templates with their own scope, tag the scope in the spec, balance the answer over scope, and check the gap on measured bar tops, not only on the spec.

20. **Major. The pie chart definition is incomplete.**
    Problem: not stated are the number of slices, whether slices are named by a legend or by labels, the slice order, and the start angle and direction. If slices are sorted descending (common), the extremum is always the first slice, which is guessable. If names sit inside the wedges, gate 4 (no text in the plot box) fails. A legend needs one distinct colour per slice, and the palette rule (issue 22) cannot hold for many slices. A tolerance of 2.0 pp on a 1 pp grid equals the resolution of rounding to the nearest 5 (error <= 2.5, and <= 2 for 80% of values), so a coarse eyeball estimate passes, and a constant guess near 100/k can often land within 2 pp when k is small. The scorer also needs "%" in the answer text, so "25 percent" fails.
    Fix: 3 to 6 slices (up to 8 at level 3 with a verified palette). Random slice order and start angle. Legend only, in spec order. State the "%" unit requirement in the template. Add a "best constant guess within tolerance" baseline for pie_share. Limit shares on multiples of 5 to about 30% in the sampler.

21. **Major. `count_above` margin is not visual for scatter, and the family merges counting with reading.**
    Problem: every value only needs to be 2t from the threshold. At level 2/3 that is 0.5 r, about 4 to 6 px, less than a marker radius (3 to 6 px). A marker that straddles the dashed line cannot be assigned "above" or "below" by eye, although its centre can. With 20 to 40 points the question also measures counting. The family is filed under skill "comparison", which mixes it with compare_pair in per-skill reports.
    Fix: margin >= marker radius + 2t, enforced in px at the worst-case nuisance. Limit the count to 15 points on either side of the line. Give the family its own skill name ("counting"). Choose the target count first (uniform over 0..n), then place the points, so no count exceeds 30% by construction.

22. **Major. The palette separation rule (CIEDE2000 >= 25) is likely infeasible for the stated palettes and counts.**
    Problem: Set2 is a pastel palette and Dark2 has several dark, similar tones, so neither is likely to have 3 or 4 members pairwise >= 25, let alone 8 to 12 pie slices or 12 categories. The rule is also silent on distance to the background, to gridlines, to the grey ggplot_like panel and to the dark background. Palettes that pass differ in contrast, which makes palette a difficulty knob rather than a nuisance.
    Fix: add a unit test that computes the minimum pairwise CIEDE2000 and the minimum distance to the theme background for each palette and each n. Remove (palette, n) pairs that fail. Pick series colours as a verified subset per (palette, theme, n). Add the constraint distance to background >= 25.

23. **Minor. Nonzero y origin is well defined only with extra rules.**
    Problem: restricting bars to origin 0 and allowing a nonzero origin for line and scatter is right. Remaining gaps: `ymin` must be a major tick, the first tick label must be printed, negative values and zero crossing are not mentioned, and the truncated axis changes pixels per unit, so t in px depends on the data range.
    Fix: require ymin on a printed major tick. Say whether negative values are allowed (suggest no). Apply the px floor on t after truncation (issue 11).

24. **Minor. Horizontal bars (level 3) are not specified.**
    Problem: matplotlib draws the first category at the bottom, readers expect it at the top, and for grouped and stacked horizontal bars the legend order is reversed against the visual order. The design does not say which types can be horizontal, how the affine flips, or how the plot box changes when long category names sit on the y axis. Orientation is also bundled with level 3, so it cannot be isolated.
    Fix: list the allowed types (bar, grouped, stacked), choose top-to-bottom order, write the affine for both orientations in one function used by render and gates, and make orientation an independent semantic knob that can be crossed with level.

25. **Minor. Line chart x labels, and arithmetic over 3 or more reads.**
    Problem: "x_a < x_b" and "rise between consecutive x labels" need ordered labels, but the vocabulary is "fixed neutral" (names like Argon and Boron in logbar). Trend over unordered names is odd, and alphabetical order would be a free cue. The level 3 text requires "arithmetic over 3 or more reads", but the family table defines only difference and sum of two values and a mean (7 to 12 reads), so the mean is the only 3+ case.
    Fix: line charts use ordered labels (years or months). Add a "sum of three" or "range = max minus min" variant if 3-read arithmetic is wanted, with tolerance 3t and the sampler gap rules applied.

26. **Minor. Minor tick values such as 0.625 are unnatural.**
    Problem: major 2.5 with minor_div 4 gives 0.625, and major 5 with 4 gives 1.25. These produce odd tick spacing and long decimals.
    Fix: restrict (major, minor_div) to pairs with a clean minor step: 1 with 2, 4, 5; 2 with 4, 5; 2.5 with 5; 5 with 5 and 2. Document the table.

---

## D. Balance and guessability

27. **Major. Balance gates are statistical on cells that are too small, and miss position bias.**
    Problem: "yes_no within 45 to 55%" on a cell of about 35 items (a family x chart type cell in 1000 items) is inside normal sampling noise (standard error about 8 points), so a correct sampler can fail it and a biased one can pass. "Chi-square p > 0.01" has little power. Balancing yes/no alone does not remove the correlation between the answer and a nuisance such as "A is the left bar", "A is first in the legend" or "x_b is the last point". The compare template uses only "greater than", so a model's yes-bias cannot be separated from the answer prior. For lines, a data generator with drift makes the last point the maximum too often.
    Fix: balance by construction (exactly alternate yes and no within every chart type x family cell, same for max and min). Balance the joint of (answer, left/right position) and (answer, rise/fall). Add paraphrase variants ("less than", "lower than") with the same answer logic. Make the extremum answer position uniform over the index within each n, not pooled. Sample line values without drift.

28. **Minor. The baseline design is thin.**
    Problem: a "question without image" run is out of distribution for a VLM and does not show which questions the text gives away. The majority baseline is meaningful only for categorical answers. Numeric answers (read_value, arithmetic) need a "best constant guess within tolerance" baseline.
    Fix: add a mismatched-image baseline (the question with an image from another scene of the same chart type and level) next to the blind text-only run. Add a constant-guess baseline for number answers. Investigate any family where blind or mismatched accuracy exceeds chance by 10 points before release.

29. **Minor. Level 1 answers are half on major ticks.**
    Problem: values on half-major steps put 50% of answers on gridlines by construction, and the concentration rule (<= 40% on round majors) is applied only to levels 2 and 3. At level 1 a reader can name the nearest gridline and be right half the time.
    Fix: state this deliberately, or sample level 1 on quarter-major steps with t = major/16, or apply the 40% rule to level 1 as well.

---

## E. Nuisance vs difficulty confounds

30. **Major. Several "nuisance" knobs change difficulty or validity.**
    Problem: CLAUDE.md says nuisance must not change an answer, and the brief wants clean per-level difficulty. In this design:
    - `canvas_size` (800x600 vs 1024x768) changes pixels per unit by about 28%, so t in px, the gate in px and the 3 px floor all change.
    - `font_scale` and `legend_position` change the plot box (and so pixels per unit) when layout is computed from font metrics.
    - `theme` includes gridlines, spines and background (ggplot_like grey panel, dark), which overlaps the `gridlines` difficulty knob. Level 1 "gridline at every major tick" conflicts with `gridlines: none`.
    - `palette` (pastel Set2) changes mark contrast.
    - `line_width_marker_size` changes how well vertices and scatter points can be located and changes the visibility margin.
    - `blur` and `jpeg` drawn per item change the effective precision, and the gate is widened for blur.
    Fix: fix the plot box in px independent of font scale and legend position (reserved margins), so pixels per unit depend only on the axis range. Move gridlines out of theme. Randomise canvas, palette and marker size but record them in provenance and report accuracy per nuisance value. For headline numbers use a fixed nuisance setting (canvas 1024x768, no JPEG, no blur) and run the nuisance sweep as a separate paired experiment.

31. **Minor. Question wording is a single template per family.**
    Problem: the novelty section takes CharXiv's stress test on "slightly different charts or questions" as a design input, but the design varies only the chart. With one template per family the dataset has exactly the template-based weakness that the quoted CharXiv text criticises.
    Fix: add 2 to 4 paraphrases per family, chosen by a separate RNG stream, with identical answers and a test that they share the same `program`.

---

## F. Prior-work claims and licences

32. **Major. Several novelty claims go beyond the quoted text.**
    Problem, claim by claim:
    - FigureQA: the saved abstract lists "line plots, dot-line plots, vertical and horizontal bar graphs, and pie charts" and "the numerical data used to generate each figure". So pie is not new, and "data-backed" is FigureQA's own idea. The chosen quote (15 templates) supports only the template point. The numeric-answer difference is supported by PlotQA's abstract (FigureQA and DVQA lack "real-valued data"), not by FigureQA's.
    - PlotQA: "plus pie and scatter" is not a difference with respect to FigureQA (pie). "We also forbid printed value labels" implies PlotQA prints or allows them, and nothing in the saved text says so. "A pixel gate proves each answer is readable" is a feature of this project, not a gap shown by the sources; say "we add" and drop the contrast. PlotQA uses real-world data; ours is random synthetic data.
    - ChartQA: the abstract says its questions "involve several logical and arithmetic operations", so multi-read arithmetic is not a difference. The supportable difference is generator-verified, tolerance-graded numeric answers.
    - DVQA: "bar charts only" is supported by the abstract; the table-behind-each-chart idea rests on the repo quote in the card, not on the quote the design cites.
    - CharXiv: the 34.5% figure is about stress tests with different charts or questions on other benchmarks, so it does not support the claim that our chart-only nuisances measure the same thing (issue 31).
    Fix: rewrite each `our_difference` to claim only what the saved text supports, and use "we also include" for scatter and for the tolerance gate. Keep the known_limits line that only abstracts were read. For any claim about full-paper content, fetch the paper with `fetch_source` first. Run `tests/test_prior_work_quotes.py` after copying the sources to `docs/sources/`.

33. **Major. Licence and attribution gaps.**
    Problem:
    - Set2 and Dark2 are ColorBrewer palettes, released under Apache-2.0 with a required notice ("Colors from www.ColorBrewer.org by Cynthia A. Brewer, Geography, Pennsylvania State University"). tab10 comes from matplotlib (PSF-style licence) and Okabe-Ito is a published palette. The design records none of these.
    - Fonts: DejaVu has its own free licence (Bitstream Vera derivative), Liberation 2.x is SIL OFL 1.1 and 1.x was GPLv2 with a font exception. The design says only "free licences", with no versions. The worker image (Python plus Blender) may not have these fonts, so images built on the cluster differ from images built locally. That breaks byte-identical determinism across machines and silently changes glyph shapes.
    - Priors: FigureQA and DVQA code and data are "unknown", ChartQA code is GPL-3.0 and its data licence is unknown, CharXiv questions are CC BY-SA 4.0 with images copyrighted by their authors and evaluation-only terms, and PlotQA's separate pipeline repo licence was never checked. The design copies no code or data from any of them, which is correct, but the card should say so.
    - The licence of the generated dataset is not stated.
    Fix: add a NOTICE section to the card with the ColorBrewer notice and font names and versions. Bundle or pin the fonts in the worker image, check availability at import time, and put the font file hash in provenance. State "design ideas only, no code or data copied" for every prior, and record the dataset licence the user chooses. Do not mix any CharXiv item into this dataset.

---

## G. Evaluation plan

34. **Minor. Pilot and full sizes cannot support the planned breakdowns.**
    Problem: a 50-item pilot "balanced over chart_type x family" is about 2 items per cell across 20 or more cells, which is enough only to smoke-test the build. A 1000-item set with about 170 per chart type and 3 to 5 families per type gives roughly 35 to 55 items per (type x family) cell, a 95% interval of about +-15 points, and level cuts are smaller still. The design also does not say whether 1000 means scenes or questions.
    Fix: state the unit (scenes). Plan the full set as a crossed design (type x level) with at least 60 scenes per cell, or restrict claims to type-level and family-level marginals. Report intervals clustered by scene. Call the pilot a pipeline check.

35. **Minor. Prompt and image-size assumptions are not recorded.**
    Problem: the design says "Qwen through the openai client" but gives no prompt format, and the scorer needs an "Answer:" line. Pixel tolerance also depends on the maximum image size the vLLM server accepts, which is not recorded.
    Fix: reuse the logbar prompt suffix and record the server's max pixel setting in run metadata.

---

## Summary

Blockers: 1, 2. Majors to resolve before the first contract test is written: 5, 6, 7, 10, 11, 14, 15, 16, 17, 18, 19, 20, 21, 22, 27, 30, 32, 33 (also 8, 12, 13 and 3 which affect the contract test itself).

Worth keeping: the spec-derived affine with fixed geometry only in aux; the (ss-1)/2 centre rule; the 0.5t gate against a t that already carries a factor-of-two margin for k-read propagation; explicit runner-up margins for extremum and compare; bars restricted to a zero origin; a no-printed-labels gate; verbatim quotes and the "no claims about metrics" line in known_limits.
