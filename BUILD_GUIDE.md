# Visual Task Factory: Build Guide

One file to set up the repo, run a working factory for the first domain (analog gauges), and grow it into the agentic system that designs new factories from a one-line request.

All code in this guide was run on 6 December 2026 with Python 3.13 and `claude-agent-sdk` 0.2.172: all 14 tests pass (gauge contract tests plus the orchestrator's effort settings and escalation), and a 50-task pilot builds with zero gate rejections. Agent stages that call Claude were import-checked but not run, because they need your login.

Companion documents (the reasoning behind every choice here):

- Visual Task Factory: Research and Options Guide (modules, reference benchmarks, use-case choice)
- Agentic Visual Task Factory: Architecture and Approaches (agent roster, generator contract, approaches A to E)

---

## Contents

0. Quickstart
1. What we are building
2. Prerequisites
3. Authentication: your Claude subscription now, API credits later
4. Repo layout
5. Project files
6. Core factory code
7. Run the factory
8. Evaluate models
9. The agent layer
10. Build plan by phase
11. Priorities for the hackathon
12. Demo video script
13. Evaluation and reporting checklist
14. Guardrails
15. Troubleshooting
16. References

---

## 0. Quickstart

```bash
mkdir visual-task-factory && cd visual-task-factory
git init
# Put this file in the repo root as BUILD_GUIDE.md, then create the files in sections 5 and 6.
# Fastest way: open Claude Code here and say:
#   "Create every file listed in BUILD_GUIDE.md sections 5, 6, 8 and 9 exactly as written, then run the tests."
uv sync
uv run pytest -q                                                   # expect: 14 passed
uv run python -m vtf.harness.build --n 50 --level 1 --out data/pilot
```

You now have `data/pilot/images/*.png`, `data/pilot/tasks.jsonl` and `data/pilot/build_report.json`.

---

## 1. What we are building

**The hackathon brief:** pick an image family and a visual-understanding problem with practical impact, build an automated pipeline that generates synthetic images, questions and verifiable reference answers, explain how answers are validated independently of the model under test, and use the tasks to probe frontier models.

**Chosen use case: industrial instrument reading** (analog gauges, then multi-gauge panels). Answers are exact by construction, difficulty can be dialled one knob at a time, and frontier models still do badly on it (MeasureBench: best model about 30% on real gauges; InSituMeasure: 25.7% on industrial photos; ClockBench: 13.3% versus 89.1% for humans).

**The one design rule everything follows:**

> Sample the scene as data first. Compute every answer by running a program on that data. Draw the image from the same data. Re-measure the image with classical computer vision. No model ever sits in the answer path.

**Two layers:**

1. **The factory** (sections 5 to 8): plain Python. A generator implements a fixed contract; a shared harness builds, gates, scores and evaluates.
2. **The agents that build factories** (section 9): Claude Agent SDK agents that research prior art, design the task, reuse or write a generator, and hand back a verified pilot set, with three human checkpoints.

```
request
  -> [1 Intake]  -> CHECKPOINT: approve brief
  -> [2 Research: scout + parallel readers] -> benchmark cards -> deterministic quote check
  -> [3 Design + critic] -> CHECKPOINT: approve design
  -> [4 Build: reuse a library generator, or write one until contract tests pass]
  -> [5 Verify: build pilot through the gates] -> CHECKPOINT: approve sample
  -> [6 Evaluate models, write reports]

Shared stores: runs/<id>/cards (research), src/vtf/generators (generator library)
```

---

## 2. Prerequisites

| Tool | Why | Install |
| --- | --- | --- |
| Python 3.10 or newer (3.11+ recommended) | Everything | System package or python.org |
| uv | Environment and dependency manager | macOS/Linux: `curl -LsSf https://astral.sh/uv/install.sh \| sh` |
| git | Version control | System package |
| Claude Code CLI | Sign in with your Claude plan and mint a token for the SDK | macOS/Linux/WSL: `curl -fsSL https://claude.ai/install.sh \| bash` then `claude --version` |
| Ollama (optional) | Run an open-weight vision model locally for evaluation | ollama.com, then `ollama pull <a vision model>` |
| Blender 4.x (later) | 3D rendering tier in phase 5 | blender.org; headless runs use `blender -b -P script.py` |
| Tesseract (later) | OCR legibility gate | `sudo apt install tesseract-ocr` |

On Windows, use WSL2 and follow the Linux commands. The Agent SDK bundles its own Claude Code binary, so the CLI is only needed for signing in.

---

## 3. Authentication: your Claude subscription now, API credits later

**What is allowed (checked 5 December 2026).** Anthropic's help article "Use the Claude Agent SDK with your Claude plan" says that when you are signed in with your plan, the Agent SDK and `claude -p` draw from your subscription limits. Claude Code's legal page says plan limits assume "ordinary, individual usage of Claude Code and the Agent SDK", and that developers building products or services for others should use API keys. In practice:

- **Fine:** building, testing and screen-recording the demo on your own machine with your own login.
- **Not fine:** a hosted demo where judges or anyone else trigger runs on your subscription. That needs an API key.

**Option A, recommended for scripts: a long-lived token**

```bash
claude setup-token            # opens the browser, prints a one-year token, saves nothing
cp .env.example .env          # then paste the token into CLAUDE_CODE_OAUTH_TOKEN
unset ANTHROPIC_API_KEY       # an API key outranks the token and would bill the key instead
uv run python scripts/smoke_test.py
```

**Option B: reuse your normal login.** Run `claude` once and complete the browser login. The SDK's bundled binary usually picks this up. If the smoke test reports "Not logged in", use option A.

**Credential precedence** (highest first, from the Claude Code authentication docs): cloud provider variables, `ANTHROPIC_AUTH_TOKEN`, `ANTHROPIC_API_KEY`, `apiKeyHelper`, `CLAUDE_CODE_OAUTH_TOKEN`, Anthropic profiles, then the `/login` subscription credentials.

**When the credits arrive:** put `ANTHROPIC_API_KEY=...` in `.env` and remove the OAuth token. Nothing else in the code changes. If you are on a Max, Ultra or Team plan, check whether your plan's monthly Claude Platform credits are already available to claim: they cover the Agent SDK with an API key.

**Keep usage small while on the subscription:** run research once and keep the cards; cache every evaluation answer (the evaluator does this); keep high and xhigh effort to the designer and critic only (section 9.6); switch readers from Opus to Sonnet if you hit limits; cap stages with `max_budget_usd`.

---

## 4. Repo layout

```
visual-task-factory/
  BUILD_GUIDE.md                 # this file
  CLAUDE.md                      # rules for Claude Code when it builds in this repo
  pyproject.toml
  .env.example
  .gitignore
  scripts/
    smoke_test.py                # checks which credential the SDK will use
  src/vtf/
    __init__.py
    core/
      __init__.py
      contract.py                # the generator contract (domain-agnostic)
    generators/
      __init__.py
      registry.py                # the generator library
      gauge/
        __init__.py
        generator.py             # first domain: analog pressure gauges
    harness/
      __init__.py
      build.py                   # sample -> render -> gates -> questions -> JSONL
      score.py                   # deterministic scorer with tolerances
      evaluate.py                # model runner: Claude via Agent SDK, Ollama, blind baseline
    agents/
      __init__.py
      tools.py                   # custom tools: arXiv, Semantic Scholar, HF, fetch_source, tests
      orchestrator.py            # the 6-stage workflow with checkpoints
  tests/
    test_gauge_contract.py
    test_orchestrator_config.py  # effort settings and the build escalation ladder
  data/                          # generated sets (gitignored)
  runs/                          # agent runs: brief, cards, design, logs (gitignored)
```

Create the package markers:

```bash
mkdir -p src/vtf/{core,generators/gauge,harness,agents} tests scripts data runs
touch src/vtf/__init__.py src/vtf/core/__init__.py src/vtf/generators/__init__.py \
      src/vtf/generators/gauge/__init__.py src/vtf/harness/__init__.py src/vtf/agents/__init__.py
```

---

## 5. Project files

### pyproject.toml

```toml
[project]
name = "vtf"
version = "0.1.0"
description = "Visual Task Factory: verifiable synthetic visual QA, built by agents"
requires-python = ">=3.10"
dependencies = [
    "claude-agent-sdk",
    "pillow>=10.1",
    "numpy",
    "opencv-python-headless",
    "pydantic>=2",
    "httpx",
    "beautifulsoup4",
    "pypdf",
    "huggingface_hub",
    "python-dotenv",
]

[dependency-groups]
dev = ["pytest"]

[build-system]
requires = ["hatchling"]
build-backend = "hatchling.build"

[tool.hatch.build.targets.wheel]
packages = ["src/vtf"]

[tool.pytest.ini_options]
pythonpath = ["src"]
testpaths = ["tests"]
```

### .gitignore

```gitignore
.venv/
__pycache__/
*.pyc
.env
data/
runs/
.pytest_cache/
```

### .env.example

```bash
# Subscription (now): paste the output of `claude setup-token`
CLAUDE_CODE_OAUTH_TOKEN=
# API credits (later): set this and remove the token above. It outranks the token if both are set.
# ANTHROPIC_API_KEY=
# Optional: Semantic Scholar key for higher rate limits (send as x-api-key if you add it to tools.py)
# S2_API_KEY=
```

### CLAUDE.md

Claude Code and the Agent SDK load this as project memory when building in the repo.

```markdown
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
- uv run pytest -q
- uv run python -m vtf.harness.build --n 50 --level 1 --out data/pilot
- uv run python -m vtf.harness.evaluate --data data/pilot --client claude_sdk --model sonnet --limit 30
- uv run python -m vtf.agents.orchestrator "<request>"
```

---

## 6. Core factory code

### 6.1 The generator contract: `src/vtf/core/contract.py`

Every domain implements this interface. The harness, gates, scorer and evaluator never know which domain they are running.

```python
"""The generator contract. Every domain generator implements this; nothing else is domain-specific."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable, Literal, Protocol

from PIL import Image

AnswerType = Literal["number_unit", "yes_no", "label", "set"]


@dataclass(frozen=True)
class Knob:
    name: str
    kind: Literal["semantic", "nuisance"]  # semantic changes answers, nuisance must not
    levels: list[Any]                      # index 0 = easiest


@dataclass
class Render:
    image: Image.Image
    aux: dict[str, Any] = field(default_factory=dict)  # masks, keypoints, angles, geometry


@dataclass(frozen=True)
class Family:
    name: str
    skill: str
    answer_type: AnswerType
    template: Callable[[Any], str]   # spec -> question text
    program: Callable[[Any], Any]    # spec -> answer. The ONLY path that produces answers.
    tolerance: Callable[[Any], float] = lambda spec: 0.0


@dataclass
class CheckResult:
    name: str
    passed: bool
    detail: dict[str, Any] = field(default_factory=dict)


class TaskGenerator(Protocol):
    name: str
    version: str

    def knobs(self) -> list[Knob]: ...
    def sample_spec(self, seed: int, level: int) -> Any: ...
    def render(self, spec: Any) -> Render: ...
    def families(self) -> list[Family]: ...
    def domain_checks(self, spec: Any, render: Render) -> list[CheckResult]: ...
```

### 6.2 First generator: `src/vtf/generators/gauge/generator.py`

Renders a pressure gauge from a spec, defines three question families (read the value, read the scale, threshold decision), and re-measures the needle angle with classical computer vision by casting rays from the dial centre. Difficulty levels change the scale, the tick density, how the needle snaps, and the blur and JPEG degradation.

```python
"""Analog pressure gauge generator: spec -> image, questions, answers, domain checks."""
from __future__ import annotations

import io
import math
import random

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont
from pydantic import BaseModel

from vtf.core.contract import CheckResult, Family, Knob, Render

# (min, max, major_step, unit) scale presets, grouped by difficulty
SCALES = {
    0: [(0, 100, 10, "psi"), (0, 10, 1, "bar")],
    1: [(0, 160, 20, "psi"), (0, 16, 2, "bar"), (0, 600, 100, "kPa")],
    2: [(0, 25, 5, "bar"), (0, 2.5, 0.5, "MPa"), (0, 400, 50, "kPa")],
}
MINOR_PER_MAJOR = {0: [2], 1: [4, 5], 2: [5, 10]}


class GaugeSpec(BaseModel):
    seed: int
    level: int
    label: str
    unit: str
    vmin: float
    vmax: float
    major_step: float
    minor_per_major: int
    value: float
    safe_lo: float
    safe_hi: float
    size_px: int = 512
    start_deg: float = -135.0  # clockwise from 12 o'clock
    sweep_deg: float = 270.0
    blur: float = 0.0          # nuisance
    jpeg_quality: int = 95     # nuisance

    @property
    def minor_step(self) -> float:
        return self.major_step / self.minor_per_major

    def angle_for(self, v: float) -> float:
        return self.start_deg + (v - self.vmin) / (self.vmax - self.vmin) * self.sweep_deg


def _fmt(v: float) -> str:
    return f"{v:g}"


class GaugeGenerator:
    name = "analog_gauge"
    version = "0.1.0"

    def knobs(self) -> list[Knob]:
        return [
            Knob("scale_preset", "semantic", [SCALES[0], SCALES[1], SCALES[2]]),
            Knob("minor_per_major", "semantic", [MINOR_PER_MAJOR[k] for k in (0, 1, 2)]),
            Knob("needle_snap", "semantic", ["minor tick", "half minor", "continuous"]),
            Knob("blur", "nuisance", [0.0, 0.8, 1.6]),
            Knob("jpeg_quality", "nuisance", [95, 70, 40]),
        ]

    def sample_spec(self, seed: int, level: int) -> GaugeSpec:
        rng = random.Random(seed)
        vmin, vmax, major, unit = rng.choice(SCALES[level])
        mpm = rng.choice(MINOR_PER_MAJOR[level])
        minor = major / mpm
        n_major = round((vmax - vmin) / major)
        a = rng.randint(1, max(1, n_major // 3))
        b = rng.randint(2, max(2, n_major // 2))
        lo, hi = vmin + a * major, min(vmax - major, vmin + (a + b) * major)
        tol = 0.5 * minor
        want_in = rng.random() < 0.5  # balance the in_band answers 50/50
        for _ in range(1000):  # ambiguity guard: never sit within tolerance of a band edge
            if level == 0:
                v = vmin + rng.randint(0, round((vmax - vmin) / minor)) * minor
            elif level == 1:
                v = vmin + rng.randint(0, round((vmax - vmin) / (minor / 2))) * (minor / 2)
            else:
                v = rng.uniform(vmin, vmax)
            v = round(v, 4)
            if abs(v - lo) > tol and abs(v - hi) > tol and (lo <= v <= hi) == want_in:
                break
        return GaugeSpec(
            seed=seed, level=level, label=f"PI-{rng.randint(100, 999)}", unit=unit,
            vmin=vmin, vmax=vmax, major_step=major, minor_per_major=mpm, value=v,
            safe_lo=lo, safe_hi=hi, blur=[0.0, 0.8, 1.6][level],
            jpeg_quality=[95, 70, 40][level],
        )

    def render(self, s: GaugeSpec) -> Render:
        S = s.size_px
        cx = cy = S / 2
        R = 0.45 * S
        img = Image.new("RGB", (S, S), (236, 236, 232))
        d = ImageDraw.Draw(img)

        def pt(theta_deg: float, r: float) -> tuple[float, float]:
            t = math.radians(theta_deg)
            return cx + r * math.sin(t), cy - r * math.cos(t)

        d.ellipse([cx - R - 10, cy - R - 10, cx + R + 10, cy + R + 10], fill=(60, 60, 60))
        d.ellipse([cx - R, cy - R, cx + R, cy + R], fill=(255, 255, 255))
        # safe band arc (Pillow angles: 0 = 3 o'clock, clockwise)
        rb = 0.83 * R
        d.arc([cx - rb, cy - rb, cx + rb, cy + rb],
              start=s.angle_for(s.safe_lo) - 90, end=s.angle_for(s.safe_hi) - 90,
              fill=(40, 170, 70), width=int(0.06 * R))
        # ticks
        n_minor = round((s.vmax - s.vmin) / s.minor_step)
        font = ImageFont.load_default(size=int(0.065 * S))
        for k in range(n_minor + 1):
            v = s.vmin + k * s.minor_step
            th = s.angle_for(v)
            major = k % s.minor_per_major == 0
            r0 = 0.92 * R - (0.12 * R if major else 0.06 * R)
            d.line([pt(th, r0), pt(th, 0.92 * R)], fill=(20, 20, 20), width=3 if major else 1)
            if major:
                x, y = pt(th, 0.66 * R)
                d.text((x, y), _fmt(v), fill=(20, 20, 20), font=font, anchor="mm")
        small = ImageFont.load_default(size=int(0.05 * S))
        d.text(pt(180, 0.30 * R), s.unit, fill=(20, 20, 20), font=small, anchor="mm")
        d.text(pt(180, 0.48 * R), s.label, fill=(20, 20, 20), font=small, anchor="mm")
        # needle and hub
        th = s.angle_for(s.value)
        d.line([pt(th + 180, 0.10 * R), pt(th, 0.85 * R)], fill=(150, 0, 0), width=5)
        d.ellipse([cx - 0.06 * R, cy - 0.06 * R, cx + 0.06 * R, cy + 0.06 * R], fill=(30, 30, 30))
        # nuisance degradations (recorded in the spec, never affect answers)
        if s.blur > 0:
            img = img.filter(ImageFilter.GaussianBlur(s.blur))
        buf = io.BytesIO()
        img.save(buf, "JPEG", quality=s.jpeg_quality)
        img = Image.open(io.BytesIO(buf.getvalue())).convert("RGB")
        minor_px = 0.92 * R * math.radians(s.sweep_deg / n_minor)
        return Render(img, {"center": (cx, cy), "radius": R, "needle_deg": th,
                            "minor_tick_px": minor_px})

    def families(self) -> list[Family]:
        return [
            Family("read_value", "read", "number_unit",
                   lambda s: f"What does pressure gauge {s.label} read? "
                             f"Finish with a line 'Answer: <number> <unit>'.",
                   lambda s: (s.value, s.unit),
                   lambda s: 0.5 * s.minor_step),
            Family("minor_division", "scale understanding", "number_unit",
                   lambda s: f"What is the value of one minor (smallest) division on gauge "
                             f"{s.label}? Finish with a line 'Answer: <number> <unit>'.",
                   lambda s: (s.minor_step, s.unit),
                   lambda s: 1e-6),
            Family("in_band", "threshold decision", "yes_no",
                   lambda s: f"Is gauge {s.label} reading inside its green safe band? "
                             f"Finish with a line 'Answer: yes' or 'Answer: no'.",
                   lambda s: "yes" if s.safe_lo <= s.value <= s.safe_hi else "no"),
        ]

    def domain_checks(self, s: GaugeSpec, r: Render) -> list[CheckResult]:
        """Re-measure the image with classical CV, independent of any model."""
        gray = cv2.cvtColor(np.asarray(r.image), cv2.COLOR_RGB2GRAY).astype(np.float32)
        cx, cy = r.aux["center"]
        R = r.aux["radius"]
        radii = np.linspace(0.15 * R, 0.55 * R, 25)  # inside the numerals, outside the hub
        thetas = np.arange(s.start_deg - 5, s.start_deg + s.sweep_deg + 5, 0.25)
        t = np.radians(thetas)[:, None]
        xs = (cx + radii[None, :] * np.sin(t)).round().astype(int)
        ys = (cy - radii[None, :] * np.cos(t)).round().astype(int)
        darkness = (255 - gray[ys, xs]).mean(axis=1)
        found = float(thetas[int(darkness.argmax())])
        deg_per_minor = s.sweep_deg / round((s.vmax - s.vmin) / s.minor_step)
        err = abs(found - r.aux["needle_deg"])
        margin = min(abs(s.value - s.safe_lo), abs(s.value - s.safe_hi))
        return [
            CheckResult("needle_recovered", err <= 0.25 * deg_per_minor,
                        {"found_deg": found, "spec_deg": r.aux["needle_deg"], "err_deg": err}),
            CheckResult("ticks_legible", r.aux["minor_tick_px"] >= 4.0,
                        {"minor_tick_px": r.aux["minor_tick_px"]}),
            CheckResult("band_margin", margin > 0.5 * s.minor_step, {"margin": margin}),
        ]
```

Design notes:

- **Tolerance** for readings is half a minor division, which is what a trained operator can read.
- **Ambiguity guard:** values are resampled if they sit within tolerance of a safe-band edge, and in-band answers are balanced 50/50.
- **Domain check:** the needle angle is recovered from pixels and must agree with the spec within a quarter of a minor division. A negative test proves the check fails when the drawn needle is wrong.

### 6.3 Generator library: `src/vtf/generators/registry.py`

```python
"""Generator library. Agents register new generators here once their contract tests pass."""
from vtf.generators.gauge.generator import GaugeGenerator

REGISTRY = {"analog_gauge": GaugeGenerator}


def get_generator(name: str):
    return REGISTRY[name]()
```

### 6.4 Build harness: `src/vtf/harness/build.py`

```python
"""Shared harness: sample -> render -> gates -> questions -> answers -> JSONL. Domain-agnostic."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from vtf.core.contract import TaskGenerator
from vtf.generators.registry import get_generator


def build(gen: TaskGenerator, n: int, seed0: int, level: int, out: Path) -> dict:
    (out / "images").mkdir(parents=True, exist_ok=True)
    kept, rejected = 0, {}
    with open(out / "tasks.jsonl", "w") as f:
        for i in range(n):
            spec = gen.sample_spec(seed0 + i, level)
            render = gen.render(spec)
            checks = gen.domain_checks(spec, render)
            failed = [c.name for c in checks if not c.passed]
            if failed:  # never hand-fix: drop and count
                for name in failed:
                    rejected[name] = rejected.get(name, 0) + 1
                continue
            img_path = out / "images" / f"{gen.name}-{spec.seed}.png"
            render.image.save(img_path)
            for fam in gen.families():
                f.write(json.dumps({
                    "task_id": f"{gen.name}-{spec.seed}-{fam.name}",
                    "image": str(img_path.relative_to(out)),
                    "question": fam.template(spec),
                    "family": fam.name, "skill": fam.skill, "answer_type": fam.answer_type,
                    "answer": fam.program(spec), "tolerance": fam.tolerance(spec),
                    "provenance": {"generator": gen.name, "version": gen.version,
                                   "seed": spec.seed, "level": level,
                                   "spec": spec.model_dump()},
                    "checks": [c.__dict__ for c in checks],
                }) + "\n")
            kept += 1
    stats = {"requested": n, "kept": kept, "rejected_by_gate": rejected}
    (out / "build_report.json").write_text(json.dumps(stats, indent=2))
    return stats


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--generator", default="analog_gauge")
    p.add_argument("--n", type=int, default=50)
    p.add_argument("--seed", type=int, default=0)
    p.add_argument("--level", type=int, default=1)
    p.add_argument("--out", default="data/pilot")
    a = p.parse_args()
    print(build(get_generator(a.generator), a.n, a.seed, a.level, Path(a.out)))
```

### 6.5 Scorer: `src/vtf/harness/score.py`

```python
"""Deterministic scorer: parse the 'Answer:' line, apply the task's tolerance and unit check."""
from __future__ import annotations

import re

NUM = r"[-+]?\d*\.?\d+"


def parse_answer(text: str) -> str:
    lines = [ln for ln in text.strip().splitlines() if ln.lower().startswith("answer:")]
    return (lines[-1] if lines else text.strip().splitlines()[-1] if text.strip() else "") \
        .split(":", 1)[-1].strip()


def score(task: dict, prediction: str) -> dict:
    ans = parse_answer(prediction)
    if task["answer_type"] == "yes_no":
        got = "yes" if re.match(r"\s*yes\b", ans, re.I) else "no" if re.match(r"\s*no\b", ans, re.I) else None
        return {"parsed": got, "correct": got == task["answer"], "format_error": got is None}
    if task["answer_type"] == "number_unit":
        true_v, true_u = task["answer"]
        m = re.search(NUM, ans.replace(",", ""))
        if not m:
            return {"parsed": None, "correct": False, "format_error": True}
        v = float(m.group())
        unit_ok = true_u.lower() in ans.lower()
        err = abs(v - true_v)
        return {"parsed": v, "abs_error": err, "unit_ok": unit_ok, "format_error": False,
                "correct": unit_ok and err <= task["tolerance"] + 1e-9}
    raise NotImplementedError(task["answer_type"])
```

### 6.6 Contract tests: `tests/test_gauge_contract.py`

Use this file as the template every new generator's tests must copy.

```python
import hashlib

import pytest

from vtf.generators.gauge.generator import GaugeGenerator
from vtf.harness.score import score

GEN = GaugeGenerator()


def _hash(img):
    return hashlib.sha256(img.tobytes()).hexdigest()


@pytest.mark.parametrize("level", [0, 1, 2])
def test_determinism(level):
    a, b = GEN.sample_spec(7, level), GEN.sample_spec(7, level)
    assert a == b
    assert _hash(GEN.render(a).image) == _hash(GEN.render(b).image)


@pytest.mark.parametrize("level", [0, 1, 2])
def test_domain_checks_pass_rate(level):
    results = [all(c.passed for c in GEN.domain_checks(s, GEN.render(s)))
               for s in (GEN.sample_spec(i, level) for i in range(200))]
    assert sum(results) / len(results) >= 0.99


def test_nuisance_does_not_change_answers():
    s = GEN.sample_spec(3, 2)
    noisy = s.model_copy(update={"blur": 0.0, "jpeg_quality": 95})
    for fam in GEN.families():
        assert fam.program(s) == fam.program(noisy)


def test_scorer():
    task = {"answer_type": "number_unit", "answer": (11.25, "bar"), "tolerance": 0.25}
    assert score(task, "The needle is past 11.\nAnswer: 11.4 bar")["correct"]
    assert not score(task, "Answer: 11.6 bar")["correct"]
    assert not score(task, "Answer: 11.25 psi")["correct"]
    assert score({"answer_type": "yes_no", "answer": "no"}, "Answer: No")["correct"]


def test_check_catches_wrong_needle():
    s = GEN.sample_spec(11, 1)
    wrong = s.model_copy(update={"value": s.value + 2 * s.major_step if s.value + 2 * s.major_step <= s.vmax else s.value - 2 * s.major_step})
    bad_render = GEN.render(wrong)
    bad_render.aux["needle_deg"] = s.angle_for(s.value)  # the spec claims the original value
    assert not GEN.domain_checks(s, bad_render)[0].passed


@pytest.mark.parametrize("level", [0, 1, 2])
def test_in_band_answers_are_balanced(level):
    fam = next(f for f in GEN.families() if f.name == "in_band")
    yes = sum(fam.program(GEN.sample_spec(i, level)) == "yes" for i in range(400))
    assert 0.4 <= yes / 400 <= 0.6
```

---

## 7. Run the factory

```bash
uv run pytest -q
uv run python -m vtf.harness.build --n 200 --level 0 --out data/l0
uv run python -m vtf.harness.build --n 200 --level 1 --out data/l1
uv run python -m vtf.harness.build --n 200 --level 2 --out data/l2
```

Each run prints and saves a gate report, for example `{'requested': 50, 'kept': 50, 'rejected_by_gate': {}}`. Every task line in `tasks.jsonl` carries its question, answer, tolerance, provenance (generator, version, seed, full spec) and gate results.

A quick contact sheet for eyeballing renders (use it in the demo and at checkpoint 3):

```bash
uv run python -c "
from PIL import Image; import glob
ps = sorted(glob.glob('data/l1/images/*.png'))[:12]
ims = [Image.open(p).resize((256, 256)) for p in ps]
sheet = Image.new('RGB', (256 * 4, 256 * 3), 'white')
for i, im in enumerate(ims): sheet.paste(im, ((i % 4) * 256, (i // 4) * 256))
sheet.save('data/l1/contact_sheet.png')"
```

---

## 8. Evaluate models

### `src/vtf/harness/evaluate.py`

Two clients work today without API credits: Claude through the Agent SDK (your login; the model opens the image with the Read tool) and a local open-weight model through Ollama. A `--blind` flag sends the question without the image, which is the vision-dependence baseline.

```python
"""Evaluation runner. Clients share one method: answer(image_path | None, question) -> str.

  python -m vtf.harness.evaluate --data data/pilot --client claude_sdk --model sonnet --limit 30
  python -m vtf.harness.evaluate --data data/pilot --client ollama --model <vision-model-name>
  python -m vtf.harness.evaluate --data data/pilot --client claude_sdk --blind   # no image
  python -m vtf.harness.evaluate --data data/pilot --client claude_sdk --model claude-opus-5-5 --effort low
"""
from __future__ import annotations

import argparse
import asyncio
import base64
import collections
import json
from pathlib import Path

import httpx
from dotenv import load_dotenv
from claude_agent_sdk import ClaudeAgentOptions, ResultMessage, query

from vtf.harness.score import score


load_dotenv()  # the SDK does not read .env by itself


class ClaudeSDKClient:
    """Uses your Claude login through the Agent SDK. The model views the image with the Read tool.
    This measures Claude inside an agent harness; say so when you report results."""

    def __init__(self, model: str, effort: str | None = None):
        self.model, self.effort = model, effort  # None = the model's own default effort

    async def answer(self, image: Path | None, question: str) -> str:
        if image is None:
            prompt, tools = f"{question}\n(You cannot see the image. Give your best guess.)", []
        else:
            prompt, tools = f"Use the Read tool to view {image.resolve()}, then answer.\n{question}", ["Read"]
        opts = ClaudeAgentOptions(model=self.model, effort=self.effort, tools=tools,
                                  allowed_tools=tools, max_turns=4,
                                  system_prompt="You answer questions about images. Do not modify files.")
        async for m in query(prompt=prompt, options=opts):
            if isinstance(m, ResultMessage):
                return m.result or ""
        return ""


class OllamaClient:
    """Local open-weight vision model served by Ollama (http://localhost:11434)."""

    def __init__(self, model: str, effort: str | None = None):
        self.model = model  # effort does not apply to Ollama models

    async def answer(self, image: Path | None, question: str) -> str:
        msg = {"role": "user", "content": question}
        if image is not None:
            msg["images"] = [base64.b64encode(image.read_bytes()).decode()]
        async with httpx.AsyncClient(timeout=300) as c:
            r = await c.post("http://localhost:11434/api/chat",
                             json={"model": self.model, "messages": [msg], "stream": False})
        return r.json()["message"]["content"]


CLIENTS = {"claude_sdk": ClaudeSDKClient, "ollama": OllamaClient}


async def run(data: Path, client_name: str, model: str, limit: int, blind: bool,
              effort: str | None = None) -> None:
    client = CLIENTS[client_name](model, effort)
    tasks = [json.loads(line) for line in open(data / "tasks.jsonl")][:limit]
    tag = f"{client_name}-{model}-{effort or 'default'}{'-blind' if blind else ''}".replace("/", "_")
    out = data / f"results-{tag}.jsonl"
    done = {json.loads(line)["task_id"] for line in open(out)} if out.exists() else set()
    by_family = collections.defaultdict(list)
    with open(out, "a") as f:
        for t in tasks:
            if t["task_id"] in done:  # cache: reruns cost nothing
                continue
            img = None if blind else data / t["image"]
            pred = await client.answer(img, t["question"])
            s = score(t, pred)
            f.write(json.dumps({"task_id": t["task_id"], "family": t["family"],
                                "level": t["provenance"]["level"], "prediction": pred, **s}) + "\n")
    for line in open(out):
        r = json.loads(line)
        by_family[r["family"]].append(r["correct"])
    for fam, xs in by_family.items():
        print(f"{tag:40s} {fam:16s} acc={sum(xs) / len(xs):.2f} (n={len(xs)})")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--data", default="data/pilot")
    p.add_argument("--client", default="claude_sdk", choices=list(CLIENTS))
    p.add_argument("--model", default="sonnet")
    p.add_argument("--limit", type=int, default=30)
    p.add_argument("--blind", action="store_true")
    p.add_argument("--effort", choices=["low", "medium", "high", "xhigh", "max"], default=None,
                   help="Claude only. Omit to use the model's default and report it as 'default'.")
    a = p.parse_args()
    asyncio.run(run(Path(a.data), a.client, a.model, a.limit, a.blind, a.effort))
```

```bash
uv run python -m vtf.harness.evaluate --data data/l1 --client claude_sdk --model sonnet --limit 30
uv run python -m vtf.harness.evaluate --data data/l1 --client claude_sdk --model sonnet --limit 30 --blind
ollama pull <a vision model>       # then:
uv run python -m vtf.harness.evaluate --data data/l1 --client ollama --model <that model> --limit 30

# Effort sweep for Claude Opus 5.5 as an evaluated model (headline at the default, sweep on a subset)
uv run python -m vtf.harness.evaluate --data data/l1 --client claude_sdk --model claude-opus-5-5 --limit 60
uv run python -m vtf.harness.evaluate --data data/l1 --client claude_sdk --model claude-opus-5-5 --effort low  --limit 30
uv run python -m vtf.harness.evaluate --data data/l1 --client claude_sdk --model claude-opus-5-5 --effort high --limit 30
```

Notes:

- Results are cached in `data/<set>/results-<client>-<model>-<effort>.jsonl`; reruns skip answered tasks. Omitting `--effort` uses the model's default and is labelled `default`.
- The Agent SDK client measures Claude inside an agent harness (system prompt plus a Read tool), not the raw API. Say so in the report; switch to a direct API client when credits arrive.
- To add OpenAI, Gemini or the Anthropic API later, write a class with the same `async answer(image, question) -> str` method and add it to `CLIENTS`.

---

## 9. The agent layer

### 9.1 Custom tools: `src/vtf/agents/tools.py`

Research tools run in-process as an SDK MCP server. `fetch_source` saves raw text so that quotes can be checked by plain string matching. The built-in WebFetch tool returns a model's summary of a page, so it is not used as evidence.

```python
"""Custom tools for the research agents, served in-process to the Claude Agent SDK."""
from __future__ import annotations

import json
import re
import subprocess
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any

import httpx
from claude_agent_sdk import create_sdk_mcp_server, tool

SOURCES_DIR = Path("runs/current/sources")


def _text(t: str) -> dict[str, Any]:
    return {"content": [{"type": "text", "text": t}]}


@tool("arxiv_search", "Search arXiv. Returns title, id, year, abstract for each hit.",
      {"query": str, "max_results": int})
async def arxiv_search(args: dict[str, Any]) -> dict[str, Any]:
    async with httpx.AsyncClient(timeout=30) as c:
        r = await c.get("https://export.arxiv.org/api/query",
                        params={"search_query": f"all:{args['query']}",
                                "max_results": args.get("max_results", 10)})
    ns = {"a": "http://www.w3.org/2005/Atom"}
    hits = [{"title": " ".join(e.findtext("a:title", "", ns).split()),
             "id": e.findtext("a:id", "", ns), "published": e.findtext("a:published", "", ns)[:10],
             "abstract": " ".join(e.findtext("a:summary", "", ns).split())[:800]}
            for e in ET.fromstring(r.text).findall("a:entry", ns)]
    return _text(json.dumps(hits, indent=1))


@tool("s2_search", "Search Semantic Scholar. Returns title, year, citations, url, abstract.",
      {"query": str, "limit": int})
async def s2_search(args: dict[str, Any]) -> dict[str, Any]:
    async with httpx.AsyncClient(timeout=30) as c:
        r = await c.get("https://api.semanticscholar.org/graph/v1/paper/search",
                        params={"query": args["query"], "limit": args.get("limit", 10),
                                "fields": "title,year,citationCount,url,abstract,externalIds"})
    return _text(r.text[:20000])


@tool("hf_dataset_search", "Search Hugging Face Hub datasets by keyword.", {"query": str})
async def hf_dataset_search(args: dict[str, Any]) -> dict[str, Any]:
    from huggingface_hub import HfApi
    ids = [d.id for d in HfApi().list_datasets(search=args["query"], limit=20)]
    return _text(json.dumps(ids))


@tool("fetch_source", "Download a paper or page as raw text and save it for quote checking. "
      "Use for every source you will cite. Returns the saved path and the first 3000 chars.",
      {"url": str, "slug": str})
async def fetch_source(args: dict[str, Any]) -> dict[str, Any]:
    SOURCES_DIR.mkdir(parents=True, exist_ok=True)
    async with httpx.AsyncClient(timeout=60, follow_redirects=True) as c:
        r = await c.get(args["url"])
    if "pdf" in r.headers.get("content-type", ""):
        import io
        from pypdf import PdfReader
        text = "\n".join(p.extract_text() or "" for p in PdfReader(io.BytesIO(r.content)).pages)
    else:
        from bs4 import BeautifulSoup
        text = BeautifulSoup(r.text, "html.parser").get_text(" ")
    path = SOURCES_DIR / f"{args['slug']}.txt"
    path.write_text(text)
    return _text(f"saved: {path}\n\n{text[:3000]}")


def _norm(s: str) -> str:
    return re.sub(r"\s+", " ", s).strip().lower()


def quote_check(source_path: str, quotes: list[str]) -> dict[str, bool]:
    """Deterministic: does each quoted span literally appear in the saved source?"""
    hay = _norm(Path(source_path).read_text())
    return {q: _norm(q) in hay for q in quotes}


@tool("run_contract_tests", "Run the contract tests for a generator package and return the report.",
      {"test_path": str})
async def run_contract_tests(args: dict[str, Any]) -> dict[str, Any]:
    p = subprocess.run(["python", "-m", "pytest", "-q", args["test_path"]],
                       capture_output=True, text=True, timeout=900)
    return _text(f"exit={p.returncode}\n{p.stdout[-6000:]}\n{p.stderr[-2000:]}")


research_server = create_sdk_mcp_server(
    name="research", version="0.1.0",
    tools=[arxiv_search, s2_search, hf_dataset_search, fetch_source])
build_server = create_sdk_mcp_server(name="build", version="0.1.0", tools=[run_contract_tests])
```

### 9.2 Orchestrator: `src/vtf/agents/orchestrator.py`

Python owns the workflow and the checkpoints; each stage is one `query()` call with narrow tools, a spend cap, and a model and effort level taken from the `ROLES` table (section 9.6). Subagents (`scout`, `reader`, `critic`) are defined once and called by name from stage prompts.

```python
"""Stage-by-stage orchestrator. Python owns the workflow and the checkpoints; agents do one stage each.

Usage:  python -m vtf.agents.orchestrator "create a dataset for me to recognise meters"
"""
from __future__ import annotations

import asyncio
import datetime as dt
import importlib
import json
import subprocess
import sys
from pathlib import Path

from dotenv import load_dotenv
from claude_agent_sdk import AgentDefinition, ClaudeAgentOptions, ResultMessage, query

from vtf.agents import tools as T
from vtf.generators import registry as REG
from vtf.harness.build import build

load_dotenv()  # the SDK does not read .env by itself

OPUS, SONNET, HAIKU = "claude-opus-5-5", "claude-sonnet-5-5", "claude-haiku-5-5"

# Model and effort per role. Opus 5.5 defaults to medium effort, which Anthropic recommends as the
# starting point for agent work. Raise effort only where a mistake is costly and easy to overlook.
ROLES = {
    "intake":   (OPUS, "low"),      # restructures one request; checkpoint 1 catches mistakes
    "research": (SONNET, "low"),    # main loop only dispatches the scout and the readers
    "scout":    (HAIKU, "low"),     # search and ranking
    "reader":   (OPUS, "medium"),   # careful extraction; quote_check catches bad quotes. SONNET saves usage
    "designer": (OPUS, "high"),     # decisions shape every task downstream
    "critic":   (OPUS, "xhigh"),    # its whole job is finding what others overlook
    "builder":  (OPUS, "medium"),   # escalates along BUILD_EFFORT_LADDER when tests keep failing
}
BUILD_EFFORT_LADDER = ["medium", "medium", "high"]

RULES = """You are part of a visual task factory. Hard rules:
- Never write a reference answer by hand. Answers come only from executing question programs on a scene spec.
- Every claim about prior work needs a verbatim quote copied from a source saved with fetch_source.
- Write outputs only inside the run directory you are given, or inside src/vtf/generators and tests when building.
- Never use em-dashes in anything you write."""

CARD_SCHEMA = """{"source": {"title", "url", "year", "code_url", "licence"},
 "image_family", "image_source": "synthetic|real|mixed",
 "rendering": {"backend": [], "assets": [], "params": []},
 "questions": {"generation", "families": [], "count"},
 "answers": {"derivation", "metric"},
 "verification": {"human_audit", "blind_baseline", "other"},
 "results": {"best_model", "human", "failure_modes": []},
 "reuse": {"what_to_borrow", "gaps"},
 "source_text_path": "runs/<id>/sources/<slug>.txt",
 "evidence": [{"field", "quote", "location"}]}"""

AGENTS = {
    "scout": AgentDefinition(
        description="Finds papers, datasets and repos relevant to a task brief.",
        prompt="You find prior art for building a synthetic visual QA dataset. Expand the query "
               "with synonyms, search arXiv, Semantic Scholar and Hugging Face, and rank by "
               "relevance, recency, code availability and citations. Output JSON only.",
        tools=["mcp__research__arxiv_search", "mcp__research__s2_search",
               "mcp__research__hf_dataset_search", "WebSearch", "Write"],
        model=ROLES["scout"][0], effort=ROLES["scout"][1]),
    "reader": AgentDefinition(
        description="Reads ONE source and writes one benchmark card with verbatim quotes.",
        prompt="You read one paper or repo. First call fetch_source to save its raw text. Then "
               f"fill this card as JSON: {CARD_SCHEMA}. Every non-empty field must have an "
               "evidence entry whose quote is copied character for character from the saved text.",
        tools=["mcp__research__fetch_source", "Read", "Write"],
        model=ROLES["reader"][0], effort=ROLES["reader"][1]),
    "critic": AgentDefinition(
        description="Adversarial reviewer of a task design. Tries to break it.",
        prompt="Find ways the design could yield wrong answers, ambiguous questions, images "
               "without enough evidence, questions answerable without the image, or licence "
               "problems. Be specific; propose fixes.",
        tools=["Read", "Write"],
        model=ROLES["critic"][0], effort=ROLES["critic"][1]),
}


async def run_stage(name: str, prompt: str, run_dir: Path, *, role: str, allowed: list[str],
                    budget: float = 3.0, effort: str | None = None) -> ResultMessage | None:
    model, default_effort = ROLES[role]
    effort = effort or default_effort
    opts = ClaudeAgentOptions(
        cwd=str(Path.cwd()), model=model, effort=effort, agents=AGENTS, allowed_tools=allowed,
        mcp_servers={"research": T.research_server, "build": T.build_server},
        permission_mode="acceptEdits", max_budget_usd=budget,
        system_prompt={"type": "preset", "preset": "claude_code", "append": RULES})
    with open(run_dir / f"{name}.log", "w") as log:
        async for m in query(prompt=prompt, options=opts):
            log.write(repr(m) + "\n")
            if isinstance(m, ResultMessage):
                print(f"[{name}] {model} @ {effort}: {m.subtype}, turns={m.num_turns}, "
                      f"est. cost ${m.total_cost_usd}")
                return m
    return None


def checkpoint(what: str, path: Path) -> None:
    print(f"\n=== CHECKPOINT: {what} ===\nReview {path}")
    if input("Approve and continue? [y/N] ").strip().lower() != "y":
        sys.exit("Stopped at checkpoint. Edit the file, then rerun.")


def contract_tests_pass() -> tuple[bool, str]:
    p = subprocess.run([sys.executable, "-m", "pytest", "-q", "tests"],
                       capture_output=True, text=True, timeout=900)
    return p.returncode == 0, p.stdout[-4000:]


async def build_with_escalation(prompt: str, run_dir: Path) -> bool:
    """Write a generator, raising effort only if the contract tests keep failing."""
    feedback = ""
    for attempt, effort in enumerate(BUILD_EFFORT_LADDER, 1):
        await run_stage(f"build-{attempt}", prompt + feedback, run_dir, role="builder",
                        effort=effort, budget=8.0,
                        allowed=["Read", "Write", "Edit", "Glob", "Grep",
                                 "mcp__build__run_contract_tests"])
        ok, report = contract_tests_pass()  # checked by us, not taken on the agent's word
        if ok:
            return True
        feedback = f"\n\nThe contract tests still fail. Fix them. Last report:\n{report}"
    return False


def verify_cards(run_dir: Path) -> dict:
    report = {}
    for card_path in sorted((run_dir / "cards").glob("*.json")):
        card = json.loads(card_path.read_text())
        quotes = [e["quote"] for e in card.get("evidence", [])]
        found = T.quote_check(card["source_text_path"], quotes) if quotes else {}
        report[card_path.stem] = {"quotes": len(quotes), "verified": sum(found.values()),
                                  "unverified": [q for q, ok in found.items() if not ok]}
    (run_dir / "cards_verification.json").write_text(json.dumps(report, indent=2))
    return report


async def main(request: str) -> None:
    run_id = dt.datetime.now().strftime("%Y%m%d-%H%M%S")
    run_dir = Path("runs") / run_id
    (run_dir / "cards").mkdir(parents=True)
    T.SOURCES_DIR = run_dir / "sources"

    # 1 Understand
    await run_stage("intake", f"Request: {request!r}. Write {run_dir}/brief.json with keys: "
                    "request, purpose (evaluate|train), domain, skills, answer_types, realism, "
                    "size {pilot, full}, constraints, models_to_test. Ask nothing; state assumptions "
                    "in an 'assumptions' list.", run_dir, role="intake", allowed=["Read", "Write"])
    checkpoint("brief", run_dir / "brief.json")

    # 2 Research
    await run_stage("research", f"Read {run_dir}/brief.json. Use the scout agent to write "
                    f"{run_dir}/sources.json (top 12 candidates). Then run one reader agent per "
                    f"top-8 source, in parallel, each writing {run_dir}/cards/<slug>.json.",
                    run_dir, role="research", budget=6.0,
                    allowed=["Read", "Write", "Agent", "WebSearch", "mcp__research__*"])
    print(json.dumps(verify_cards(run_dir), indent=1))

    # 3 Design
    await run_stage("design", f"Read {run_dir}/brief.json, the cards in {run_dir}/cards and "
                    f"{run_dir}/cards_verification.json (ignore unverified claims). Existing "
                    f"generators: {list(REG.REGISTRY)}. Write {run_dir}/design.md and "
                    f"{run_dir}/design.json with: reuse_generator (name or null), backend, "
                    "question_families (name, skill, answer_type, program description, tolerance "
                    "rule), knobs (name, kind, levels), gates, novelty_vs_prior_art. Then ask the "
                    f"critic agent to review it into {run_dir}/review.md and revise the design.",
                    run_dir, role="designer", budget=4.0,
                    allowed=["Read", "Write", "Edit", "Agent"])
    checkpoint("design", run_dir / "design.md")

    # 4 Build (reuse first, write code only if needed)
    design = json.loads((run_dir / "design.json").read_text())
    name = design.get("reuse_generator")
    if name not in REG.REGISTRY:
        prompt = (f"Implement the generator in {run_dir}/design.json as "
                  "src/vtf/generators/<name>/generator.py, following the TaskGenerator contract in "
                  "src/vtf/core/contract.py and the gauge generator as a pattern. Write "
                  "tests/test_<name>_contract.py mirroring tests/test_gauge_contract.py. Call "
                  "run_contract_tests until they pass, then register it in "
                  "src/vtf/generators/registry.py and add "
                  f"\"generator_name\": \"<name>\" to {run_dir}/design.json.")
        if not await build_with_escalation(prompt, run_dir):
            sys.exit(f"Build failed after {len(BUILD_EFFORT_LADDER)} attempts; "
                     f"see {run_dir}/build-*.log")
        name = json.loads((run_dir / "design.json").read_text()).get("generator_name", name)

    # 5 Verify (pure code, no model in this path)
    importlib.reload(REG)  # pick up a generator the build agent just registered
    stats = build(REG.get_generator(name), n=200, seed0=10_000, level=1, out=run_dir / "pilot")
    print("pilot build:", stats)
    checkpoint("verified pilot sample", run_dir / "pilot")


if __name__ == "__main__":
    asyncio.run(main(" ".join(sys.argv[1:]) or "create a dataset for me to recognise meters"))
```

### 9.3 Smoke test: `scripts/smoke_test.py`

```python
"""Check which credential the Agent SDK will use, then make one tiny call."""
import asyncio
import os

from dotenv import load_dotenv
from claude_agent_sdk import ClaudeAgentOptions, ResultMessage, query

load_dotenv()

if os.getenv("ANTHROPIC_API_KEY"):
    print("ANTHROPIC_API_KEY is set: usage bills to that Console key (it outranks your subscription).")
elif os.getenv("CLAUDE_CODE_OAUTH_TOKEN"):
    print("Using CLAUDE_CODE_OAUTH_TOKEN: usage draws from your Claude subscription.")
else:
    print("No key or token in env: falling back to your `claude` login, if any.")


async def main():
    async for m in query(prompt="Reply with exactly: OK",
                         options=ClaudeAgentOptions(model="haiku", tools=[], max_turns=1)):
        if isinstance(m, ResultMessage):
            print("result:", m.result, "| subtype:", m.subtype)


asyncio.run(main())
```

### 9.4 Run it

```bash
uv run python scripts/smoke_test.py
uv run python -m vtf.agents.orchestrator "create a dataset for me to recognise meters"
```

What lands in `runs/<timestamp>/`: `brief.json`, `sources.json`, `sources/*.txt`, `cards/*.json`, `cards_verification.json`, `design.md`, `design.json`, `review.md`, `pilot/`, and a `.log` per stage. For the meters request the designer should choose `reuse_generator: "analog_gauge"`, so no code is written and the build stage is skipped.

### 9.5 Agent roster (for reference)

| Agent | Where | Model | Effort | Tools |
| --- | --- | --- | --- | --- |
| Intake | stage 1 | claude-opus-5-5 | low | Read, Write |
| Research loop | stage 2 | claude-sonnet-5-5 | low | Agent, Read, Write, research tools |
| Scout | subagent | claude-haiku-5-5 | low | arxiv_search, s2_search, hf_dataset_search, WebSearch, Write |
| Reader | subagent, parallel | claude-opus-5-5 | medium | fetch_source, Read, Write |
| Designer | stage 3 | claude-opus-5-5 | high | Read, Write, Edit, Agent |
| Critic | subagent | claude-opus-5-5 | xhigh | Read, Write |
| Generator engineer | stage 4 | claude-opus-5-5 | medium, medium, then high | Read, Write, Edit, Glob, Grep, run_contract_tests |
| Verifier | stage 5 | none: pure code | none | build harness and domain checks |

### 9.6 Effort levels for Claude Opus 5.5

Opus 5.5 defaults to **medium** effort, and Anthropic's guidance is to start most agent workloads there. The rule used in `ROLES` is: stay at medium, drop to low where the work is simple and a checkpoint or deterministic check sits right after it, and raise effort only where a mistake is costly and easy to overlook.

| Role | Effort | Reason |
| --- | --- | --- |
| Intake | low | Restructures one request; you approve the brief at checkpoint 1 |
| Scout | low (on Haiku) | Search and ranking |
| Reader | medium | Careful extraction; `quote_check` catches fabricated quotes deterministically |
| Designer | high | Its choices (families, tolerances, ambiguity guards) shape every task downstream |
| Critic | xhigh | Its job is to find the cases everyone else overlooks |
| Generator engineer | medium, escalating to high | Opus 5.5 is strong at multistep coding at medium; `build_with_escalation` retries at medium once, then at high, and Python (not the agent) decides whether the contract tests passed |

Notes:

- Effort is set per stage with `ClaudeAgentOptions(effort=...)` and per subagent with `AgentDefinition(effort=...)`. Change the whole policy in one place: the `ROLES` dict.
- Higher effort means more thinking, which uses more of your subscription limits now and is billed as output tokens once you are on API credits.
- **When Opus 5.5 is an evaluated model**, effort is an experimental factor, not a build setting: report the headline at the default, sweep low and high on a subset (section 8), and always state the effort level next to the score.

### `tests/test_orchestrator_config.py`

```python
import asyncio

from vtf.agents import orchestrator as O

LEVELS = {"low", "medium", "high", "xhigh", "max"}


def test_roles_have_valid_models_and_efforts():
    for role, (model, effort) in O.ROLES.items():
        assert model.startswith("claude-") and effort in LEVELS, role
    assert O.ROLES["critic"][1] == "xhigh" and O.ROLES["designer"][1] == "high"
    assert O.AGENTS["critic"].effort == "xhigh" and O.AGENTS["scout"].effort == "low"


def test_build_escalates_effort_only_after_failures(monkeypatch, tmp_path):
    calls, results = [], iter([(False, "1 failed"), (False, "1 failed"), (True, "ok")])

    async def fake_stage(name, prompt, run_dir, *, role, allowed, budget=3.0, effort=None):
        calls.append((name, effort, "still fail" in prompt))

    monkeypatch.setattr(O, "run_stage", fake_stage)
    monkeypatch.setattr(O, "contract_tests_pass", lambda: next(results))
    assert asyncio.run(O.build_with_escalation("build it", tmp_path))
    assert calls == [("build-1", "medium", False), ("build-2", "medium", True), ("build-3", "high", True)]
```

---

## 10. Build plan by phase

### Phase 0: factory core (this guide)

- [ ] Repo created, `uv sync`, 14 tests pass
- [ ] Pilot sets built at levels 0, 1, 2 with gate reports
- [ ] Contact sheet looks right to a human

### Phase 1: make the gauge benchmark strong (the hackathon core)

- [ ] **Panels:** a compositor that places 2 to 6 gauges on a panel background with labels; spec becomes a list of instruments
- [ ] **New families:** compare (which is highest), difference between two gauges, count out-of-band, spatial reference ("the gauge below P-101"), abstain (needle hidden by an occluder, answer "cannot be determined")
- [ ] **Nuisance knobs:** tilt via a homography stored in `aux`, glare blobs, low light, partial occlusion; the needle check maps points through the stored homography
- [ ] **Second domain check:** OCR on dial numerals and labels (Tesseract) to prove legibility
- [ ] **Blind baseline report:** per-family accuracy without the image versus chance
- [ ] **Human audit:** export 100 to 200 stratified tasks to CSV or Label Studio; two people answer; report accuracy and agreement
- [ ] **Analysis:** capability curves per knob, prediction histograms (round-number bias), error taxonomy, abstention rate
- [ ] **Dataset card:** intended use, generator version, seeds, licences, limitations

### Phase 2: research agents live

- [ ] Smoke test passes on your login
- [ ] Scout plus readers produce at least 6 cards for "meters"
- [ ] `cards_verification.json` shows at least 90% of quotes verified; unverified fields ignored by the designer

### Phase 3: design and reuse path

- [ ] Designer writes `design.json` that selects `analog_gauge` and adds the panel families
- [ ] Critic review is saved and acted on
- [ ] Pilot of 200 tasks built automatically after checkpoint 2

### Phase 4: synthesis path for a second 2D domain (generality proof)

- [ ] Request: "create a dataset to read values from bar charts with log axes"
- [ ] Build stage writes `src/vtf/generators/<name>/` and tests until `run_contract_tests` passes
- [ ] Generator registered; pilot built; contact sheet reviewed

### Phase 5: 3D and calibration (after the hackathon)

- [ ] Blender tier: prototype one panel scene with Blender MCP, then freeze it as a headless script; masks give occlusion and visibility
- [ ] Asset scout with a licence manifest (Poly Haven is CC0; Objaverse licences vary per object)
- [ ] Calibrator loop: pilot-evaluate, then move knob ranges so levels L1 to L4 span easy to very hard

---

## 11. Priorities for the hackathon

| Priority | Item | Why judges care |
| --- | --- | --- |
| Must | Phase 0 and the panel families from phase 1 | Practical task, exact answers |
| Must | Domain check, ambiguity guards, blind baseline | Answers validated independently of the model |
| Must | Evaluation of at least 2 models plus blind and human baselines | Strengths and weaknesses, with a ceiling |
| Should | Capability curves and error taxonomy | Turns scores into findings |
| Should | Research agents producing quote-checked cards | Shows the system is grounded in prior work |
| Could | Synthesis path for a second domain | Shows generality |
| Later | Blender tier, calibrator | Realism and difficulty control at scale |

---

## 12. Demo video script (about 3 minutes, for the credits application)

| Time | Show | Say |
| --- | --- | --- |
| 0:00 to 0:20 | A real plant panel photo, then a model misreading a gauge | "Frontier models still misread analog instruments. Errors here mean missed alarms." |
| 0:20 to 0:45 | Terminal: `orchestrator "create a dataset for me to recognise meters"`; brief.json; checkpoint | "One request. The intake agent writes a brief and I approve it." |
| 0:45 to 1:15 | `cards/` and `cards_verification.json` | "Research agents read MeasureBench, InSituMeasure and others. Every claim is backed by a quote that is checked by string match." |
| 1:15 to 1:40 | `design.md`, `review.md`, checkpoint | "The designer reuses our gauge generator and adds panel-level decisions. A critic from a different model tries to break the design." |
| 1:40 to 2:10 | Pilot build output, contact sheet, one task JSON | "Answers come from programs, never from a model. Each image is re-measured with OpenCV; failures are dropped." |
| 2:10 to 2:45 | Evaluation table: model vs blind vs human | "Here is where models fail: fine graduations, needles between ticks, and guessing when the needle is hidden." |
| 2:45 to 3:00 | Architecture diagram | "With API credits we scale this to new domains and run every frontier model." |

Record the research stage once ahead of time and replay its outputs; run the build and evaluation live on a small set.

---

## 13. Evaluation and reporting checklist

- [ ] Fixed prompts per family; answer line required; parse failures counted separately
- [ ] Model ID and effort level reported for every Claude result; effort sweep (low, default, high) on a subset
- [ ] At least 3 repeats on a 10% subset to measure run-to-run variance
- [ ] Bootstrap 95% confidence intervals on headline numbers
- [ ] Blind baseline next to chance, per family
- [ ] Human accuracy per level from the audit
- [ ] Worst-case accuracy across seed variants (DynaMath style) once variant sets exist
- [ ] Disclose: models used to build (Claude) versus models evaluated; Agent SDK harness versus raw API
- [ ] Held-out seed range for the official test split, never used for tuning

---

## 14. Guardrails

1. No model in the answer path. Answers come from `Family.program(spec)` only.
2. Every image is re-measured by a domain check; failures are dropped, never hand-fixed.
3. Nuisance parameters never change answers (tested).
4. Prior-art claims need verbatim quotes from saved text (checked by `quote_check`).
5. Agent-written code only lands in `src/vtf/generators` and `tests`, and must pass contract tests before registration.
6. Spend caps on every stage (`max_budget_usd`); cache everything.
7. No realistic identity documents, cheques, real faces or weapons as domains.
8. Keep the test split's seeds private if the set is used as a benchmark.

---

## 15. Troubleshooting

| Symptom | Fix |
| --- | --- |
| `Not logged in` or `Invalid API key` from the SDK | Run `claude setup-token`, put the token in `.env`, rerun `scripts/smoke_test.py`. The SDK does not read `.env` by itself; the scripts call `load_dotenv()` |
| Usage billed to a key instead of your plan | `ANTHROPIC_API_KEY` is set somewhere (shell, `.env`, CI). Remove it |
| `load_default() got an unexpected keyword argument 'size'` | Pillow is older than 10.1; `uv sync` installs a newer one |
| `needle_recovered` failures after editing the renderer | The renderer drew something the check did not expect, such as text or a tail inside the 0.15R to 0.55R ring. Fix the render, do not loosen the threshold |
| Ollama `Connection refused` | Start it with `ollama serve`, and pull a vision-capable model |
| Agent never delegates to a subagent | Name the subagent in the stage prompt ("use the scout agent") and include `Agent` in `allowed_tools` |
| Subscription limits hit mid-run | Lower `--limit`, set the reader role to `SONNET` in `ROLES`, keep xhigh only on the critic, and rerun: results and cards are cached on disk |
| `Build failed after 3 attempts` | Read `runs/<id>/build-*.log`; tighten the design or simplify the generator, then rerun. Do not add more high-effort rounds by default |

---

## 16. References

Benchmarks and methods

- CLEVR: https://arxiv.org/pdf/1612.06890.pdf
- VQAv2: https://arxiv.org/html/1612.00837
- GQA: https://cs.stanford.edu/people/dorarad/gqa/about.html
- ChartQA: https://arxiv.org/pdf/2203.10244.pdf and ChartQAPro: https://arxiv.org/html/2504.05506v2
- MeasureBench: https://arxiv.org/html/2510.26865v1
- InSituMeasure: https://arxiv.org/pdf/2609.04014
- DynaMath: https://arxiv.org/html/2411.00836v2
- BlindTest: https://arxiv.org/html/2407.06581v4
- MMStar: https://arxiv.org/html/2403.20330v2
- Task Me Anything: https://arxiv.org/html/2406.11775v2
- CoSyn: https://arxiv.org/abs/2502.14846
- Reasoning Gym: https://arxiv.org/html/2505.24760v2

Agentic generation and 3D

- AutoBencher: https://arxiv.org/html/2407.08351v2
- BenchAgents: https://arxiv.org/pdf/2410.22584
- AutoBench-V: https://arxiv.org/pdf/2410.21259
- SceneCraft: https://arxiv.org/abs/2403.01248v1
- LL3M: https://arxiv.org/abs/2508.08228v1
- PaperQA2: https://www.arxiv.org/pdf/2409.13740
- blender-mcp: https://github.com/ahujasid/blender-mcp
- Infinigen Indoors: https://arxiv.org/html/2406.11824v1
- Poly Haven FAQ (CC0): https://polyhaven.com/faq
- Objaverse licences: https://huggingface.co/datasets/allenai/objaverse/blob/main/README.md

Claude Agent SDK and authentication

- Agent SDK overview: https://code.claude.com/docs/en/agent-sdk/overview
- Quickstart: https://code.claude.com/docs/en/agent-sdk/quickstart
- Subagents: https://code.claude.com/docs/en/agent-sdk/subagents
- Custom tools: https://code.claude.com/docs/en/agent-sdk/custom-tools
- Authentication and precedence: https://code.claude.com/docs/en/authentication
- Legal and compliance (credential use): https://code.claude.com/docs/en/legal-and-compliance
- Use the Agent SDK with your Claude plan: https://support.claude.com/en/articles/15036540-use-the-claude-agent-sdk-with-your-claude-plan
- Monthly API credits for Max, Ultra and Team: https://support.claude.com/en/articles/17154008-monthly-api-credits-for-max-ultra-and-team-plans

Effort levels

- Effort parameter: https://platform.claude.com/docs/en/build-with-claude/effort
- Prompting Claude Opus 5.5 (calibrate effort): https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/prompting-claude-opus-5-5
- Optimizing for cost and intelligence: https://platform.claude.com/docs/en/about-claude/models/optimizing-for-cost-and-intelligence
- Claude Code model configuration (effort per subagent): https://code.claude.com/docs/en/model-config
- Agent SDK agent loop (effort option): https://code.claude.com/docs/en/agent-sdk/agent-loop
