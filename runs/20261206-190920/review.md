# Review of doc_3d design (revision 1)

1. **Blocker, framing is geometrically impossible.** An A4 portrait page (1:1.414) at 70 to 85 % of a 1600x1200 landscape frame is about 1765 px tall, so `page_corners_in_frame` fails every L0 scene. A page that fits fills only about 53 % of the width. That is about 3.8 px/mm, so 10 pt text (cap height 2.5 mm) is about 9.5 px before foreshortening. `min_text_height` then fails at L1 and L2. Receipts (80 mm strips up to 200+ mm long) are worse. Fix: render portrait (1200x1600) or larger (2400x1800), size the camera from the page bounding box per doc type, and set a minimum body font of 11 pt. Compute the minimum px/mm for every level in `layout` before building.

2. **Blocker, one failing box drops the whole scene, and the queried set is nearly the whole page.** It includes every row name cell (for row_count), all options of every queried group, Total, and the header. At L2 (12 rows, dim light, glossy paper, props, folds, a steep camera) the per-scene pass rate is a product of many gates. 0.99 is not plausible, and the "fold_clear 0 %" rule leaves folds only in the gaps between rows. Fix: do a cheap geometry-only pre-render (Workbench or 1-sample Eevee, UV pass only) inside `sample_spec`. Seed the retry loop from the scene seed and cap it at k attempts. Place the camera, folds, props and lamp using the predicted visibility. Cache one expensive Cycles render per spec hash so the 8 families do not re-render.

3. **Blocker, `crop_identity` is not workable as written.** (a) A one-character mutation of a 25-character item name changes a few percent of pixels. At 9 px cap height with blur 1.2 and JPEG q60, the NCC gap to delta will almost never appear. (b) tau and delta are fitted on the same 50-scene pilot whose yield they decide. That is circular, and it is a loosening risk the hard rules forbid. (c) "Normalise brightness" per box cannot absorb a shadow edge crossing the box. (d) The clean render needs the photo's blur/PSF matched, but "rendered the same way" is undefined. Fix: apply mutations only to the answer-bearing token (digits, ID, tick glyph). Use confusable swaps (1/7, 3/8, 0/6, O/0) and, for checkboxes, a tick toggle. Fit a local affine map (a*clean+b per tile) before the NCC. Set tau and delta on a separate 50-scene calibration set and record the pilot only as a check.

4. **Major, checkbox questions are ambiguous.** `checkbox_state` asks "Is the box for '{option}' ticked?" without the group. "Yes" or "No" (Approved) can collide with other groups, and "Standard" with Priority and Delivery. Fix: ask "Under '{group}', is '{option}' ticked?" and enforce option labels unique per document. The label must sit closer to its own box than to the neighbouring one at every level. The invoice group has 4 fixed options, which contradicts `n_checkbox_options` [2,3] at L0, so define sampling of a subset. Render one tick style per scene (x or check, never fill or scribble). A "[x]" and "[ ]" differ by one glyph, which at 9 px is the weakest point, so require 12 px or more on tick glyphs.

5. **Major, subset_sum leaks the printed subtotal.** With n_rows = 3 (L0 range [3,5]) and 3 named items, the answer equals the printed Subtotal. With tax = 0, Total also equals it. Fix: k <= n_rows - 1, reject answers equal to Subtotal or Total, and ensure tax > 0. Define the tax rounding rule (round half up to cents on the subtotal).

6. **Major, row_count is not verifiable by the layout.** Long names can wrap into two lines and read as two rows. Blank or ruled filler rows (forms) would confuse the count. Quantity totals also compete with row counts. Fix: forbid wrapping (cap name length by the widest font, Liberation Mono), forbid empty rows, and ask "How many rows are in the item table, not counting the header and totals?". Define the unit string for number_unit (for example "rows").

7. **Major, text and number formats.**
   - The question template says "invoice number" for receipts and forms. Use the printed label per doc type.
   - On an invoice, vendor and bill-to are both company names. Label them "From" and "Bill to" and ask for "the company issuing the invoice".
   - IDs with O/0 and I/l/1 make label match unfair, so restrict the ID charset to unambiguous characters.
   - Currency has no declared format: symbol, thousands separator and locale. Fix one format ($1,234.50), state it in the question, and check that the number_unit scorer parses "$", "," and "1234.5". Verify the label normaliser too. Both are listed as open questions but must be resolved before the pilot.
   - Table headers must match the question words exactly ("Unit price", not "Price", and "Amount"). Receipt abbreviations would break this.

8. **Major, visibility and contrast gates pass bad boxes.** The 98 % area rule over the box lets a half-hidden last digit through, since most texels are whitespace. Require 100 % of ink texels (clean-render dark pixels dilated by 1 px). `contrast_and_glare` uses p95 minus p5 over the box, so a box half in hard shadow or half under a specular wash passes. Compute it per character cell on ink and paper means. Aim the lamp so the mirror reflection misses the page (known from the camera and the normals), rather than dropping glossy scenes.

9. **Major, UV AOV fidelity.** Anti-aliasing blends UVs across edges and folds, and OIDN must not touch the AOV. Render the AOV separately with filter width 0 and no denoise, as float EXR, and treat pixels near a UV discontinuity as unknown. Props must be in the same render so they occlude the UV pass.

10. **Major, determinism and cost.** Cycles plus OIDN is not bit-identical across CPU types (AVX2 vs AVX512) or thread counts. Define determinism as spec JSON and answers equal, and image hash equal on one worker with threads=1. Budget: about 60 s per frame at 1000 scenes is 17 CPU-hours before rejections and the AOV pass. Add a retry count to the cost estimate.

11. **Major, balance is distorted after the drop.** Scenes with many rows, folds or a far-side ticked option fail more often. The post-drop row_count, option position and yes/no distributions skew. Report balance after the gates, and sample by stratum with quotas.

12. **Minor, duplicate-looking items.** Unique names are not enough: "Steel bolt M6" and "Steel bolt M8" read as duplicates after blur. Require edit distance of at least 4 between names, and distinct amounts across rows. Quantities of 1 to 9 are guessable (about 15 %), so use 1 to 40 for lookup.

13. **Minor, font nuisance changes layout.** Liberation Mono is wider, so the "fits with 2 px padding" check can drop scenes by font. Size boxes for the widest font, and draw content from the semantic RNG stream only, so the font cannot alter the content.

14. **Major, licence and prior art.**
    - Add "Doc3D"/DewarpNet and DocUNet as prior art (UV-mapped warped documents). The name `doc_3d` collides with that dataset, so rename it or distinguish it in the card. Save quotes with fetch_source.
    - The "Apache-2.0" claim needs a saved verbatim quote.
    - Copy the sources to docs/sources/, since tests/test_prior_work_quotes.py reads that folder, not the run folder.
    - Save the DejaVu (Bitstream Vera) and Liberation (SIL OFL 1.1) licence texts in credits.json.
    - Check the syllable vendor names against a small blocklist of real companies.

15. **Minor, missing negative tests.** Add partial shadow over a box, glare over a total, blur beyond the limit, and a tick toggled in the texture. Each should fail its gate.
