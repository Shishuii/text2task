"""Text 2 Task dashboard (internal code name: Visual Task Factory).

    .venv/bin/streamlit run ui/app.py

Five places: Home (what this is and why it can be trusted), Projects (each benchmark as a folder,
opened stage by stage down to one image and its verification receipt), Build a dataset (a guided path
from a request to a reviewed, evaluated dataset), Generator library, and Results.
Reads data/ (local sets and data/server_samples), writes only to data/ui_runs and data/reviews.
"""
from __future__ import annotations

import collections
import datetime as dt
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path


import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import *  # noqa: E402,F401,F403
from common import ROOT, DATA, SAMPLES, LOCAL_LIB, UI_RUNS, REVIEWS, PY  # noqa: E402

st.set_page_config(page_title="Text 2 Task", layout="wide")

import projects  # noqa: E402
import theme  # noqa: E402

theme.apply()


def go(page: str, stage: int | None = None) -> None:
    st.session_state.page = page
    if stage is not None:
        st.session_state.stage = stage


# ---------------------------------------------------------------------------- pages

def page_overview() -> None:
    lib = library_report()
    kept = sum(v["kept"] for v in lib.values())
    req = sum(v["requested"] for v in lib.values())
    fams = {n: len(get_generator(n).families()) for n in REGISTRY}
    tasks = sum(v["kept"] * fams.get(k.split("/")[0], 0) for k, v in lib.items())
    cal = calibrations()

    left, right = st.columns([1.15, 1], gap="large")
    with left:
        st.markdown('<h1 style="font-size:3.4rem">Benchmarks with answers you can prove.</h1>',
                    unsafe_allow_html=True)
        st.markdown('<p class="lede">Every image is drawn from a spec. Every answer is computed '
                    'from that spec. Every image is measured again before it is kept. No one types '
                    'an answer, human or model.</p>', unsafe_allow_html=True)
        st.markdown(
            f'<div class="facts"><div><b>{len(REGISTRY)}</b><span>task generators</span></div>'
            f'<div><b>{tasks:,}</b><span>verified tasks built</span></div>'
            f'<div><b>{(kept / req * 100 if req else 0):.1f}%</b><span>of scenes passed every '
            f'check</span></div><div><b>{len(models_evaluated())}</b><span>models evaluated</span></div>'
            '</div>', unsafe_allow_html=True)
        b1, b2, _ = st.columns([1.3, 1.1, 0.6])
        b1.button("Open the projects", type="primary", on_click=go, args=("Projects",), width="stretch")
        b2.button("Build a dataset", on_click=go, args=("Build a dataset", 0), width="stretch")
    with right, st.container(key="hero"):
        sample = SAMPLES / "gauge_3d" / "l1"
        ts = load_tasks(sample) if sample.exists() else []
        t = next((x for x in ts if x["family"] == "read_value"), None)
        if t:
            st.image(str(sample / t["image"]), width="stretch")
            nr = next(c for c in t["checks"] if c["name"] == "needle_recovered")["detail"]
            st.markdown(
                f'<dl class="pkg"><dt>Question</dt><dd>{t["question"].split(" Finish")[0]}</dd>'
                f'<dt>Reference answer</dt><dd>{fmt_answer(t)} ({fmt_tol(t)})</dd>'
                f'<dt>How it was verified</dt><dd>Needle angle re-measured in the render: '
                f'{nr["found_deg"]:.2f}° against {nr["spec_deg"]:.2f}° in the specification.'
                f'</dd></dl>', unsafe_allow_html=True)

    st.markdown("## Why it is different")
    c1, c2 = st.columns(2, gap="large")
    with c1:
        st.markdown(
            "**Answers by construction.** Each question has a small program that computes the answer "
            "from the scene specification. Hand labelling and model labelling are never used.\n\n"
            "**Every image is re-checked.** Classical computer vision re-measures each image (needle "
            "angles, bar heights, hidden needles, tick spacing). A scene that fails is dropped, never "
            "patched.")
    with c2:
        st.markdown(
            "**No test leakage.** New seeds give a fresh, never-published test set on demand, while "
            "fixed seeds rebuild an identical set for regression tests.\n\n"
            "**Difficulty you can dial.** Each generator exposes knobs (tick density, camera angle, "
            "glare, occlusion). A calibration run on a reference model checks that each level is "
            "harder than the last.")

    st.markdown("## How a dataset is made")
    stage_scale(len(STAGES) - 1)
    st.markdown('<p class="muted">A request is matched to a generator in the library (or the agent '
                'layer researches prior work and writes a new one), built at the chosen difficulty, '
                'checked image by image, reviewed by a person, then used to evaluate models.</p>',
                unsafe_allow_html=True)

    if cal:
        st.markdown("## What the benchmarks show")
        rows = []
        for g, c in sorted(cal.items()):
            a = c["accuracy_by_level"]
            rows.append({"Generator": friendly(g), "Level 0": pct(a.get("0")),
                         "Level 1": pct(a.get("1")), "Level 2": pct(a.get("2"))})
        st.markdown("Accuracy of the open-weight reference model (Qwen3-VL 30B, served on our own "
                    "GPU) on every task, 200 scenes per level:")
        st.dataframe(rows, hide_index=True, width="stretch")
        claude = accuracy_table(DATA / "panel_l2")
        if claude:
            st.markdown("Frontier models on 100 hard instrument-panel tasks (level 2):")
            st.dataframe([{k: v for k, v in r.items() if k in ("Model", "Questions", "Overall")}
                          for r in claude], hide_index=True, width="stretch")
        st.markdown(
            "- Reading a value off a log axis is the hardest skill: the reference model is right on "
            "4% of hard log-chart readings.\n"
            "- Models assume ten minor ticks per division instead of counting them, which is why the "
            "easy single-gauge level scores lower than the hard one.\n"
            "- On the meter generators the reference model snaps to printed numbers instead of "
            "counting ticks: 32% on easy thermometer readings in Celsius, and 18% on easy "
            "electricity meters, where it reads the digit a pointer is nearest to rather than the "
            "one it has passed.\n"
            "- Asked for the time directly it rounds to five minutes (56% at level 1), yet when it "
            "must add minutes it reads the exact time first (95%).\n"
            "- Claude nearly solves the 2D panels (93 to 97%), so the photoreal 3D tier, the log "
            "charts and the new meters are where to test frontier models next.")

    st.markdown("## Running cost")
    st.markdown(
        "- 2D scenes take 30 to 150 ms each on one CPU core; 600 charts or gauges build in seconds.\n"
        "- Photoreal scenes take about 4.4 seconds each on 14 CPU workers (600 in about 44 minutes), with "
        "no GPU needed for rendering.\n"
        "- One H100 serving the open-weight model scored 1,800 tasks in under 3 minutes.\n"
        "- Claude runs through the Agent SDK on a subscription; answers are cached, so reruns are "
        "free.")

    st.markdown("## What is delivered")
    st.markdown(
        "- Runnable source code with contract tests for every generator (`tests/`)\n"
        "- Sample task packages: `data/server_samples/` (images, questions, answers, check results)\n"
        "- Validation logs: build reports per set and `data/server_samples/logs/`\n"
        "- Technical documentation: `BUILD_GUIDE.md`, `DATASET_CARD.md`, `deploy/`\n"
        "- This dashboard, plus a command line for every step")


def page_build() -> None:
    stage = st.session_state.setdefault("stage", 0)
    st.markdown("# Build a dataset")
    stage_scale(stage)
    [stage_describe, stage_choose, stage_difficulty, stage_build, stage_review,
     stage_evaluate][stage]()
    st.divider()
    b1, _, b2 = st.columns([1, 4, 1])
    if stage > 0:
        b1.button("Back", on_click=go, args=("Build a dataset", stage - 1))
    if stage < len(STAGES) - 1:
        ready = {0: True, 1: "gen" in st.session_state, 2: True,
                 3: "dataset" in st.session_state, 4: "dataset" in st.session_state}[stage]
        b2.button("Continue", type="primary", disabled=not ready,
                  on_click=go, args=("Build a dataset", stage + 1))


def stage_describe() -> None:
    st.markdown("## What should the dataset test?")
    st.markdown('<p class="muted">Describe the skill in a sentence. The factory matches it against '
                'the generator library; nothing is sent to a model at this step.</p>',
                unsafe_allow_html=True)
    st.session_state.request = st.text_area(
        "Request", value=st.session_state.get("request", "Read pressure gauges in plant photos"),
        height=90)
    st.session_state.purpose = st.radio(
        "Purpose", ["Evaluate models", "Train models"], horizontal=True,
        index=["Evaluate models", "Train models"].index(st.session_state.get("purpose",
                                                                             "Evaluate models")))
    with st.expander("Need something the library does not cover?"):
        st.markdown(
            "The agent layer researches prior benchmarks, designs the tasks with a critic, and "
            "writes a new generator until its contract tests pass. It stops three times for your "
            "approval. Run it from a terminal:")
        st.code(f'.venv/bin/python -m vtf.agents.orchestrator "{st.session_state.request}"',
                language="bash")


def match_score(c: dict, words: set[str]) -> int:
    hay = " ".join([c["name"], c.get("domain", ""), c.get("description", ""),
                    " ".join(c.get("tags", [])), " ".join(f["name"] for f in c["families"]),
                    " ".join(f["skill"] for f in c["families"])]).lower()
    return sum(1 for w in words if len(w) > 2 and w.rstrip("s") in hay)


def stage_choose() -> None:
    st.markdown("## Choose a generator")
    words = set(re.findall(r"[a-z]+", st.session_state.get("request", "").lower()))
    cards = sorted((card(n) for n in REGISTRY), key=lambda c: -match_score(c, words))
    best = match_score(cards[0], words) if cards else 0
    for c in cards:
        s = match_score(c, words)
        req = c.get("requires") or []
        fams = ", ".join(f["name"].replace("_", " ") for f in c["families"])
        note = "Best match for your request. " if s and s == best else ""
        if req:
            note += "Builds on the server worker (needs " + ", ".join(req) + "). "
        st.markdown(f'<div class="gen{" req" if req else ""}"><b>{friendly(c["name"])}</b>'
                    f'<br><span class="muted">{note}{c.get("description", "")}</span><br>'
                    f'<span class="muted">Questions: {fams}</span></div>', unsafe_allow_html=True)
    names = [c["name"] for c in cards]
    cur = st.session_state.get("gen", names[0])
    st.session_state.gen = st.radio("Use this generator", names, format_func=friendly,
                                    index=names.index(cur) if cur in names else 0, horizontal=True)


def stage_difficulty() -> None:
    gen_name = st.session_state.gen
    g = get_generator(gen_name)
    st.markdown(f"## Set difficulty for {friendly(gen_name).lower()}")
    st.session_state.level = st.radio("Difficulty", [0, 1, 2], format_func=LEVEL_WORDS.get,
                                      horizontal=True, index=st.session_state.get("level", 1))
    lv = st.session_state.level
    rows = [{"Setting": k.name.replace("_", " "),
             "Changes the answer": "yes" if k.kind == "semantic" else "no, only the look",
             "At this level": str(k.levels[lv]) if lv < len(k.levels) else str(k.levels)}
            for k in g.knobs()]
    st.dataframe(rows, hide_index=True, width="stretch")
    c1, c2 = st.columns(2)
    st.session_state.n = c1.slider("Scenes to build", 6, 200, st.session_state.get("n", 24), step=6)
    st.session_state.seed = c2.number_input(
        "First seed", value=st.session_state.get("seed", 1000), step=100,
        help="Use new seeds for a fresh, unpublished test set; reuse seeds to rebuild an identical "
             "set for regression testing.")
    st.markdown(f'<p class="muted">{st.session_state.n} scenes give '
                f'{st.session_state.n * len(g.families())} questions '
                f'({len(g.families())} per scene).</p>', unsafe_allow_html=True)


def stage_build() -> None:
    from vtf.generators.gauge3d.generator import blender_available
    from vtf.harness.build import build
    gen_name, lv = st.session_state.gen, st.session_state.level
    st.markdown("## Build and verify")
    needs_blender = gen_name == "gauge_3d" and not blender_available()
    if needs_blender:
        st.info("Photoreal scenes render with Blender on the server worker. Run this there, then "
                "copy samples back with deploy/worker/fetch_samples.sh:")
        st.code(f"python -m vtf.harness.build --generator gauge_3d --n {st.session_state.n} "
                f"--level {lv} --seed {st.session_state.seed} --out /data/library/custom "
                f"--workers 14", language="bash")
        sample = SAMPLES / gen_name / f"l{lv}"
        if sample.exists():
            st.markdown("Or continue with the server sample already built at this level.")
            if st.button("Use the server sample", type="primary"):
                dest = UI_RUNS / f"{gen_name}_l{lv}_server_sample"
                if not dest.exists():
                    shutil.copytree(sample, dest)
                    (dest / "tasks_sample.jsonl").rename(dest / "tasks.jsonl")
                st.session_state.dataset = str(dest)
    else:
        if st.button("Build dataset", type="primary"):
            out = UI_RUNS / f"{gen_name}_l{lv}_{dt.datetime.now():%Y%m%d-%H%M%S}"
            with st.status(f"Building {st.session_state.n} scenes and checking each one...",
                           expanded=False) as s:
                stats = build(get_generator(gen_name), st.session_state.n,
                              int(st.session_state.seed), lv, out)
                s.update(label="Build finished", state="complete")
            st.session_state.dataset = str(out)
            st.session_state.stats = stats
    d = st.session_state.get("dataset")
    if d:
        rep = Path(d) / "build_report.json"
        stats = json.loads(rep.read_text()) if rep.exists() else st.session_state.get("stats", {})
        if stats:
            rej = stats.get("rejected_by_gate") or {}
            st.markdown(f"**{stats['kept']} of {stats['requested']} scenes passed every check.** " +
                        ("Dropped: " + ", ".join(f"{k.replace('_', ' ')} ({v})"
                                                 for k, v in rej.items()) + "."
                         if rej else "None were dropped."))
        st.markdown(f'<p class="muted">Saved to {Path(d).relative_to(ROOT)}</p>',
                    unsafe_allow_html=True)


def task_card(d: Path, img: str, ts: list[dict], reviews: dict, dataset_rel: str,
              allow_review: bool) -> None:
    show_image(st, d, img)
    for t in ts:
        st.markdown(f"**{t['family'].replace('_', ' ').capitalize()}.** "
                    f"{t['question'].split(' Finish')[0]}  \n"
                    f"Reference: **{fmt_answer(t)}** ({fmt_tol(t)})")
    with st.expander("Checks on this image"):
        st.markdown(check_lines(ts[0]), unsafe_allow_html=True)
    if allow_review:
        r = reviews.get(img)
        if r:
            cls = "pass" if r["verdict"] == "approved" else "fail"
            st.markdown(f'<span class="{cls}">{r["verdict"].capitalize()}</span>'
                        f'{": " + r["note"] if r.get("note") else ""}', unsafe_allow_html=True)
        note = st.text_input("Note", key=f"note-{img}", label_visibility="collapsed",
                             placeholder="Note (optional)")
        a, b = st.columns(2)
        if a.button("Approve", key=f"ok-{img}"):
            save_review(dataset_rel, img, "approved", note)
            st.rerun()
        if b.button("Flag", key=f"flag-{img}"):
            save_review(dataset_rel, img, "flagged", note)
            st.rerun()


def stage_review() -> None:
    d = Path(st.session_state.dataset)
    rel = str(d.relative_to(ROOT))
    tasks = load_tasks(d)
    by_img = collections.defaultdict(list)
    for t in tasks:
        by_img[t["image"]].append(t)
    imgs = list(by_img)
    reviews = load_reviews(rel)
    done = sum(1 for i in imgs if i in reviews)
    flagged = sum(1 for i in imgs if reviews.get(i, {}).get("verdict") == "flagged")
    st.markdown("## Review samples")
    st.markdown(f"Check that each image shows what its questions ask about and that the reference "
                f"answers look right. **{done} of {len(imgs)} reviewed**"
                + (f", <span class='fail'>{flagged} flagged</span>." if flagged else "."),
                unsafe_allow_html=True)
    per = 6
    pages = max(1, (len(imgs) + per - 1) // per)
    pg = st.columns([1, 5])[0].number_input("Page", 1, pages, 1) - 1 if pages > 1 else 0
    cols = st.columns(3, gap="medium")
    for i, img in enumerate(imgs[pg * per:(pg + 1) * per]):
        with cols[i % 3]:
            task_card(d, img, by_img[img], reviews, rel, allow_review=True)
    st.markdown(f'<p class="muted">Reviews are saved to {review_path(rel).relative_to(ROOT)}.</p>',
                unsafe_allow_html=True)


def vllm_status(base: str, key: str) -> str | None:
    import httpx
    try:
        r = httpx.get(f"{base.rstrip('/')}/models", headers={"Authorization": f"Bearer {key}"},
                      timeout=3)
        r.raise_for_status()
        return r.json()["data"][0]["id"]
    except Exception:
        return None


def stage_evaluate() -> None:
    d = Path(st.session_state.dataset)
    st.markdown("## Evaluate a model")
    choice = st.radio("Model", ["Open-weight model on the server", "Claude (uses your plan)"],
                      horizontal=True)
    n_tasks = len(load_tasks(d))
    limit = st.slider("Questions to ask", 5, max(5, n_tasks), min(30, max(5, n_tasks)))
    env = dict(os.environ)
    args = None
    if choice.startswith("Open-weight"):
        st.markdown('<p class="muted">Start a tunnel first: <code>oc -n vtf-models port-forward '
                    'svc/vllm 8000:8000</code></p>', unsafe_allow_html=True)
        base = st.text_input("Server address", os.getenv("VLLM_BASE_URL", "http://localhost:8000/v1"))
        key = st.text_input("Server key", os.getenv("VLLM_API_KEY", ""), type="password")
        model = vllm_status(base, key)
        if model:
            st.markdown(f'<span class="pass">Connected: {model}</span>', unsafe_allow_html=True)
            env.update(VLLM_BASE_URL=base, VLLM_API_KEY=key)
            args = ["--client", "openai", "--model", model, "--concurrency", "16"]
        else:
            st.markdown('<span class="fail">Cannot reach the server.</span> Check the tunnel and '
                        'the key, then try again.', unsafe_allow_html=True)
    elif choice.startswith("Claude"):
        model = st.radio("Claude model", ["sonnet", "claude-opus-5-5"], horizontal=True)
        st.markdown('<p class="muted">Each question is one Claude call on your subscription. '
                    'Answers are cached, so asking again is free.</p>', unsafe_allow_html=True)
        args = ["--client", "claude_sdk", "--model", model, "--concurrency", "4"]
    if st.button("Run evaluation", type="primary", disabled=args is None):
        with st.status(f"Asking {limit} questions...", expanded=False) as s:
            p = subprocess.run([PY, "-m", "vtf.harness.evaluate", "--data", str(d), "--limit",
                                str(limit), *args], cwd=ROOT, env=env, capture_output=True,
                               text=True, timeout=3600)
            subprocess.run([PY, "-m", "vtf.harness.report", "--data", str(d)], cwd=ROOT,
                           capture_output=True, text=True)
            s.update(label="Evaluation finished" if p.returncode == 0 else "Evaluation failed",
                     state="complete" if p.returncode == 0 else "error")
        if p.returncode != 0:
            st.code(p.stderr[-2000:])
    rows = accuracy_table(d)
    if rows:
        st.markdown("### Accuracy")
        st.dataframe(rows, hide_index=True, width="stretch")
        st.button("Open in Results", on_click=lambda: (go("Results"),
                                                       st.session_state.update(res_path=str(d))))


def short(v, n: int = 48) -> str:
    t = str(v)
    return t if len(t) <= n else t[:n - 3] + "..."


def page_library() -> None:
    st.markdown("# Generator library")
    st.markdown('<p class="lede">Each generator turns a seed and a difficulty level into a scene, '
                'its questions and their answers. A generator joins the library only after its '
                'contract tests pass.</p>', unsafe_allow_html=True)
    cards = {n: card(n) for n in REGISTRY}
    uc = st.radio("Use case", list(USE_CASES), horizontal=True,
                  format_func=lambda u: f"{USE_CASES[u]} "
                  f"({sum(c.get('domain') == u for c in cards.values())})")
    names = [n for n, c in cards.items() if c.get("domain") == uc]
    rep = library_report()
    with st.expander("All generators at a glance", expanded=False):
        st.dataframe([{
            "Generator": friendly(n), "Use case": USE_CASES.get(c.get("domain"), c.get("domain")),
            "Readout": c.get("readout", "dial" if "gauge" in n else "chart"),
            "Questions": ", ".join(f["name"].replace("_", " ") for f in c["families"]),
            "Kept / built": (f"{sum(v['kept'] for k, v in rep.items() if k.startswith(n + '/'))}"
                             f" / {sum(v['requested'] for k, v in rep.items() if k.startswith(n + '/'))}"),
            "Based on": ", ".join(sorted({p["title"].split(" (")[0].split(":")[0]
                                          for p in c.get("prior_work", [])})) or "-"}
            for n, c in cards.items()], hide_index=True, width="stretch")
    name = st.radio("Generator", names, format_func=friendly, horizontal=True)
    c = cards[name]
    cal = calibrations().get(name)
    left, right = st.columns([1, 1.25], gap="large")
    with left:
        st.markdown(f"## {friendly(name)}")
        st.markdown(c.get("description", ""))
        st.markdown(f'<p class="muted">Image: {c.get("image", "")}. Version {c["version"]}. '
                    f'Needs: {", ".join(c.get("requires") or []) or "nothing beyond Python"}. '
                    f'Contract tests: {c["contract_test"]}.</p>', unsafe_allow_html=True)
        st.markdown("### Questions it asks")
        st.dataframe([{"Question": f["name"].replace("_", " "), "Skill": f["skill"],
                       "Answer type": f["answer_type"].replace("_", " ")} for f in c["families"]],
                     hide_index=True, width="stretch")
        if c.get("prior_work"):
            st.markdown("### Based on prior work")
            for pw in c["prior_work"]:
                title = f'[{pw["title"]}]({pw["url"]})' if pw.get("url") else pw.get("title", "")
                st.markdown(f'{title}: "{pw.get("quote", "")}"  \n'
                            f'<span class="muted">Used for: '
                            f'{pw.get("used_for", "").rstrip(".")}.</span>',
                            unsafe_allow_html=True)
        if cal:
            a = cal["accuracy_by_level"]
            st.markdown("### Calibration")
            st.markdown(f"Reference model accuracy by level: "
                        f"{', '.join(f'level {k}: {pct(v)}' for k, v in a.items())}.")
            for adv in cal.get("advice", [])[:4]:
                st.markdown(f"- {adv}")
    with right:
        lv = st.radio("Samples at", [0, 1, 2], format_func=LEVEL_WORDS.get, horizontal=True,
                      key=f"lib-lv-{name}")
        sd = sample_dir(name, lv)
        photo = sample_dir(f"{name}_photo", lv)
        if photo and st.radio("Image style", ["Clean render", "Photo (verified)"], horizontal=True,
                              key=f"lib-style-{name}") == "Photo (verified)":
            rep = json.loads((photo / "build_report.json").read_text()) \
                if (photo / "build_report.json").exists() else {}
            st.markdown(
                f'<p class="muted">The same scenes photographed: a model photographs a blank page '
                f'in a real-looking setting, then the exact chart is placed on it. Each photo is '
                f'checked against its scene (marks within half the answer tolerance, labels '
                f'unchanged, nothing added). Kept {rep.get("kept", "?")} of '
                f'{rep.get("requested", "?")}; answers are the same as the clean render.</p>',
                unsafe_allow_html=True)
            sd = photo
        if sd:  # real images in a grid sized to their shape (wide meters, tall thermometers)
            from PIL import Image as _I

            def _order(q):
                num = q.stem.rsplit("-", 1)[-1].split("_")[0]
                return (int(num) if num.isdigit() else 0, q.stem)
            imgs = sorted([*(sd / "images").glob("*.png"), *(sd / "images").glob("*.jpg")],
                          key=_order)
            w, h = _I.open(imgs[0]).size if imgs else (1, 1)
            ncol = 1 if w / h > 2 else 2 if w / h > 1.2 else 4 if w / h < 0.7 else 3
            cols = st.columns(ncol)
            for i, q in enumerate(imgs[:ncol * (2 if ncol > 1 else 3)]):
                cols[i % ncol].image(str(q), width="stretch")
        else:
            st.markdown('<p class="muted">No samples for this level yet. Build some in '
                        '"Build a dataset".</p>', unsafe_allow_html=True)
    st.markdown("### Settings by level")
    st.markdown('<p class="muted">Settings that change the answer are part of the question; the '
                'others only change how the image looks and are tested never to change an '
                'answer.</p>', unsafe_allow_html=True)
    st.dataframe([{"Setting": k["name"].replace("_", " "),
                   "Changes the answer": "yes" if k["kind"] == "semantic" else "no",
                   **{f"Level {i}": short(v) for i, v in enumerate(k["levels"][:3])}}
                  for k in c["knobs"]], hide_index=True, width="stretch")
    with st.expander("Add a generator"):
        st.markdown("Scaffold a new generator with a contract-test skeleton, fill in the TODOs, "
                    "then verify it. The agent layer uses the same commands.")
        st.code(".venv/bin/python -m vtf.generators.library new thermometer "
                "--domain \"meter reading\"\n"
                ".venv/bin/python -m vtf.generators.library verify thermometer", language="bash")


def page_results() -> None:
    st.markdown("# Results")
    sets = find_datasets(data_stamp())
    if not sets:
        st.info("No datasets yet. Build one in \"Build a dataset\".")
        return
    for s in sets:
        s["runs"] = sum("blind" not in f.stem for f in Path(s["path"]).glob("results-*.jsonl"))
    sets.sort(key=lambda s: (s["runs"] == 0, s["source"] != "local set", s["generator"],
                             s["level"]))
    labels = {s["path"]: f"{friendly(s['generator'])}, level {s['level']} "
                         f"({s['source']}, {s['tasks']} questions, "
                         f"{s['runs'] or 'no'} model run{'s' if s['runs'] != 1 else ''})"
              for s in sets}
    paths = list(labels)
    cur = st.session_state.get("res_path")
    path = st.selectbox("Dataset", paths, format_func=labels.get,
                        index=paths.index(cur) if cur in paths else 0)
    d = Path(path)
    tasks = load_tasks(d)
    rows = accuracy_table(d)
    st.markdown(f'<p class="muted">{d.relative_to(ROOT)}</p>', unsafe_allow_html=True)
    if rows:
        st.markdown("## Accuracy by question type")
        st.dataframe(rows, hide_index=True, width="stretch")
    else:
        st.markdown("No model has answered these questions yet. Evaluate one from step 6 of "
                    "\"Build a dataset\".")
    rep = d / "report.md"
    if rep.exists():
        with st.expander("Full evaluation report"):
            st.markdown(rep.read_text())
    runs = results_runs(d)
    if runs:
        st.markdown("## Inspect answers")
        c1, c2, c3 = st.columns(3)
        tag = c1.selectbox("Model", list(runs), format_func=run_label)
        fams = sorted({t["family"] for t in tasks})
        fam = c2.selectbox("Question type", ["All"] + fams,
                           format_func=lambda f: f.replace("_", " "))
        only_wrong = c3.toggle("Only wrong answers", value=True)
        by_id = {t["task_id"]: t for t in tasks}
        shown = [r for r in runs[tag] if r["task_id"] in by_id
                 and (fam == "All" or r["family"] == fam) and (not only_wrong or not r["correct"])]
        st.markdown(f'<p class="muted">{len(shown)} answers match.</p>', unsafe_allow_html=True)
        for r in shown[:12]:
            t = by_id[r["task_id"]]
            a, b = st.columns([1, 2.2], gap="large")
            show_image(a, d, t["image"])
            verdict = '<span class="pass">correct</span>' if r["correct"] else \
                '<span class="fail">wrong</span>'
            b.markdown(f"**{t['question'].split(' Finish')[0]}**  \n"
                       f"Reference: **{fmt_answer(t)}** ({fmt_tol(t)})  \n"
                       f"Model said: **{r.get('parsed')}**, {verdict}", unsafe_allow_html=True)
            with b.expander("Model's full answer"):
                st.text(r["prediction"][-1500:])
            st.divider()


# ---------------------------------------------------------------------------- shell

PAGES = {"Home": page_overview, "Projects": projects.page_projects,
         "Build a dataset": page_build, "Generator library": page_library, "Results": page_results}
if "page" not in st.session_state:  # ?page=Results links straight to a page
    st.session_state.page = st.query_params.get("page", "Home")
    if st.session_state.page not in PAGES:
        st.session_state.page = "Home"
    if st.query_params.get("project"):
        projects.open_project(st.query_params["project"], st.query_params.get("stage", "Brief"))
with st.sidebar:
    st.markdown('<div class="brand">Text <i>2</i> Task</div>', unsafe_allow_html=True)
    st.radio("Go to", list(PAGES), key="page", label_visibility="collapsed")
    st.markdown('<p class="muted">Verifiable visual questions for meters, instruments and '
                'charts.</p>', unsafe_allow_html=True)
PAGES[st.session_state.page]()
