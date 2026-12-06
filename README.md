# Text 2 Task

Verified visual question answering data for any domain, from one sentence. You describe a visual
task in plain words; a team of agents researches prior work, designs a generator, writes it and
tests it. Code then draws every image from a spec, computes every answer from that same spec, and
measures every image again before it is kept. No answer is typed by a person or written by a
model. The first use cases are reading instruments (meters, gauges, dosing tools) and reading
charts, clean and photographed.

Team: txt2task.

## Demo video and deck

| What | Download |
|---|---|
| Prototype brief and tech stack | [deliverables/PROTOTYPE_BRIEF.md](deliverables/PROTOTYPE_BRIEF.md) |
| Demo video (4:57, 1080p, narrated) | [Text_2_Task_demo.mp4](https://github.com/Shishuii/text2task/releases/download/v1.0/Text_2_Task_demo.mp4) |
| Subtitles | [demo/narration.srt](demo/narration.srt) |
| Deck, PowerPoint | [Text_2_Task_submission.pptx](https://github.com/Shishuii/text2task/releases/download/v1.0/Text_2_Task_submission.pptx) |
| Deck, OpenDocument (LibreOffice, Google Slides) | [Text_2_Task_submission.odp](https://github.com/Shishuii/text2task/releases/download/v1.0/Text_2_Task_submission.odp) |
| Deck, PDF | [Text_2_Task_submission.pdf](https://github.com/Shishuii/text2task/releases/download/v1.0/Text_2_Task_submission.pdf) |

The same files are in [`deliverables/`](deliverables/) and on the
[v1.0 release page](https://github.com/Shishuii/text2task/releases/tag/v1.0).

![Text 2 Task flow](deck/assets/diagram_flow.png)

## Key results

Small model fine-tune: Qwen3-VL-2B, one epoch on 111,473 questions over 27,101 images,
69 minutes on one H100. Tested on 42 test sets (10,800 questions, seeds never used in
training); every model answered the same questions.

| Group | Qwen3-VL-2B before | Qwen3-VL-2B fine-tuned | Qwen3-VL 30B |
|---|---|---|---|
| Meters | 25% | 93% | 42% |
| Charts | 60% | 92% | 82% |
| Chart photos | 48% | 85% | 65% |
| 3D gauges (not in training) | 31% | 86% | 37% |
| **All 42 sets** | **40%** | **91%** | **58%** |

- The fine-tuned 2B model goes from 40% to 91% and beats the 30B model (58%) on every group.
- Photoreal 3D gauges were never in training, yet improve from 31% to 86%: the skill transfers.
- Most of the gain is in distribution (same generators, new seeds); see `results/finetune.json`.
- Photos make charts harder: Qwen3-VL 30B scores 90% on clean charts and 65% on photos of the same charts (5,400 matched questions).

## Generators

| Name | Domain | Levels | Status |
|---|---|---|---|
| `analog_gauge` | Single analog gauge | 0 to 2 | verified, 2D |
| `gauge_panel` | Instrument panels, 3 to 6 dials with nameplates and occlusion | 0 to 2 | verified, 2D |
| `gauge_3d` | Photoreal pressure gauge rendered in Blender 4.2 | 0 to 2 | verified, 3D (Blender) |
| `analog_clock` | Analog clocks | 0 to 2 | verified, 2D |
| `dial_meter` | Electricity meter dials | 0 to 2 | verified, 2D |
| `thermometer` | Thermometers (C and F) | 0 to 2 | verified, 2D |
| `measuring_cylinder` | Measuring cylinders, meniscus reading | 0 to 2 | verified, 2D |
| `med_dosing` | Oral syringes, dosing cups, droppers | 0 to 2 | verified, 2D |
| `log_bar_chart` | Bar charts on a log10 axis | 0 to 2 | verified, 2D |
| `chart_bar` | Bar charts | 0 to 2 | verified, 2D, plus photo versions |
| `chart_line` | Multi-series line charts | 0 to 2 | verified, 2D, plus photo versions |
| `chart_scatter` | Grouped scatter plots | 0 to 2 | verified, 2D, plus photo versions |
| `chart_grouped_bar` | Grouped bar charts | 0 to 2 | verified, 2D |
| `chart_stacked_bar` | Stacked bar charts | 0 to 2 | verified, 2D |
| `chart_pie` | Pie charts | 0 to 2 | verified, 2D |
| `doc_3d` | Invoices, receipts and forms on a desk, rendered in Blender | 0 to 2 | DRAFT: not registered (level 2 gate pass rate below 0.99) |

Every registered generator implements `src/vtf/core/contract.py` and passes a contract test
(determinism, gate pass rate at least 0.99, nuisance invariance, answer balance, and a negative
test proving the gates reject a wrong image). Sample images and their tasks are in `samples/`.

## Architecture

![Architecture](deck/assets/diagram_architecture.png)

The orchestrator (`src/vtf/agents/orchestrator.py`) runs six agents, one per stage:

| Stage | Agent | Output |
|---|---|---|
| Intake | intake | `brief.json` from your one-sentence request |
| Research | scout and readers | cited source cards; every quote is checked word for word against the saved source |
| Design | designer and critic | `design.md` and `design.json`, reviewed adversarially |
| Build | builder | the generator and its contract test, registered only when tests pass |
| Verify | code only | a 200-scene pilot built and gated by code |

A person approves three checkpoints: the brief, the design and the pilot.

## Downloads: all generated data

Everything generated during the project is attached to the
[v1.0 release](https://github.com/Shishuii/text2task/releases/tag/v1.0) as plain tar archives
(too large for git). Extract them in the repo root; they unpack into `data/` and `runs/`, where
the dashboard and the scripts expect them. `SHA256SUMS.txt` lists their checksums.

| Archive | Size | Contents |
|---|---|---|
| `text2task_data_library.tar` | 0.4 GB | `data/library/<generator>/l0..l2`: every registered 2D generator, 200 scenes per level, with tasks, check receipts, contact sheets, 30B results and calibration |
| `text2task_data_library_photo.tar` | 1.2 GB | `data/library/chart_{bar,line,scatter}_photo`: the photoreal chart sets, gated photos, tasks and 30B results |
| `text2task_data_other.tar` | 0.75 GB | the rest of `data/`: first gauge sets (`l0`..`l2`, `panel_l0`..`panel_l2`), server samples (including `gauge_3d`), fine-tune results (`finetune/`), audit export, photoreal pilot and the generated blank-page scenes |
| `text2task_runs.tar` | 0.09 GB | `runs/`: every orchestrator run (brief, research cards and sources, design, review, pilots including the medicine dosing pilot) |

```bash
base=https://github.com/Shishuii/text2task/releases/download/v1.0
for f in text2task_data_library text2task_data_library_photo text2task_data_other text2task_runs; do
  curl -L -O "$base/$f.tar" && tar xf "$f.tar" && rm "$f.tar"
done
```

Not included: the agent session logs (`runs/*/*.log`, they hold local paths of the build
machine), the Openverse reference photos (third-party images; their credits are in
`docs/photo_refs_credits.json` and `scripts/fetch_photo_refs.py` downloads them again), the
fine-tuned model weights, and the video build cache (`demo/build`, rebuilt by `build_video.py`).

## Setting up the pipeline

The pipeline has two halves. Everything that defines tasks (generators, gates, contract tests,
the agents, the dashboard) runs on a laptop. Heavy work (bulk builds, Blender renders, model
scoring, photo generation, fine-tuning) runs on a Kubernetes or OpenShift cluster with one GPU.
You can stop after step 4 and still build and inspect every 2D dataset locally.

### 1. Install (local)

Python 3.11, git, and optionally Blender 4.2 (for `gauge_3d` and `doc_3d`).

```bash
git clone https://github.com/Shishuii/text2task.git && cd text2task
python3.11 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt && pip install -e .
python -m pytest -q tests/test_gauge_contract.py      # one contract test, about 15 s
export BLENDER=/path/to/blender                       # only for the 3D generators
```

### 2. Build, verify and inspect a dataset (no model, no Claude)

```bash
python -m vtf.generators.library list                 # all registered generators
python -m vtf.generators.library describe med_dosing  # a generator's card: domain, levels, prior work
python -m vtf.harness.build --generator gauge_panel --n 200 --level 2 --out data/panel_l2
python -m vtf.harness.report --data data/panel_l2     # gate pass rates, answer balance
python -m vtf.generators.library build-all --n 200 --levels 0 1 2 --out data/library --workers 8
python -m vtf.harness.audit export --data data/panel_l2 --n 150 --out data/audit   # human audit sheet
python -m pytest -q                                   # every contract test (slow: about 30 min)
```

Each build writes `tasks.jsonl` (question, answer, tolerance, answer type, provenance), the
images, and a check receipt per image. Scenes that fail a gate are dropped and logged, never
patched.

### 3. Dashboard

```bash
streamlit run ui/app.py
```

Pages: Projects (one folder per benchmark: brief, research, design, build, inspect, scores),
build a dataset, the generator library, and results. It reads `data/` and writes only to
`data/ui_runs` and `data/reviews`. Download the release archives first to see every set.

### 4. Create a new generator from one sentence (Claude Agent SDK)

```bash
cp .env.example .env        # then paste the output of `claude setup-token`, or set ANTHROPIC_API_KEY
python -m vtf.agents.orchestrator "Create a dataset to test how well vision-language models read liquid medicine doses."
python -m vtf.agents.orchestrator --resume runs/<run id>   # continue a stopped run
```

The run stops at three checkpoints (brief, design, pilot) and waits for you to type `y`.
`VTF_ECONOMY=1` uses less Claude; `VTF_REMOTE=1` runs the contract tests and the 200-scene pilot
on the cluster worker (step 6). Everything lands in `runs/<timestamp>/`.

### 5. Score a model

Any OpenAI-compatible server works (vLLM, a local server, or a port-forward to the cluster):

```bash
export VLLM_BASE_URL=http://localhost:8000/v1 VLLM_API_KEY=<key>
python -m vtf.harness.evaluate --data data/panel_l2 --client openai --model <served model> --concurrency 16
python -m vtf.harness.calibrate --generator analog_clock --client openai --model <served model>
python -m vtf.harness.evaluate --data data/panel_l2 --client claude_sdk --model sonnet --limit 30
```

`calibrate` scores levels 0 to 2 and checks that accuracy falls as the level rises.

### 6. Cluster setup

`deploy/` holds the manifests used on an OpenShift namespace with one H100 (plain Kubernetes
works with `kubectl` in place of `oc`). Use your own kubeconfig; nothing here contains
credentials, and no service is exposed publicly.

```bash
export KUBECONFIG=$PWD/.kube/config                     # keep it in the repo folder; it is gitignored
oc new-project vtf-models
oc -n vtf-models create secret generic vllm-api-key --from-literal=key=$(openssl rand -hex 24)

# a. model server: Qwen3-VL-30B-A3B-Instruct-FP8 on vLLM, internal Service only
oc apply -f deploy/vllm/vllm.yaml                       # see deploy/vllm/README.md

# b. CPU worker: Python + Blender 4.2, with a shared data volume (vtf-data, mounted at /data)
oc -n vtf-models new-build --name vtf-worker --binary --strategy docker
oc -n vtf-models start-build vtf-worker --from-dir deploy/worker --follow
oc apply -f deploy/worker/worker.yaml
bash deploy/worker/sync.sh                              # copies code only into /data/vtf
W=$(oc -n vtf-models get pod -l app=vtf-worker -o name | cut -d/ -f2)
oc -n vtf-models exec $W -- pip install --target /data/pylib-cpu pytest-xdist   # parallel tests for VTF_REMOTE

# c. pipelines on the worker (no Claude): build every level, calibrate with the served model, report
oc -n vtf-models exec $W -- bash /data/vtf/deploy/worker/pipeline.sh            # gauges, panels, log bars, gauge_3d
oc -n vtf-models exec $W -- bash /data/vtf/deploy/worker/pipeline_meters.sh     # clocks, meters, thermometers, cylinders
oc -n vtf-models exec $W -- env TAG=charts GENS="chart_bar chart_line chart_scatter" \
  bash /data/vtf/deploy/worker/pipeline_meters.sh                               # charts
bash deploy/worker/fetch_samples.sh                     # copy a browsable sample into data/server_samples/
```

Logs go to `/data/logs` (`progress*` files show where each pipeline is) and datasets to
`/data/library`.

**Photoreal charts.** An image model only photographs blank pages with magenta corner markers;
code then puts the exact chart on the page and gates every photo against its spec. It never
draws the chart itself, because in a pilot it redrew the content in 20 of 20 images.

```bash
python scripts/fetch_photo_refs.py                      # Openverse reference photos (CC0, PDM, CC BY, CC BY-SA)
tar c -C data photo_refs | oc -n vtf-models exec -i $W -- tar x -C /data   # the job reads /data/photo_refs
oc -n vtf-models scale deploy/vllm --replicas=0         # the GPU is shared
oc apply -f deploy/imagegen/job.yaml                    # Qwen-Image-Edit photographs blank pages
oc -n vtf-models scale deploy/vllm --replicas=1
oc -n vtf-models exec $W -- bash /data/vtf/deploy/worker/pipeline_photoreal.sh  # composite, gate, score
```

**Fine-tune a small model.**

```bash
oc -n vtf-models exec $W -- bash /data/vtf/deploy/worker/build_train.sh  # training data, seeds >= 1,000,000
oc -n vtf-models scale deploy/vllm --replicas=0
oc apply -f deploy/finetune/job.yaml                    # score base 2B, fine-tune one epoch, score again
oc -n vtf-models scale deploy/vllm --replicas=1
```

The fine-tune job expects Qwen3-VL-2B-Instruct in the Hugging Face cache at `/data/hf` (it runs
offline). Test sets are the library seeds 0 to 199, so no training scene is a test scene;
`gauge_3d` and the grouped, stacked and pie charts are held out of training entirely.

### 7. Rebuild the deck and the video

```bash
(cd deck && npm ci)
PPTX_SKILL=/path/to/pptx-skill PYQA=$(which python) TEAM_LEADER="<name>" bash deck/rebuild.sh   # also runs deck/prep.py
streamlit run ui/app.py --server.headless true --server.port 8602 &   # a dashboard to capture
python demo/build_video.py --check                      # needs ffmpeg, playwright, kokoro, soundfile
soffice --headless --convert-to odp deck/Text_2_Task_submission.pptx --outdir deck   # OpenDocument copy
```

`deck/prep.py` reads every number on the slides from `data/`, so download the release archives
first. See [demo/README.md](demo/README.md) for the scenes and options.

## Repository layout

```
src/vtf/core          contract, specs, scoring
src/vtf/generators    one package per generator, plus registry and library
src/vtf/harness       build, evaluate, calibrate, report, audit
src/vtf/agents        orchestrator, agent roles and tools (research, quote check, remote runs)
src/vtf/photoreal     photoreal charts: blank-page scenes, compositing, photo gates
src/vtf/train         fine-tuning data and supervised fine-tune script
tests/                contract tests per generator
ui/                   Streamlit dashboard (projects, build a dataset, library, results)
deploy/               vLLM, worker, image generation and fine-tune manifests and pipelines
deck/, demo/          sources for the submission deck and demo video
deliverables/         the submission deck (pptx, odp, pdf) and the demo video
samples/              6 images and their tasks per generator
results/              fine-tune numbers and calibration records
runs/                 example agent runs (full runs are in the release archive)
docs/                 saved source extracts that back every quoted claim (checked by a test)
```

## Licences and credits

- The code, generated data and documents written for this project are under the MIT licence (`LICENSE`). Third-party material listed below keeps its own terms.
- Reference photos for the photoreal charts come from Openverse under CC0, public domain, CC BY or
  CC BY-SA; their credits are in `docs/photo_refs_credits.json`. The photos themselves are not
  included here.
- `docs/sources/` keeps short extracts of public sources so every quoted claim can be checked;
  they remain the property of their authors. Code from sources without a licence (for example
  MeasureBench) was never copied; only designs were reused.
- `med_dosing` is a measurement benchmark, not medical advice. Drug names and strengths are fictional.
