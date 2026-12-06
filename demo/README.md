# Demo video

`demo/Text_2_Task_demo.mp4` is a narrated walkthrough of the project (1920x1080, H.264 and
AAC), with subtitles in `demo/narration.srt`, about four and a half minutes long. Every frame
comes from the real dashboard, the generated images in `deck/assets` or the deck diagrams. Every
number in the narration is read from files in the repo by `facts()` in `build_video.py`.

## The story

| Part | Scenes | What it shows |
|---|---|---|
| Problem | `problem` | A real Qwen3-VL 30B misread of an electricity meter (`deck/data.json` fails) |
| Use case 1, instruments | `instruments`, `inspect_clock`, `inspect_meter`, `inspect_gauge3d`, `instruments_score` | The best images per generator, three images in the Inspect page (question, computed answer, receipt), 30B accuracy per instrument |
| Use case 2, charts | `charts`, `charts_score` | One chart clean and as a photo in Inspect, the photo checks, 30B clean vs photo |
| Novelty and ease | `one_line`, `flow`, `verify`, `finetune` | The one-sentence request, the agent flow with three approvals, the two rules, the 2B fine-tune |
| Optional | `new_domains` | Pilot images from a new generator; rendered only when `demo/assets/new_domains.json` exists |
| Close | `close` | Text 2 Task, and what is next |

## Rebuild

```bash
# 1. a dashboard instance for capture (any free port; 8602 is the default)
.venv/bin/streamlit run ui/app.py --server.headless true --server.port 8602 &
# 2. build: TTS, capture, encode, subtitles
~/anaconda3/envs/py11/bin/python demo/build_video.py --check
```

- `--only <scene ids>` captures only those scenes again; the rest reuse `demo/build/<id>/clip.mp4`.
- `--check` writes one frame every 10 s to `demo/build/check/` for a quick visual check.
- `--base http://localhost:8601` points at another dashboard instance.
- The table printed at the end lists narration, video and audio length per scene
  (also in `demo/build/timings.json`).

Needs, in the `py11` conda env: Playwright with Firefox, `kokoro` (Kokoro-82M, open weights, runs
locally; voice `af_heart`), `soundfile`, `matplotlib`; and `ffmpeg` on the PATH. No cloud TTS.

## Files

| File | What it is |
|---|---|
| `scenes.py` | The story: one entry per scene with its narration sentences and capture actions |
| `build_video.py` | Facts, TTS, capture (Playwright, PIL cards, diagram zoom, log replay), encode, subtitles |
| `assets/ft_data.json` | Training-set size, counted on the cluster from `/data/ft_data/train.jsonl` |
| `assets/ft_progress.jsonl` | Copy of the finished training log `data/finetune/train_progress.jsonl` (loss curve, runtime) |
| `build/` | Intermediate files: per-scene frames, voice, clip; TTS cache |

## How a scene is timed

Each narration sentence is synthesized separately. In `do`, `{"mark": k}` starts the following
actions when sentence k is spoken. Scrolls and cursor moves play at 15 frames per second; the rest of
the sentence time is shared by `hold` frames by weight. So a scene is always exactly as long as its
narration (plus 0.5 s lead and 0.6 s tail), and the picture changes when the voice gets there.

## Sources of the numbers

- Problem: `deck/data.json` `fails` (the dial_meter entry: question, truth, what the 30B said).
- Instrument accuracy: `data/finetune/lib30b` per generator, on the task ids the 2B was also tested
  on; "all meters" is the Meters group of `deck/finetune.json`.
- Clean vs photo: `deck/data.json` `photo_pair` (5,400 matched questions).
- One-line request: the first clause of `runs/20261206-103925/brief.json` `request`.
- Fine-tune: `deck/finetune.json` (three models on the same 10,800 questions, matched task ids from
  `data/finetune/*/l*/results-*.jsonl`), `demo/assets/ft_progress.jsonl` (steps, runtime).
  `facts()` asserts that the fine-tuned model beats the 30B in every group before the narration says so.
- Answers shown in the Inspect scenes are the dashboard's own, computed by each generator's program.

## Adding pilot images from a new domain

The `new_domains` scene (just before the close) shows up to 6 images, each with one question and
its computed answer. It renders only when `demo/assets/new_domains.json` exists:

```json
{"title": "Next domains: first pilot images",
 "sub": "Medicine dosing and 3D documents, built by the same factory",
 "items": [{"image": "data/library/doc_3d/l0/images/doc_3d-0.png",
            "question": "What is the invoice total?", "answer": "$1,284.50"}]}
```

`image` is relative to the repo root. Copy `question` and `answer` from the dataset's task file
(the generator's `program(spec)` output); never type an answer. Then, with the dashboard running:

```bash
~/anaconda3/envs/py11/bin/python demo/build_video.py --only new_domains --check
```

Only that scene is rendered; the others reuse their clips. It adds about 10 s. Delete the JSON
file and run `--only close` (any scene id) to take it out again.
