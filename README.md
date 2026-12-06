# Text 2 Task

Verified visual question answering data for any domain, from one sentence. You describe a visual
task in plain words; a team of agents researches prior work, designs a generator, writes it and
tests it. Code then draws every image from a spec, computes every answer from that same spec, and
measures every image again before it is kept. No answer is typed by a person or written by a
model. The first use cases are reading instruments (meters, gauges, dosing tools) and reading
charts, clean and photographed.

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
| **All 42 sets** | **40%** | **90%** | **58%** |

- The fine-tuned 2B model goes from 40% to 90% and beats the 30B model (58%) on every group.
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

A person approves three checkpoints: the brief, the design and the pilot. Example runs (brief,
research cards, design and review, without logs) are in `runs/`.

## Quick start

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt && pip install -e .
python -m pytest -q tests/test_gauge_contract.py            # one contract test
python -m pytest -q                                          # the full suite (slow)
python -m vtf.generators.library list                        # the generator library
python -m vtf.harness.build --generator gauge_panel --n 200 --level 2 --out data/panel_l2
python -m vtf.harness.report --data data/panel_l2
streamlit run ui/app.py                                      # dashboard
python -m vtf.agents.orchestrator "Create a dataset to test how well vision-language models read liquid medicine doses."
```

- `gauge_3d` and `doc_3d` need Blender 4.2: set `BLENDER=/path/to/blender`.
- The orchestrator uses the Claude Agent SDK; `VTF_ECONOMY=1` uses less Claude, and `VTF_REMOTE=1`
  runs contract tests and pilot builds on the cluster worker.
- Evaluation against an OpenAI-compatible server (for example vLLM): set `VLLM_BASE_URL` and
  `VLLM_API_KEY` (see `.env.example`), then
  `python -m vtf.harness.evaluate --data data/panel_l2 --client openai --model <served model>`.

## Cluster setup (optional)

`deploy/` holds the manifests used on an OpenShift namespace with one H100:

- `deploy/vllm`: a vLLM server for Qwen3-VL-30B-A3B-Instruct-FP8, internal service only (no public route).
- `deploy/worker`: a CPU worker image with Python and Blender 4.2; `sync.sh` copies code only (never
  data, kubeconfig or secrets); `pipeline*.sh` build, calibrate and evaluate on the server.
- `deploy/imagegen`: Qwen-Image-Edit photographs blank pages for the photoreal charts (the GPU is
  shared, so vLLM is scaled to zero while it runs).
- `deploy/finetune`: the small-model fine-tune job.

Use your own cluster, namespace and kubeconfig; nothing here contains credentials.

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
deck/, demo/          sources for the submission deck and demo video
deliverables/         the submission deck (pptx, pdf) and the demo video
samples/              6 images and their tasks per generator
results/              fine-tune numbers, calibration records, deck numbers
runs/                 example agent runs: brief, research cards, design, review
docs/                 saved sources (for quoted claims) and research notes
```

## Licences and credits

- No licence has been chosen yet; see `LICENSE_TODO.md`.
- Reference photos for the photoreal charts come from Openverse under CC0, public domain, CC BY or
  CC BY-SA; their credits are in `docs/photo_refs_credits.json`. The photos themselves are not
  included here.
- `docs/sources/` keeps short extracts of public sources so every quoted claim can be checked;
  they remain the property of their authors. Code from sources without a licence (for example
  MeasureBench) was never copied; only designs were reused.
- `med_dosing` is a measurement benchmark, not medical advice. Drug names and strengths are fictional.
