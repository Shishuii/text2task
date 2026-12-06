# Visual Task Factory

Synthetic visual QA tasks with verifiable answers, built by agents. Read BUILD_GUIDE.md for the plan.

## Hard rules
- Never write a reference answer by hand or ask a model for one. Answers come only from Family.program(spec).
- Every generator implements src/vtf/core/contract.py and must pass a contract test file modelled on
  tests/test_gauge_contract.py (determinism, domain-check pass rate >= 0.99, nuisance invariance,
  answer balance, a negative test proving the domain check catches a wrong image) before it is registered.
- Failed gates drop the task. Never loosen a gate threshold to make tests pass without writing down why.
- Nuisance parameters (blur, jpeg, lighting, style) must never change an answer.
- Claims about prior work need a verbatim quote from a source saved with fetch_source.
- No em-dashes in any prose, docs or reports.

## Commands
uv is not installed on this machine; the environment is .venv (pip). Use `.venv/bin/python` where
the guide says `uv run python`.
- uv run pytest -q
- uv run python -m vtf.harness.build --n 50 --level 1 --out data/pilot
- uv run python -m vtf.harness.build --generator gauge_panel --n 200 --level 2 --out data/panel_l2
- uv run python -m vtf.harness.evaluate --data data/pilot --client claude_sdk --model sonnet --limit 30 --concurrency 6
- uv run python -m vtf.harness.report --data data/panel_l2
- uv run python -m vtf.harness.audit export --data data/panel_l1 data/panel_l2 --n 150 --out data/audit
- uv run python -m vtf.agents.orchestrator "<request>"
- uv run python -m vtf.generators.library list | describe <name> | new <name> | verify | build-all
- deploy/worker/pipeline_meters.sh: server build + calibration for the meter generators
- uv run python -m vtf.harness.calibrate --generator <name> --client openai --model <served model>
- .venv/bin/streamlit run ui/app.py   (dashboard; writes only to data/ui_runs and data/reviews). ui/projects.py is
  the Projects page (one folder per benchmark: brief, research, design, build, inspect, scores); ui/theme.py the look;
  ui/common.py the data helpers. Projects are listed in projects.PROJECTS.
- deck/rebuild.sh: submission deck (deck/prep.py gathers images and numbers, deck/build_deck.js writes
  deck/Text_2_Task_submission.pptx in the organiser's template frame, previews in deck/render)

## Generators (library: src/vtf/generators/library.py; each class has a `meta` card)
- analog_gauge: one dial (src/vtf/generators/gauge). Its render output is frozen; data/l0-l2 depend on it.
- gauge_panel: 3 to 6 dials with nameplates, occlusion and nuisance (src/vtf/generators/panel).
  Needles are drawn 4x supersampled; the pivot offset (ss-1)/2 matters for the needle gate.
- log_bar_chart: bar charts on a log10 axis (src/vtf/generators/logbar). Tolerances are in dex.
- gauge_3d: photoreal Blender render of one gauge (src/vtf/generators/gauge3d). Needs BLENDER; only
  the cluster worker has it. Needle gate = renderer object mask (geometry) + photo contrast (visibility).
- analog_clock, dial_meter, thermometer, measuring_cylinder: meter-reading generators
  (src/vtf/generators/{clock,dialmeter,thermometer,cylinder}); shared helpers in
  generators/common.py. Designs come from MeasureBench, It's About Time, ClockQA and UFPR-ADMR;
  MeasureBench's code has no licence, so none of it is copied. Each card's `prior_work` quotes are
  checked against docs/sources/ by tests/test_prior_work_quotes.py.
- Gate rule: compare the measured image with the SPEC (s.*), never with values the render echoes
  back in aux; aux may only carry fixed geometry. Supersampled drawings put the centre at
  x*ss + (ss-1)/2.
- Clock answers use answer_type "time" ("H:MM", tolerance in minutes, 12-hour wrap).
- chart_bar, chart_line, chart_scatter: linear-axis charts (src/vtf/generators/linchart), built by
  the orchestrator run runs/20261206-103925. Their contract test takes about 10 minutes.
- chart_grouped_bar, chart_stacked_bar, chart_pie: the second wave of that design, built directly
  without the orchestrator's Claude review (src/vtf/generators/linchart/wave2.py; shared geometry and
  pie gates in linchart/core.py). Departures from design.json are written in the wave2 docstring
  (grouped level 2 uses 5 to 8 categories, pies have at most 6 slices). Old chart renders must stay
  byte-identical when core.py changes.

## Photoreal charts (src/vtf/photoreal)
- Never let an image model draw the chart: asked to photograph charts directly, Qwen-Image-Edit
  redrew content in 20 of 20 pilot images. It photographs a BLANK page with magenta corner
  markers (scenes.py, deploy/imagegen job, GPU shared with vLLM: scale vLLM to 0 and back);
  composite.py puts the exact chart on the page; gate.py checks every photo against its spec
  (registration, text identity, marks within t/2, series colours, nothing added). Answers are
  copied from the clean rows, never recomputed from the photo.
- Reference photos: data/photo_refs (Openverse, CC0/PDM/CC BY/CC BY-SA, credits.json). Wikimedia
  Commons blocks the Python client without contact details; do not send the user's.
- deploy/worker/pipeline_photoreal.sh: composite, gate, write /data/library/<gen>_photo, score.

## Cluster (OpenShift, namespace vtf-models; KUBECONFIG=$PWD/.kube/config, never ~/.kube/config)
- vllm: Qwen/Qwen3-VL-30B-A3B-Instruct-FP8 on the H100, internal Service only (deploy/vllm).
- vtf-worker: Python + Blender 4.2 image; code synced to /data/vtf by deploy/worker/sync.sh (never
  copies .kube, server_details.txt, .env or data). deploy/worker/pipeline.sh builds, calibrates,
  evaluates; logs in /data/logs, datasets in /data/library.
- The pod warangal-ml/gpu was deleted to free the GPU (user approved); its spec is in deploy/backup
  and its PVC `work` was kept.
