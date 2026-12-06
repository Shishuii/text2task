"""Data helpers shared by the dashboard pages (no page layout here)."""
from __future__ import annotations

import collections
import datetime as dt
import json
import re
import sys
from pathlib import Path

import streamlit as st

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from vtf.generators.library import card  # noqa: E402
from vtf.generators.registry import REGISTRY, get_generator  # noqa: E402

DATA = ROOT / "data"
SAMPLES = DATA / "server_samples"
LOCAL_LIB = DATA / "library"          # local build-all output (2D generators)
UI_RUNS = DATA / "ui_runs"
REVIEWS = DATA / "reviews"
PY = sys.executable

STAGES = ["Describe the need", "Choose a generator", "Set difficulty", "Build and verify",
          "Review samples", "Evaluate a model"]
FRIENDLY = {"analog_gauge": "Analog gauge", "gauge_panel": "Instrument panel",
            "gauge_3d": "Photoreal gauge (3D)", "log_bar_chart": "Log-scale bar chart",
            "analog_clock": "Analog clock", "dial_meter": "Dial electricity meter",
            "thermometer": "Thermometer (C and F)", "measuring_cylinder": "Measuring cylinder",
            "chart_bar": "Bar chart", "chart_line": "Line chart (multi-series)",
            "chart_scatter": "Scatter plot (grouped)",
            "chart_grouped_bar": "Grouped bar chart", "chart_stacked_bar": "Stacked bar chart",
            "chart_pie": "Pie chart"}
USE_CASES = {"meter reading": "Meter reading", "charts": "Charts"}
LEVEL_WORDS = {0: "Level 0, easy", 1: "Level 1, medium", 2: "Level 2, hard"}

# ---------------------------------------------------------------------------- data helpers

def friendly(name: str) -> str:
    return FRIENDLY.get(name, name.replace("_", " ").capitalize())


def tasks_file(d: Path) -> Path | None:
    for f in ("tasks.jsonl", "tasks_sample.jsonl"):
        if (d / f).exists():
            return d / f
    return None


@st.cache_data(show_spinner=False)
def find_datasets(_stamp: float) -> list[dict]:
    """Every folder under data/ that holds a task file, described for people."""
    out = []
    for f in sorted(DATA.rglob("tasks*.jsonl")):
        if f.name not in ("tasks.jsonl", "tasks_sample.jsonl") or "rejected" in f.parts:
            continue
        d = f.parent
        try:
            first = json.loads(f.open().readline())
        except (json.JSONDecodeError, OSError):
            continue
        prov = first["provenance"]
        n = sum(1 for _ in f.open())
        source = ("server sample" if SAMPLES in d.parents else
                  "built here" if UI_RUNS in d.parents else "local set")
        out.append({"path": str(d), "rel": str(d.relative_to(ROOT)), "generator": prov["generator"],
                    "level": prov["level"], "tasks": n, "source": source})
    return out


def data_stamp() -> float:
    return max((p.stat().st_mtime for p in DATA.rglob("tasks*.jsonl")), default=0.0)


def image_path(d: Path, img: str) -> Path | None:
    """Local file for a task's image. Sets scored on the cluster store absolute /data/... paths;
    those map to the local copy under data/. Returns None when no copy exists here."""
    p = Path(img)
    cands = [p] if p.is_absolute() else [d / p]
    if p.is_absolute() and p.parts[:2] == ("/", "data"):
        cands.append(DATA.joinpath(*p.parts[2:]))
    return next((c for c in cands if c.is_file()), None)


def show_image(where, d: Path, img: str) -> None:
    """st.image that tolerates a missing file (e.g. a cluster-only set) instead of raising."""
    p = image_path(d, img)
    if p is None:
        where.info(f"Image not on this machine: {img}")
    else:
        where.image(str(p), width="stretch")


def load_tasks(d: Path) -> list[dict]:
    f = tasks_file(d)
    return [json.loads(x) for x in f.open()] if f else []


def results_runs(d: Path) -> dict[str, list[dict]]:
    files = sorted(p for p in d.glob("results-*.jsonl") if "blind" not in p.stem)   # no-image runs are not shown
    return {p.stem.removeprefix("results-"): [json.loads(x) for x in p.open()] for p in files}


def run_label(tag: str) -> str:
    t = tag.replace("openai-Qwen_Qwen3-VL-30B-A3B-Instruct-FP8", "Qwen3-VL 30B (server)")
    t = t.replace("claude_sdk-claude-opus-5-5", "Claude Opus 5.5").replace("claude_sdk-sonnet",
                                                                           "Claude Sonnet")
    t = t.replace("-default", "")
    return t.replace("-blind", ", no image")


def fmt_answer(t: dict) -> str:
    a = t["answer"]
    if isinstance(a, list):
        v, u = a
        return f"{v:g} {u}".strip()
    return str(a)


def fmt_tol(t: dict) -> str:
    tol = t.get("tolerance") or 0
    if t["answer_type"] != "number_unit" or not isinstance(t["answer"], list) or tol < 1e-4:
        return "exact"
    return f"± {tol:.3g} {t['answer'][1]}".strip()


def check_lines(t: dict) -> str:
    rows = []
    for c in t.get("checks", []):
        det = c.get("detail") or {}
        extra = ""
        if "err_deg" in det:
            extra = f", off by {det['err_deg']:.2f}°"
        elif "contrast" in det:
            extra = f", contrast {det['contrast']:.0f}"
        mark = '<span class="pass">passed</span>' if c["passed"] else '<span class="fail">failed</span>'
        rows.append(f"{c['name'].replace('_', ' ')}: {mark}{extra}")
    return "<br>".join(rows)


def stage_scale(current: int) -> None:
    n = len(STAGES)
    cells = []
    for i, s in enumerate(STAGES):
        cls = "done" if i < current else "now" if i == current else "todo"
        cells.append(f'<div class="st {cls}"><div class="tick"></div>'
                     f'<div class="lab">{i + 1}. {s}</div></div>')
    left = f"calc({(current + 0.5) / n * 100:.3f}% - 7px)"
    st.markdown(f'<div class="scale" role="progressbar" aria-valuemin="1" aria-valuemax="{n}" '
                f'aria-valuenow="{current + 1}" aria-label="Stage {current + 1} of {n}: '
                f'{STAGES[current]}"><div class="track"></div>'
                f'<div class="needle" style="left:{left}"></div>'
                f'<div class="row">{"".join(cells)}</div></div>', unsafe_allow_html=True)


def review_path(dataset_rel: str) -> Path:
    return REVIEWS / (re.sub(r"[^A-Za-z0-9]+", "_", dataset_rel).strip("_") + ".jsonl")


def load_reviews(dataset_rel: str) -> dict[str, dict]:
    p = review_path(dataset_rel)
    latest = {}
    if p.exists():
        for line in p.open():
            r = json.loads(line)
            latest[r["image"]] = r
    return latest


def save_review(dataset_rel: str, image: str, verdict: str, note: str) -> None:
    REVIEWS.mkdir(parents=True, exist_ok=True)
    with review_path(dataset_rel).open("a") as f:
        f.write(json.dumps({"image": image, "verdict": verdict, "note": note,
                            "at": dt.datetime.now().isoformat(timespec="seconds")}) + "\n")


def pct(x: float | None) -> str:
    return "" if x is None else f"{x * 100:.0f}%"


def accuracy_table(d: Path) -> list[dict]:
    tasks = {t["task_id"]: t for t in load_tasks(d)}
    rows = []
    for tag, rs in results_runs(d).items():
        rs = [r for r in rs if r["task_id"] in tasks]
        if not rs:
            continue
        by = collections.defaultdict(list)
        for r in rs:
            by[r["family"]].append(r["correct"])
        row = {"Model": run_label(tag), "Questions": len(rs),
               "Overall": pct(sum(r["correct"] for r in rs) / len(rs))}
        row.update({f.replace("_", " "): pct(sum(x) / len(x)) for f, x in sorted(by.items())})
        rows.append(row)
    return rows


def calibrations() -> dict[str, dict]:  # not cached: new calibration files appear while running
    out = {}
    for p in [*SAMPLES.glob("*_calibration.json"), *LOCAL_LIB.glob("*_calibration.json")]:
        c = json.loads(p.read_text())
        out[c["generator"]] = c
    return out


def models_evaluated() -> set[str]:
    """Distinct models with at least one sighted run anywhere under data/."""
    return {run_label(p.stem.removeprefix("results-")) for p in DATA.rglob("results-*.jsonl")
            if "blind" not in p.stem}


def library_report() -> dict:
    """Build statistics per generator and level, from the server and from local builds."""
    out = {}
    for p in (SAMPLES / "library_build_report.json", LOCAL_LIB / "library_build_report.json"):
        if p.exists():
            out.update(json.loads(p.read_text()))
    return {k: v for k, v in out.items() if k.split("/")[0] in REGISTRY}


def sample_dir(name: str, lv: int) -> Path | None:
    for base in (SAMPLES, LOCAL_LIB):
        if (base / name / f"l{lv}" / "contact.png").exists():
            return base / name / f"l{lv}"
    return None
