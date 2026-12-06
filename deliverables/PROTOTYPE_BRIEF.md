# Text 2 Task: prototype brief

Text 2 Task turns one sentence into a verified visual question answering (VQA) dataset. A user
describes a task, such as "test how well models read liquid medicine doses". A team of agents
writes a brief, researches prior work with every quote checked against its source, designs a
generator, has it critiqued, and writes and tests the code. A person approves three
checkpoints: brief, design and pilot.

Every image is drawn by code from a spec, and every answer is computed from that same spec,
never typed by a person or written by a model. Code then measures each image again; scenes that
fail a check are dropped. Each generator must pass a contract test for determinism, a 99% gate
pass rate, answer balance and nuisance invariance before it is registered.

The prototype has 15 generators: gauges, clocks, electricity meters, thermometers, measuring
cylinders, medicine dosing tools, 3D gauges rendered in Blender, and seven chart types, plus
photographs of charts: over 53,000 tasks. Qwen3-VL 30B scores 58% across 42 test sets.
Fine-tuning Qwen3-VL-2B on our data for 69 minutes on one H100 lifted it from 40% to 91%, and
3D gauges held out of training rose from 31% to 86%.

## Tech stack

| Layer | Tools |
|---|---|
| Language | Python 3.11 |
| Agents (brief, research, design, critic, builder) | Claude via the Claude Agent SDK; httpx, BeautifulSoup and pypdf for reading sources |
| Image generation (2D) | Pillow, NumPy (4x supersampled drawing) |
| Image generation (3D) | Blender 4.2 LTS, headless (Cycles, scripted with bpy) |
| Photoreal charts | Qwen-Image-Edit (Hugging Face diffusers, PEFT) photographs blank pages; OpenCV composites the exact chart and checks registration |
| Verification | OpenCV and NumPy gates per image; Pydantic specs; pytest contract tests (pytest-xdist on the server) |
| Model evaluation | vLLM serving Qwen3-VL-30B-A3B-Instruct-FP8 (OpenAI-compatible API); Claude for spot checks |
| Fine-tuning | PyTorch and Hugging Face Transformers, Qwen3-VL-2B-Instruct, one H100 |
| Infrastructure | OpenShift (Kubernetes) with one NVIDIA H100; a CPU worker pod with Python and Blender; shared volume for datasets |
| Dashboard | Streamlit |
| Deck and video | pptxgenjs (deck); Playwright (screen capture), Kokoro-82M (local text to speech), ffmpeg (video) |
| Reference photos | Openverse (CC0, public domain, CC BY, CC BY-SA), credits kept per photo |
