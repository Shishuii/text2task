"""Scene list for the narrated demo video (demo/build_video.py renders it).

Each scene has:
  id         unique name; also the folder name under demo/build/
  enabled    False keeps a slot in the story without rendering it
  kind       "ui"       drive the dashboard with Playwright (real clicks and scrolls)
             "card"     a PIL title card (white, accent #1B6EB5)
             "terminal" replay of the orchestrator logs in runs/20261206-103925 (HTML page)
             "zoom"     slow zoom over a still image (diagrams)
             "html"     a generated HTML panel (panel_html in build_video.py); {"show": n} reveals
                        step n, {"anim": True, "n": 30} plays the panel's anim(t) (the typed prompt)
  say        narration, one sentence per item. Text in {braces} is filled from facts() in
             build_video.py, which reads every number from files in the repo; nothing is typed in.
  do         capture actions. {"mark": k} means: the actions after it start when sentence k is
             spoken. Between marks, motion frames (scrolls, cursor moves) play at 15 fps and the
             remaining time is shared by "hold" frames in proportion to their weight.

Action reference (ui scenes):
  {"goto": "?page=Home"}                       open a dashboard URL and wait for Streamlit
  {"click": "Research"}                        click a button by its exact visible name
  {"click_text": "Ideas and quotes"}           click the first element showing this text
  {"scroll": 600} / {"scroll_to": "Gates every image must pass"} / {"scroll_top": True}
  {"select": "Instrument panel, level 2", "pick": "3 model runs"}     type into the first selectbox and pick a match
  {"hold": 1.0}                                keep the current frame (weight)
  {"hide_errors": True/False}                  hide Streamlit exception boxes (see README)
"""
from __future__ import annotations

from pathlib import Path

CHARTS = "?page=Projects&project=charts&stage="
# The Scores stage also has a "No image" (blind) column; it is not part of this story, so the capture
# clips that column and its explanation off the page before the first frame.
HIDE_NO_IMAGE = """() => {
  document.querySelectorAll('p.lede').forEach(p => { if (/No image/.test(p.textContent)) p.style.display = 'none'; });
  const d = document.querySelector('[data-testid="stDataFrame"]'); if (!d) return;
  // the grid is drawn on a canvas; "No image" is its last column, 21.8 % of the table width
  // (measured on a 1920 px wide capture), so clip that strip off the right edge
  const r = d.getBoundingClientRect();
  d.style.clipPath = `inset(0 ${Math.ceil(r.width * 0.218)}px 0 0)`; }"""

# Optional scene before the close: pilot images from a new generator. It is rendered only when
# demo/assets/new_domains.json exists (see README: "Adding pilot images from a new domain").
NEW_DOMAINS = Path(__file__).resolve().parent / "assets/new_domains.json"
METERS = "?page=Projects&project=meters&stage=Inspect"
GAUGES = "?page=Projects&project=gauges&stage=Inspect"

SCENES: list[dict] = [
    # 1. the problem
    {"id": "problem", "kind": "html", "panel": "problem",
     "say": ["Strong vision language models still misread simple instruments.",
             "Asked to read this electricity meter, Qwen3-VL 30B said {fail_said}.",
             "The right answer is {fail_truth}.",
             "And labelled data you can trust is slow and costly to make by hand."],
     "do": [{"show": 0}, {"hold": 1}, {"mark": 1}, {"show": 1}, {"hold": 1}, {"mark": 2}, {"show": 2},
            {"hold": 1}, {"mark": 3}, {"show": 3}, {"hold": 1}]},

    # 2. use case 1: instruments
    {"id": "instruments", "kind": "html", "panel": "instruments_gallery",
     "say": ["Text 2 Task fixes that. You describe a task in one sentence, and it builds images, questions and answers that are computed and checked, with no hand labels.",
             "Use case one is reading instruments: clocks, instrument panels, electricity meters, measuring cylinders and thermometers, at three difficulty levels.",
             "And photoreal 3D gauges, rendered in Blender."],
     "do": [{"show": 0}, {"hold": 0.6}, {"show": 1}, {"hold": 1}, {"mark": 2}, {"show": 2}, {"hold": 1}]},

    {"id": "inspect_clock", "kind": "ui",
     "say": ["Every image comes with questions and answers.",
             "This question asks for the time.",
             "The answer is computed from the same spec that drew the clock, with a tolerance in minutes.",
             "Then the image itself is measured again.",
             "Both hands sit where the spec put them, so the verification receipt passes."],
     "do": [{"goto": METERS}, {"hold": 1}, {"mark": 1}, {"move": [1180, 470]}, {"hold": 1},
            {"mark": 2}, {"move": [1500, 520]}, {"hold": 1},
            {"mark": 3}, {"scroll_to": "Verification receipt", "above": 120}, {"hold": 1},
            {"mark": 4}, {"move": [1200, 560]}, {"hold": 1}]},

    {"id": "inspect_meter", "kind": "ui",
     "say": ["On an electricity meter, the model must read every dial, one digit each.",
             "The answer is exact, in kWh.",
             "Every dial pointer is measured again before the image is kept."],
     "do": [{"goto": METERS}, {"click": "Dial electricity meter"}, {"hold": 1},
            {"mark": 1}, {"move": [1500, 520]}, {"hold": 1},
            {"mark": 2}, {"scroll_to": "Verification receipt", "above": 120}, {"hold": 1}]},

    {"id": "inspect_gauge3d", "kind": "ui",
     "say": ["For the photoreal gauge, the answer carries a tolerance.",
             "The needle is checked against the renderer's own object mask, and the photo must show it clearly.",
             "Lighting, camera angle and finish change from image to image, and none of them can change the answer."],
     "do": [{"goto": GAUGES}, {"click": "Photoreal gauge (3D)"}, {"hold": 1},
            {"mark": 1}, {"scroll_to": "Verification receipt", "above": 120}, {"hold": 1},
            {"mark": 2}, {"scroll_top": True}, {"click": "Next"}, {"hold": 1}]},

    {"id": "instruments_score", "kind": "html", "panel": "instruments_score",
     "say": ["So how does a strong open model do on these?",
             "Qwen3-VL 30B gets {t_dial_meter} on electricity meters, and {t_measuring_cylinder} on measuring cylinders.",
             "Across all meters, it is right only {m_big} of the time, while clean charts are mostly fine."],
     "do": [{"show": 0}, {"hold": 0.5}, {"show": 1}, {"hold": 1}, {"mark": 2}, {"show": 2}, {"hold": 1}]},

    # 3. use case 2: charts, clean and photo
    {"id": "charts", "kind": "ui",
     "say": ["Use case two is charts.",
             "Here is a clean bar chart with its questions: read a value, compare two bars, find the largest, spot a trend, and do some arithmetic.",
             "Now the same chart as a photo.",
             "An image model photographs only a blank page, and the exact chart is placed on it, so no model can change a value.",
             "Then every photo is checked against its spec: the page lines up, the text is unchanged, every mark is in place, and nothing was added.",
             "Line charts and scatter plots work the same way."],
     "do": [{"goto": CHARTS + "Build"}, {"click": "Inspect"}, {"click": "Clean render"}, {"warm": True}, {"hold": 0.5},
            {"mark": 1}, {"move": [1430, 560]}, {"hold": 1}, {"scroll": 300}, {"hold": 1},
            {"mark": 2}, {"scroll_top": True}, {"click": "Photo"}, {"warm": True}, {"hold": 1},
            {"mark": 3}, {"scroll_to": "How this photo was made"}, {"hold": 1},
            {"mark": 4}, {"scroll_to": "Verification receipt"}, {"hold": 1}, {"scroll": 420}, {"hold": 1},
            {"mark": 5}, {"hold": 0.6}]},

    {"id": "charts_score", "kind": "html", "panel": "charts_score",
     "say": ["Same questions, harder pictures.",
             "On {pair_n} matched questions, Qwen3-VL 30B gets {clean_pct} on the clean charts,",
             "but only {photo_pct} on the photos."],
     "do": [{"show": 0}, {"hold": 1}, {"mark": 1}, {"show": 1}, {"hold": 1}, {"mark": 2}, {"show": 2}, {"hold": 1}]},

    # 4. what is new, and how easy it is
    {"id": "one_line", "kind": "html", "panel": "one_line",
     "say": ["What is new is how little you have to type.",
             "One sentence is the whole request.",
             "No long prompt, and no labelling team."],
     "do": [{"show": 0}, {"anim": True, "n": 40}, {"hold": 1}, {"mark": 1}, {"show": 1}, {"hold": 1}]},

    {"id": "flow", "kind": "zoom",
     "say": ["Claude agents take it from there.",
             "They research prior work and save quotes, design the questions and the image checks, and build the generator with its tests.",
             "A critic agent reviews the design before you see it.",
             "You approve three times: the brief, the design, and the pilot.",
             "Then our GPU server builds, verifies and scores the full set."],
     "do": [{"mark": 0, "image": "deck/assets/diagram_flow.png",
             "path": [[1.0, 0.5, 0.5], [1.55, 0.3, 0.55], [1.55, 0.55, 0.55], [1.0, 0.5, 0.5],
                      [1.0, 0.5, 0.5], [1.4, 0.75, 0.5]]}]},

    {"id": "verify", "kind": "html", "panel": "verify",
     "say": ["Two rules keep the data honest.",
             "Every answer is computed from the spec, never typed.",
             "Every image is measured again, and must match its spec.",
             "If a check fails, the image is dropped, never patched.",
             "And every generator passes contract tests: the same seed gives the same image, and blur or lighting never change an answer."],
     "do": [{"show": 0}, {"hold": 1}, {"mark": 1}, {"show": 1}, {"hold": 1}, {"mark": 2}, {"show": 2}, {"hold": 1},
            {"mark": 3}, {"show": 3}, {"hold": 1}]},

    {"id": "finetune", "kind": "html", "panel": "finetune",
     "say": ["Does the data actually help? We fine-tuned a small 2B model on it.",
             "On {ft_test_q} test questions, it went from {ft_before} to {ft_after}, well above the 30B at {ft_big}.",
             "The test images come from the same generators, so most of that gain is in distribution.",
             "But 3D gauges were never in training, and the 2B still rose from {g3_before} to {g3_after}.",
             "Training took {ft_minutes} minutes on one H100."],
     "do": [{"show": 1}, {"hold": 1}, {"mark": 1}, {"show": 2}, {"hold": 1}, {"mark": 2}, {"show": 3}, {"hold": 1},
            {"mark": 3}, {"show": 4}, {"hold": 1}]},

    # optional: pilot images from a new domain (renders only when demo/assets/new_domains.json exists)
    {"id": "new_domains", "kind": "html", "panel": "new_domains", "enabled": NEW_DOMAINS.exists(),
     "say": ["This matters beyond benchmarks.",
             "Reading a syringe, a dosing cup or a dropper is hard for older people, and for people with low vision or shaky hands.",
             "From one short request, Text 2 Task built a new medicine dosing set: oral syringes, dosing cups and droppers, each with questions and computed doses.",
             "A model that reads these reliably could check a dose and say it aloud. This is a measurement benchmark, not medical advice."],
     "do": [{"show": 0}, {"hold": 0.6}, {"mark": 1}, {"show": 1}, {"hold": 1}, {"mark": 2}, {"hold": 1}, {"mark": 3}, {"hold": 1}]},

    # 5. close
    {"id": "close", "kind": "card",
     "card": {"title": "Text 2 Task",
              "sub": "Verified visual data for any domain",
              "tag": "Every answer is computed, never typed.",
              "lines": ["One sentence in, a verified benchmark out.",
                        "Next: 3D documents, being built now."]},
     "say": ["Text 2 Task. Verified visual data for any domain.",
             "One sentence in. Images, questions and verified answers out, for any domain you can render.",
             "Next, 3D documents are being built now."],
     "do": [{"show": 0}, {"hold": 1}, {"mark": 1}, {"show": 1}, {"hold": 1}, {"mark": 2}, {"show": 2},
            {"hold": 1.2}]},
]

# Spoken forms for TTS only; subtitles keep the written form.
SAY_AS = {
    "Qwen3-VL": "Qwen 3 V L", "vLLM": "V L L M", "JPEG": "jay peg", "H100": "H 100",
    "ChartQA": "Chart Q A", "PlotQA": "Plot Q A", "FigureQA": "Figure Q A", "DVQA": "D V Q A",
    "CharXiv": "Char Kive", "Text 2 Task": "Text to Task", "SROIE": "S R O I E",
    "DocVQA": "Doc V Q A", "Sim2Real": "Sim to Real", "kWh": "kilowatt hours", "2B": "2 B", "30B": "30 B", "OpenShift": "Open Shift",
}
