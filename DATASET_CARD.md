# Dataset card: Visual Task Factory, meter reading and charts

## Summary

Synthetic visual question answering about measuring instruments (pressure gauges, instrument panels, wall clocks, multi-dial electricity meters, thermometers, measuring cylinders) and log-scale charts. Every reference answer is computed by a program from the scene specification that also drew the image. No model and no human annotator produces any answer. Every image is re-measured with classical computer vision before a task is kept.

## Intended use

- **Evaluation** of vision-language models on instrument reading: reading a needle against a scale, understanding scale divisions, threshold decisions, comparison across gauges, arithmetic over readings, spatial reference by nameplate, and abstaining when the evidence is hidden.
- **Diagnosis** of failure modes: each task records the full spec, so accuracy can be broken down by any knob (tick density, mixed ranges, tilt, glare, light, occlusion).

Not intended as a substitute for real-photo benchmarks of industrial meters. Use it alongside one (see Limitations).

## Generators

| Generator | Version | Image | Question families |
| --- | --- | --- | --- |
| `analog_gauge` | 0.1.0 | one 512 px dial | `read_value`, `minor_division`, `in_band` |
| `gauge_panel` | 0.1.0 | panel of 3 to 6 dials, 360 px each, with nameplates | `compare_highest`, `difference`, `count_out_of_band`, `spatial_read`, `read_or_abstain` |
| `gauge_3d` | 0.1.0 | photoreal 768 px Blender (Cycles) render: housing, glass, wall, pipe, lights, varied camera | `read_value`, `minor_division`, `in_band` |
| `analog_clock` | 0.1.0 | one 512 px wall clock, 2 or 3 hands, Arabic, Roman or no numerals | `read_time`, `add_minutes`, `hand_angle` |
| `dial_meter` | 0.1.0 | electricity meter, a row of 3 to 5 dials turning in alternating directions | `read_meter`, `read_dial`, `usage_since` |
| `thermometer` | 0.1.0 | liquid-in-glass thermometer with Celsius and Fahrenheit scales | `read_celsius`, `read_fahrenheit`, `above_threshold` |
| `measuring_cylinder` | 0.1.0 | graduated cylinder with a concave meniscus | `read_volume`, `minor_division`, `to_mark` |
| `log_bar_chart` | 0.1.0 | bar chart with a log10 value axis, 3 to 10 bars over 2 to 6 decades | `read_bar`, `ratio`, `largest`, `count_above`, `order_of_magnitude_gap` |
| `chart_bar` | 0.1.0 | vertical or horizontal bar chart, linear axis, dashed threshold | `read_value`, `compare_pair`, `extremum`, `trend`, `arithmetic`, `count_above` |
| `chart_line` | 0.1.0 | line chart with 1 to 3 series and a legend | `read_value`, `compare_pair`, `extremum`, `trend`, `largest_rise`, `arithmetic` |
| `chart_scatter` | 0.1.0 | scatter plot with 2 to 4 groups, one ringed point, dashed threshold | `read_value`, `compare_pair`, `extremum`, `count_above` |

Code: `src/vtf/generators/<name>/generator.py`. List them with `python -m vtf.generators.library list`.

**3D gauge validation.** The dial face is the same 2D drawing used as a texture, so answers are unchanged. The needle gate has two parts: geometry from the renderer's object-index mask of the needle, taken back to dial coordinates through the exact needle-plane projection Blender exports (shadows and reflections cannot move it; measured error on a level-2 pilot: mean 0.013 deg, max 0.057 deg); and visibility in the photo itself (needle at least 30 grey levels darker than the dial beside it), which drops scenes where glare or darkness hides the needle. Glass is modelled as reflection without refraction, so the cover adds highlights but cannot shift the needle.

**Meter-reading generators** (designs from MeasureBench, It's About Time, ClockQA and UFPR-ADMR; verbatim quotes on each generator card, checked against `docs/sources/`; MeasureBench's code carries no licence, so none of it is reused). Gates re-measure the indicator in the final image and compare it with the spec:
- `analog_clock`: minute hand in the ring beyond the hour hand's tip, second hand by its red colour, hour hand with both excluded. Measured error over 600 scenes: minute hand mean 0.08 deg, hour hand max 0.4 deg (gates: 1.5 and 2.5 deg). Hands closer than 14 deg are never sampled. Clock answers are times ("H:MM") scored on a 12-hour dial; level 0 is exact, levels 1 and 2 allow one minute.
- `dial_meter`: every pointer re-measured, max error 1.0 deg against a 2 deg gate. Pointer positions follow the real carry rule (a pointer has passed its digit only if the dial to its right has passed zero), and level 2 deliberately includes pointers within 0.05 digit of a mark. Answers are exact.
- `thermometer`: column top found by the sub-pixel edge of the liquid in the bore, max error 0.06 of a minor division (gate 0.25). Tolerance is half a minor division of the scale asked about.
- `measuring_cylinder`: bottom of the meniscus re-measured (max error 0.055 minor division) and the meniscus climb at the glass checked against the spec, so reading where the liquid meets the glass is always outside tolerance from level 1.
- Not gated: text. A relabelled scale with an unchanged indicator would pass; numerals are legible by construction (fixed font sizes, ticks at least 4 px apart) until an OCR gate exists.

**Log-axis charts.** Tolerances are in dex (log10 units): a quarter of the smallest gridline step. Bar tops are re-measured from pixels through the axis transform.

**Linear charts** (designed by the orchestrator run `runs/20261206-103925` from FigureQA, PlotQA, DVQA, ChartQA and CharXiv; ideas only, no code reused). No value is printed on any mark. Gates re-measure every bar end and point against the spec (within half the answer tolerance), check tick positions, correlate every tick and category label with its spec text, check the legend colours, and reject stray value-like pixels inside the plot. Comparisons and extremes need a visible minimum gap; scatter comparisons use interior ticks only, because comparing with an axis end can be answered without the image.

**Photo versions of the linear charts** (`<generator>_photo`). An image model (Qwen-Image-Edit-2511 with the Lightning LoRA, Apache-2.0) photographs a blank page with four magenta corner markers in a varied setting (paper, laptop, monitor, phone, projector, poster or whiteboard, with varied light, camera angle and look), guided by real openly licensed photos (`data/photo_refs/credits.json`). Code then puts the exact chart on that page: perspective from the markers, light from the blank page. The model never draws chart content: asked to photograph the charts directly, it changed bars, lines or labels in 20 of 20 pilot images. Every photo then passes a photo gate against its spec before it is kept: registration to the clean render, text identity (each label must match its own text better than any one-character change or other name), every mark within half the answer tolerance in the photo's own axis frame, series colours, and nothing added. Questions and answers are copied unchanged from the clean scene. Gate measured on procedural stand-ins: 70 of 72 correct photos pass; every moved mark, changed label, swapped legend and wrong scene is caught; 76 of 79 visible added labels are caught.

## Difficulty levels

| Level | `analog_gauge` | `gauge_panel` |
| --- | --- | --- |
| 0 | coarse scales, needle on a minor tick, no degradation | 1x3 panel, one shared range, flat, no glare |
| 1 | finer scales, needle on half-minor steps, blur 0.8, JPEG 70 | 1x3 or 2x2, one shared range, tilt up to 4%, up to 1 glare spot, light 0.8 to 1.0, noise, blur, JPEG 75 |
| 2 | 5 or 10 minor ticks per major, continuous needle, blur 1.6, JPEG 40 | 2x2 or 2x3, mixed ranges within one unit, tilt up to 8%, 1 or 2 glare spots, light 0.65 to 1.0, noise, blur, JPEG 55 |

Half of all panels at every level hide one needle under an out-of-service tag.

## How answers are made and validated

1. A scene spec is sampled from a seed (`sample_spec(seed, level)`).
2. The image is drawn from the spec. Nuisance settings (blur, JPEG, tilt, glare, light, noise, panel colour) are applied after drawing and never feed an answer program. A test confirms answers and question text are identical with nuisance switched off.
3. Answers come only from each family's `program(spec)`.
4. **Ambiguity guards at sampling:** values never sit within tolerance of a safe-band edge; the highest visible gauge beats the runner-up by more than one minor division; in-band and abstain answers are balanced 50/50.
5. **Gates on the final image** (a failed gate drops the task, it is never hand-fixed):
   - `needles_recovered`: each visible needle's angle is re-measured from pixels (rays cast from the dial centre, mapped through the panel's homography) and must match the spec within a quarter of a minor division. Measured error on level-2 panels: mean +0.00 deg, sd 0.14 deg, max 0.30 deg, against a tightest threshold of 0.675 deg.
   - `occluded_needle_hidden`: no needle-red pixels remain under the tag, so "cannot be determined" is really true.
   - `ticks_legible`: minor ticks at least 4 px apart after foreshortening.
   - `band_margin`, `compare_margin`, `labels_unique`.
6. **Negative tests** prove the gates catch a needle drawn at the wrong value and a tag that is missing.

Tolerance: half a minor division per reading; for `difference`, the sum of both gauges' tolerances; counts, tags and abstentions must be exact. Units must be stated.

## Released sets (this build)

| Folder | Generator | Level | Images | Tasks | Gate rejections |
| --- | --- | --- | --- | --- | --- |
| `data/l0`, `data/l1`, `data/l2` | `analog_gauge` | 0, 1, 2 | 200 each | 600 each | 0 |
| `data/panel_l0`, `data/panel_l1`, `data/panel_l2` | `gauge_panel` | 0, 1, 2 | 200 each | 1000 each | 0 |

Seeds 0 to 199 at each level. Rebuild any set exactly with, for example:

```bash
python -m vtf.harness.build --generator gauge_panel --n 200 --level 2 --seed 0 --out data/panel_l2
```

Each line of `tasks.jsonl` carries the question, answer, tolerance, answer type, generator name and version, seed, level, the full spec, and every gate result.

## Software

Python 3.11, Pillow 13.0.0, OpenCV 5.1.0, NumPy 2.4.6, pydantic 2.14.4. Renders are byte-identical for a given seed on the same library versions; other versions of Pillow or the JPEG library may change pixels slightly but never answers.

## Licences

- Images and tasks are fully synthetic and drawn by this code, except the photo versions of the charts: their surroundings are generated by Qwen-Image-Edit-2511 (Apache-2.0) with openly licensed reference photos (CC0, public domain, CC BY 2.0, CC BY-SA 2.0; authors and links in `data/photo_refs/credits.json`). The reference photos themselves are not part of any image.
- Text uses Aileron Regular, the font bundled with Pillow. Its author released it into the public domain (CC0).
- **Dataset licence: to be chosen by the dataset owner before release** (CC BY 4.0 agreed for the chart sets at the design checkpoint).

## Limitations

- **Synthetic look.** Flat 2D drawings with simulated tilt, glare and lighting. Scores here are an upper bound for real industrial photos (MeasureBench and InSituMeasure report much lower accuracy on real meters).
- **One gauge style.** One dial design, one needle colour and one tag style. Models may learn the style; the generator should add styles before being used for training.
- **Pressure gauges only.** No digital displays, level gauges, thermometers or multi-needle dials yet.
- **Exact-scale answers.** Tolerance is half a minor division, which matches a trained operator. It is stricter than some benchmarks and looser than others; report it next to every score.
- **No OCR gate yet.** Numeral and nameplate legibility is guaranteed by construction (font size, tick spacing) but not re-measured with OCR.
- **Small evaluation samples.** Model results in `data/*/report.md` come from 50 to 100 tasks per run and carry wide confidence intervals; read the intervals, not just the means.
- **Agent-harness evaluation.** Claude models were evaluated through the Claude Agent SDK, which opens images with a Read tool. Results measure Claude inside that harness, not the raw API.
