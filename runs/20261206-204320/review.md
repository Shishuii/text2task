# Adversarial review: med_dosing design v0.1.0

Severity: B = blocker, M = major, m = minor.

## Blockers

B1. Parallax gate is unreachable for the cup. G8 and the camera knob demand parallax < 0.2 minor. A 30 mL cup with a 1 mL minor has about 1 mm per division, and the cup is about 40 mm across. The centre meniscus sits D/2 behind the front-wall ticks, so the shift is about 20 mm x tan(elevation). 0.2 mm needs elevation under 0.6 degrees. "Elevation limited" cannot be sampled at 0.99. Fix: put the camera height on the surface plane (+/- 1 mm, from the spec), use a long lens (85 to 135 mm), print ticks on both walls, and drop the 1 mL cup scale to 2.5 mL minor if that still fails.

B2. G8 can pass a wrong photo. The object-index mask is the true geometry. It cannot see refraction, lens distortion or off-axis shift in the final pixels. "Contrast above a threshold" checks visibility, not position. Fix: find the visible edge in the photo, near the camera-projected spec position, and require it to match within 0.25 minor. Keep the mask only as a secondary check.

B3. Several answers are guessable without the image.
- minor_division is nearly constant per instrument and level. Dropper L0 always gives 0.25, cup L0 always 5 and cup L1 always 2.5. Cup L0 has major == minor (30/5/5), so there is no inference to make.
- Blind chance on read_dose is high at L0 with snapping. Cup L0 has 5 possible values (20%). Dropper L0 has 3 (33%).
- Dropper L0 has only 3 labelled values (0, 0.5, 1), so "4 labelled majors" for the MC options is impossible.
- Booleans and to_target leak if the target is sampled against capacity. Sample the target relative to the volume, not the capacity, so the target text carries no information.
- Fix: draw the capacity, major and minor tuples from a much wider family, for example syringes of 1, 2.5, 3, 5, 10 and 12 mL and minors such as 0.05, 0.1, 0.2, 0.25 and 0.5. Require major/minor >= 2. Add a blind-text baseline to the contract test and require it below 0.25 per family.

B4. Occluder and G2 conflict. G2 requires "tick count equals spec", but an occluder at p=0.5 hides ticks outside the protected band. G2 will fail about half the time, or it will be applied to a clipped region without saying so. Fix: run G2 only on ticks outside the spec-rasterised occluder mask. Separately, G5 must protect everything minor_division and unit inference need: the unit text, two adjacent labelled majors and every tick between them. Reject in sample_spec; do not rely on a gate fail.

B5. Contract mismatches and gaps.
- The answer types "multiple_choice" and "boolean" are not valid AnswerType values. Use "label" and "yes_no".
- Family has no per-spec availability. read_in_unit only exists with a secondary scale, so each family needs a gating rule or a sampler guarantee.
- Question templates are not specified at all. Without them, the edge convention and the unit are ambiguous.

## Majors

M1. Tolerance budget has no margin. G1 allows 0.25 minor, parallax 0.2, and the tolerance is 0.5. A perfect reader can sit at 0.45. At L1 the half-minor snap puts a "neighbouring half-tick" answer exactly on the 0.5 boundary, so float noise decides pass or fail. Fix: G1 <= 0.1 minor (2D) and <= 0.15 (3D); parallax <= 0.1; compare with an explicit epsilon; snap values to 0.25 minor.

M2. The MC margin is too thin. A gap of 1 minor between the nearest and second-nearest options means the true value is only 0.5 minor from the midpoint. A reading inside tolerance flips the letter. Require the gap >= 2 minor.

M3. read_in_unit is under-specified and inconsistent.
- spec.secondary_minor is never defined, and no tsp tick spacing is given per instrument. A 5 mL syringe holds only 1 tsp.
- Tolerance 0.5 * secondary_minor can be far looser than the mL tolerance for the same reading. Use 0.5 * minor_ml / UNIT_ML instead.
- The answer is always mL divided by 5 or 15, so the secondary scale is not needed. Either accept that (then call it arithmetic) or make the secondary scale the only one printed for some items.
- "Opposite side of the barrel" and "other face of the cup" put the scale behind the vessel, mirrored when seen through it. Print both scales on the front face.

M4. Wrong-edge offset is not physical, and G3 will fail at L2.
- Offsets of 1 to 2 minor mean a 45 px meniscus in a 40 px dropper tube at L2 (1 mL, 0.05 mL minor). A real meniscus rise depends on bore and wetting, not on the minor.
- The syringe stopper thickness is also scaled with the minor.
- Blender cannot hit an offset within 0.3 minor through refraction.
- Fix: derive the offset from the geometry (bore, contact angle, fixed stopper thickness in mm) and store it in the spec. Make G3 an L0/L1 check only, or give it a looser L2 bound that is written down. Do not move it silently.

M5. Opaque liquids make "meniscus bottom" unobservable. A pink or red opaque suspension seen side-on shows only the wall-contact rim, which is the wrong edge. Clear-yellow in a clear tube has almost no edge contrast. Fix: use translucent liquids with absorption and a dark meniscus band, and state the reading convention in the prompt. Restrict the colours or add a minimum edge contrast to G1.

M6. mg-equivalent scales are missing, although the brief names them. Add a family such as read_mg. It needs the concentration printed as a semantic item (not the L1/L2 label_text nuisance) and the answer is mL times mg/mL. Keep the nuisance label strengths distinct and never used by any question.

M7. Rotation is partly non-physical and changes the evidence.
- Define rotation as camera roll, or the cup and dropper liquid surface will tilt against gravity.
- A fixed 800x800 canvas shrinks the instrument as rotation grows (800 cos15 + 384 sin15 is about 872). Minor spacing then depends on a nuisance, and so does G4. Use a fixed canvas of at least the diagonal, so the scale does not depend on the angle.
- At +/-90 the numbers are sideways. Check legibility, and compute G7's reference with the same rotation.
- The canvas size also leaks the level.

M8. The nuisance test is vacuous. If answers are pure functions of the spec fields, "answers unchanged" always passes. Add an evidence-invariance test: after each nuisance resample, G1 and G2 must still pass and the recovered reading must stay within 0.1 minor. Also add a post-degrade minor-tick contrast gate, because blur 0.9, jpeg 60 and noise at 4 px spacing can erase the evidence while G4 still passes.

M9. The pass rate of 0.99 is a joint requirement over G1 to G8. At 0.997 each, 8 gates give about 0.976. Make the thresholds pixel-based with a floor (for example max(0.15 * minor_px, 0.75 px)) for G2, and budget each gate. Move deterministic rules (G5, G9) into sample_spec rejection so they cannot fail in the test.

M10. Sampling is too thin to support per-cell claims. The full set of 600 is about 67 per instrument and level, and about 11 per family. The pilot of 50 is about 5 per cell. State the unit of analysis (images or questions per image) and report only at the instrument or family level.

## Minors

m1. Levels bundle semantic difficulty with nuisance (blur, jpeg and noise rise with level, as in cylinder). Add an explicit ablation split: sample nuisance independently on a few L1 items.

m2. Define the syringe convention. A conical or two-ring stopper has more than one "front edge"; name it (the ring nearest the nozzle) and state it in the prompt. Offsets that push the rear edge beyond the last tick (0.95 * capacity + 2 minor at a 1 mL syringe) need the scale to extend.

m3. The minor_division prompt must say "on the mL scale", or the secondary scale becomes an ambiguous answer.

m4. The cup frustum is fine for interpolation (negligible nonlinearity within 1 to 2.5 mL). The inverse must include the floor thickness and wall slope. G4 must use the minimum local spacing at the top of the cup, not the average. Cup L2 is 30 ticks in about 400 px, so the top spacing may be about 5 px.

m5. Licence:
- HDRIs and any mesh or texture must be CC0, with the source and licence recorded in a credits file. State that all geometry is procedural.
- The label name generator needs a blocklist check against real brands. "120 mg/5 mL" is a real paracetamol strength; use clearly fictional strengths.
- The novelty claims for the linear-scale lab work ("classical pipeline checked against human reads") have no verbatim quote. The MeasureBench entries should use the page quote already saved for the cylinder card ("reading the wrong edge of the meniscus"), which also shows that edge choice is not new. The quotes must live in docs/sources for tests/test_prior_work_quotes.py, not only in runs/.../sources.

m6. Dose safety: add a visible "not for dosing" line in the dataset card, not only in the design.
