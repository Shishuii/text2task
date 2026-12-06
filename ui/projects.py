"""Projects: every dataset effort is a folder you can open and walk through stage by stage.

Brief (what was asked) > Research (prior work, quotes checked) > Design (questions, gates, critic) >
Build (what was kept, what the gates threw out) > Inspect (one image at a time: questions, answers,
the verification receipt, what models said) > Scores.
"""
from __future__ import annotations

import inspect
import json
import random
import re
from pathlib import Path

import streamlit as st

import theme as T
from common import (DATA, LOCAL_LIB, REGISTRY, ROOT, SAMPLES, calibrations, card, fmt_answer,
                    fmt_tol, friendly, get_generator, run_label, tasks_file)

PROJECTS = [
    {"id": "charts", "title": "Chart reading", "colour": T.LILAC, "tab": "built by the agents",
     "run": "runs/20261206-103925", "gens": ["chart_bar", "chart_line", "chart_scatter",
                                               "chart_grouped_bar", "chart_stacked_bar", "chart_pie"],
     "blurb": "Bars, grouped and stacked bars, lines, scatter plots and pies, clean and "
              "photographed. Read values, compare, find extremes and trends."},
    {"id": "meters", "title": "Meter reading", "colour": T.BUTTER, "tab": "research led",
     "run": "runs/meter_research", "gens": ["analog_clock", "dial_meter", "thermometer",
                                             "measuring_cylinder"],
     "blurb": "Clocks, electricity dials, thermometers and measuring cylinders. Count the ticks, "
              "do not guess."},
    {"id": "gauges", "title": "Gauges and log charts", "colour": T.MINT, "tab": "the first build",
     "run": None, "gens": ["analog_gauge", "gauge_panel", "gauge_3d", "log_bar_chart"],
     "blurb": "Single dials, busy instrument panels, photoreal 3D gauges and bar charts on a log "
              "axis."},
]
STAGES = ["Brief", "Research", "Design", "Build", "Inspect", "Scores"]
LEVEL_NAME = {0: "Easy", 1: "Medium", 2: "Hard"}


# ---------------------------------------------------------------------------- data

def ds_dir(gen: str, lv: int, photo: bool = False) -> Path | None:
    name = f"{gen}_photo" if photo else gen
    for base in (LOCAL_LIB, SAMPLES):
        d = base / name / f"l{lv}"
        if tasks_file(d):
            return d
    return None


def _stamp(paths) -> float:
    return max((f.stat().st_mtime for p in paths for f in Path(p).glob("*.jsonl")), default=0.0)


def _order(img: str):
    m = re.search(r"-(\d+)(?:_v(\d+))?\.\w+$", img)
    return (int(m.group(1)), int(m.group(2) or 0)) if m else (0, 0)


@st.cache_data(show_spinner=False)
def _scenes(d: str, _stamp_: float) -> list[dict]:
    by = {}
    for line in tasks_file(Path(d)).open():
        t = json.loads(line)
        by.setdefault(t["image"], []).append(t)
    return [{"image": k, "tasks": v} for k, v in sorted(by.items(), key=lambda kv: _order(kv[0]))]


def scenes(d: Path) -> list[dict]:
    return _scenes(str(d), _stamp([d]))


@st.cache_data(show_spinner=False)
def _results(paths: tuple[str, ...], _stamp_: float) -> dict[str, dict[str, dict]]:
    out: dict[str, dict[str, dict]] = {}
    for p in paths:
        for f in sorted(Path(p).glob("results-*.jsonl")):
            rows = out.setdefault(f.stem.removeprefix("results-"), {})
            for line in f.open():
                r = json.loads(line)
                rows[r["task_id"]] = r
    return out


def results_for(gen: str, lv: int, photo: bool = False) -> dict[str, dict[str, dict]]:
    name = f"{gen}_photo" if photo else gen
    paths = tuple(str(b / name / f"l{lv}") for b in (LOCAL_LIB, SAMPLES) if (b / name / f"l{lv}").exists())
    return _results(paths, _stamp(paths))


def build_report(d: Path | None) -> dict:
    if d and (d / "build_report.json").exists():
        return json.loads((d / "build_report.json").read_text())
    return {}


def accuracy(rows: dict[str, dict] | None) -> float | None:
    if not rows:
        return None
    return sum(bool(r["correct"]) for r in rows.values()) / len(rows)


@st.cache_data(show_spinner=False)
def project_stats(pid: str, _stamp_: float) -> dict:
    p = next(x for x in PROJECTS if x["id"] == pid)
    out = {"images": 0, "questions": 0, "photos": 0, "kept": 0, "requested": 0, "thumbs": []}
    for g in p["gens"]:
        for lv in (0, 1, 2):
            for photo in (False, True):
                d = ds_dir(g, lv, photo)
                if not d:
                    continue
                sc = scenes(d)
                out["photos" if photo else "images"] += len(sc)
                out["questions"] += sum(len(s["tasks"]) for s in sc)
                rep = build_report(d)
                out["kept"] += rep.get("kept", 0)
                out["requested"] += rep.get("requested", 0)
        d = ds_dir(g, 1, True) or ds_dir(g, 1) or ds_dir(g, 0)
        if d and len(out["thumbs"]) < 3:
            sc = scenes(d)
            if sc:
                out["thumbs"].append(str(d / sc[min(3, len(sc) - 1)]["image"]))
    return out


def agent_steps(run: Path) -> list[dict]:
    """Cost, time and turns of each orchestrator stage, read from its Agent SDK log."""
    names = {"intake": "Intake", "research": "Research", "design": "Design + critic",
             "build-1": "Build", "build-2": "Build, retry"}
    out = []
    for stem, label in names.items():
        f = run / f"{stem}.log"
        if not f.exists():
            continue
        tail = f.read_text(errors="ignore")[-4000:]
        m = re.search(r"duration_ms=(\d+).*?num_turns=(\d+).*?total_cost_usd=([\d.]+)", tail, re.S)
        if m:
            out.append({"label": label, "min": int(m.group(1)) / 60000, "turns": int(m.group(2)),
                        "usd": float(m.group(3))})
    return out


# ---------------------------------------------------------------------------- hub

def open_project(pid: str | None, stage: str = "Brief") -> None:
    st.session_state.project = pid
    if pid:
        st.session_state[f"stage-{pid}"] = stage


def page_projects() -> None:
    pid = st.session_state.get("project")
    p = next((x for x in PROJECTS if x["id"] == pid), None)
    if p:
        project_view(p)
        return
    st.markdown("# Projects")
    st.markdown('<p class="lede">Each folder is one benchmark, from the request that started it '
                'to the scores. Open one and walk through it: what was asked, what was read, '
                'what was built, and the proof behind every answer.</p>', unsafe_allow_html=True)
    cols = st.columns(len(PROJECTS), gap="large")
    stamp = _stamp([b / g / f"l{lv}" for b in (LOCAL_LIB, SAMPLES) for g in REGISTRY for lv in (0, 1, 2)])
    for col, p in zip(cols, PROJECTS):
        s = project_stats(p["id"], stamp)
        papers = "".join(f'<img src="{T.thumb(t, 208)}" alt="">' for t in s["thumbs"])
        rate = f'{s["kept"] / s["requested"] * 100:.0f}% passed the gates' if s["requested"] else ""
        chips = [T.chip(f'{len(p["gens"])} generators'), T.chip(f'{s["images"]:,} images'),
                 T.chip(f'{s["questions"]:,} questions')]
        if s["photos"]:
            chips.append(T.chip(f'{s["photos"]:,} verified photos', "sky"))
        if rate:
            chips.append(T.chip(rate, "ok"))
        with col:
            st.markdown(f'<div class="folder" style="--c:{p["colour"]}" data-tab="{T.esc(p["tab"])}">'
                        f'<h3>{T.esc(p["title"])}</h3><div class="blurb">{T.esc(p["blurb"])}</div>'
                        f'<div class="papers">{papers}</div><div class="stats">{"".join(chips)}</div>'
                        f'</div>', unsafe_allow_html=True)
            st.button(f"Open {p['title'].lower()}", key=f"open-{p['id']}", type="primary",
                      on_click=open_project, args=(p["id"],), width="stretch")
            st.button("Jump to the inspector", key=f"insp-{p['id']}", on_click=open_project,
                      args=(p["id"], "Inspect"), width="stretch")


def project_view(p: dict) -> None:
    st.button("All projects", on_click=open_project, args=(None,))
    st.markdown(f'<div class="crumb">Projects / {T.esc(p["title"])}</div>', unsafe_allow_html=True)
    st.markdown(f"# {p['title']}")
    key = f"stage-{p['id']}"
    st.session_state.setdefault(key, "Brief")
    stage = st.segmented_control("Stage", STAGES, key=key, label_visibility="collapsed") or "Brief"
    {"Brief": stage_brief, "Research": stage_research, "Design": stage_design,
     "Build": stage_build, "Inspect": stage_inspect, "Scores": stage_scores}[stage](p)
    i = STAGES.index(stage)
    if i < len(STAGES) - 1:
        st.divider()
        st.button(f"Next: {STAGES[i + 1]}", type="primary", key=f"next-{p['id']}-{i}",
                  on_click=lambda: st.session_state.update({key: STAGES[i + 1]}))


# ---------------------------------------------------------------------------- stages

def stage_brief(p: dict) -> None:
    run = ROOT / p["run"] if p["run"] else None
    brief = json.loads((run / "brief.json").read_text()) if run and (run / "brief.json").exists() else None
    if brief:
        st.markdown(f'<div class="bigquote">"{T.esc(brief["request"])}"</div>', unsafe_allow_html=True)
        st.markdown('<p class="muted" style="margin-top:.5rem">The request, as typed. The intake '
                    'agent turned it into the brief below.</p>', unsafe_allow_html=True)
        a, b = st.columns(2, gap="large")
        with a:
            st.markdown("### Skills to test")
            st.markdown("".join(T.chip(s.replace("_", " "), "lilac") for s in brief.get("skills", [])),
                        unsafe_allow_html=True)
            if brief.get("chart_types"):
                st.markdown("### Chart types")
                st.markdown("".join(T.chip(s.replace("_", " ")) for s in brief["chart_types"]),
                            unsafe_allow_html=True)
        with b:
            st.markdown("### Purpose")
            st.markdown(T.chip(brief.get("purpose", "evaluate"), "butter") +
                        T.chip(brief.get("domain", ""), "butter"), unsafe_allow_html=True)
            st.markdown("### Answer types")
            st.markdown("".join(T.chip(a["type"]) for a in brief.get("answer_types", [])),
                        unsafe_allow_html=True)
        steps = agent_steps(run)
        if steps:
            st.markdown("## How the agents spent it")
            cells = "".join(f'<div class="step done"><b>{s["label"]}</b><span>{s["min"]:.0f} min, '
                            f'{s["turns"]} turns, ${s["usd"]:.2f}</span></div>' for s in steps)
            st.markdown(f'<div class="tl" style="--n:{len(steps)}">{cells}</div>',
                        unsafe_allow_html=True)
            st.markdown(f'<p class="muted">Total Claude spend ${sum(s["usd"] for s in steps):.2f}. '
                        f'A person approved each checkpoint; images, checks and scoring ran on our '
                        f'own server with no Claude calls.</p>', unsafe_allow_html=True)
    else:
        st.markdown(f'<div class="bigquote">{T.esc(p["blurb"])}</div>', unsafe_allow_html=True)
    st.markdown("## In this folder")
    cols = st.columns(len(p["gens"]), gap="medium")
    for c, g in zip(cols, p["gens"]):
        cd = card(g)
        d = ds_dir(g, 1, True) or ds_dir(g, 1) or ds_dir(g, 0)
        with c:
            if d:
                sc = scenes(d)
                st.image(str(d / sc[min(1, len(sc) - 1)]["image"]), width="stretch")
            st.markdown(f"**{friendly(g)}**  \n<span class='muted'>"
                        f"{len(cd['families'])} question types</span>", unsafe_allow_html=True)


def stage_research(p: dict) -> None:
    run = ROOT / p["run"] if p["run"] else None
    st.markdown('<p class="lede">Every claim about prior work carries a word-for-word quote, and a '
                'test checks each quote against the saved source. Designs are reused, code '
                'without a licence is not.</p>', unsafe_allow_html=True)
    cards_dir = run / "cards" if run else None
    if cards_dir and cards_dir.exists():
        ver = {}
        vf = run / "cards_verification_inline.json"
        if vf.exists():
            ver = json.loads(vf.read_text())
        st.markdown("## What the research agents read")
        cards = [json.loads(f.read_text()) for f in sorted(cards_dir.glob("*.json"))]
        cols = st.columns(2, gap="medium")
        for i, c in enumerate(c for c in cards if c.get("design_ideas")):
            v = ver.get(c["slug"], {})
            lic = c.get("licence") or {}
            lic_s = lic.get("code", "unknown") if isinstance(lic, dict) else str(lic)
            badge = (T.chip(f'{v["verified"]}/{v["quotes"]} quotes found verbatim',
                            "ok" if v["verified"] == v["quotes"] else "butter") if v.get("quotes") else "")
            with cols[i % 2]:
                st.markdown(f'<div class="card"><h4><a href="{T.esc(c.get("url", ""))}">'
                            f'{T.esc(c["title"].split(":")[0])}</a></h4>'
                            f'<div class="muted">{T.esc(c["title"])}</div><div style="margin-top:.4rem">'
                            f'{badge}{T.chip("code licence: " + lic_s.split(" (")[0])}'
                            f'{T.chip(str(len(c["design_ideas"])) + " design ideas", "lilac")}</div></div>',
                            unsafe_allow_html=True)
                with st.expander("Ideas and quotes"):
                    for idea in c["design_ideas"][:6]:
                        st.markdown(f'**{T.esc(idea.get("idea", ""))}**<div class="quote">'
                                    f'"{T.esc(idea.get("quote", ""))}"</div>', unsafe_allow_html=True)
    st.markdown("## Quoted in the generators")
    for g in p["gens"]:
        pw = card(g).get("prior_work") or []
        if not pw:
            continue
        with st.expander(f"{friendly(g)}: {len(pw)} sources"):
            for x in pw:
                title = f'[{x["title"]}]({x["url"]})' if x.get("url") else x.get("title", "")
                st.markdown(f'{title}<div class="quote">"{T.esc(x.get("quote", ""))}"</div>'
                            f'<span class="muted">Used for: {T.esc(x.get("used_for", "").rstrip("."))}.'
                            f'</span>', unsafe_allow_html=True)
    if run and (run / "sources").exists():
        files = sorted(f.name for f in (run / "sources").glob("*.txt"))
        st.markdown(f'<p class="muted">{len(files)} sources saved in {p["run"]}/sources: '
                    f'{", ".join(files)}</p>', unsafe_allow_html=True)


def stage_design(p: dict) -> None:
    run = ROOT / p["run"] if p["run"] else None
    if run and (run / "design.json").exists():
        des = json.loads((run / "design.json").read_text())
        rev = (run / "review.md").read_text() if (run / "review.md").exists() else ""
        sev = {k: len(re.findall(rf"\*\*{k}\.", rev)) for k in ("Blocker", "Major", "Minor")}
        st.markdown("## Designed, then attacked by a critic")
        st.markdown(
            f'<div class="tl" style="--n:3"><div class="step"><b>Designer writes revision 1</b>'
            f'<span>question families, gates, levels</span></div>'
            f'<div class="step" style="background:{T.CORAL}"><b>Critic finds {sum(sev.values())} issues'
            f'</b><span>{sev["Blocker"]} blockers, {sev["Major"]} major, {sev["Minor"]} minor</span></div>'
            f'<div class="step done"><b>Revision {des.get("revision", 2)} fixes them</b>'
            f'<span>then a person approves the build</span></div></div>', unsafe_allow_html=True)
        scope = des.get("build_scope") or {}
        if scope:
            st.markdown("Built now: " + "".join(T.chip(friendly(x), "ok") for x in scope.get("build_now", []))
                        + " &nbsp;Deferred: " + "".join(T.chip(x.replace("chart_", "").replace("_", " "))
                                                       for x in scope.get("deferred", [])),
                        unsafe_allow_html=True)
        gates = des.get("gates") or []
        if gates:
            st.markdown("## Gates every image must pass")
            cols = st.columns(3, gap="medium")
            for i, gt in enumerate(gates):
                cols[i % 3].markdown(f'<div class="card"><h4>{T.esc(gt["name"].replace("_", " "))}</h4>'
                                     f'<div class="muted">{T.esc(gt.get("rule", "")[:220])}'
                                     f'{"..." if len(gt.get("rule", "")) > 220 else ""}</div></div>',
                                     unsafe_allow_html=True)
        a, b = st.columns(2)
        with a.expander("Full design"):
            st.markdown((run / "design.md").read_text())
        with b.expander("Critic review"):
            st.markdown(rev)
    st.markdown("## Questions each generator asks")
    for g in p["gens"]:
        c = card(g)
        with st.expander(f"{friendly(g)}: {', '.join(f['name'].replace('_', ' ') for f in c['families'])}"):
            st.dataframe([{"Question": f["name"].replace("_", " "), "Skill": f["skill"].replace("_", " "),
                           "Answer type": f["answer_type"].replace("_", " ")} for f in c["families"]],
                         hide_index=True, width="stretch")
            st.markdown("".join(T.chip(k["name"].replace("_", " "), "lilac" if k["kind"] == "semantic" else "")
                                for k in c["knobs"]) +
                        '<p class="muted">Purple settings change the answer. White ones only change '
                        'the look and are tested never to change an answer.</p>', unsafe_allow_html=True)


def _gate_row(title: str, d: Path | None) -> None:
    rep = build_report(d)
    if not rep:
        return
    kept, req = rep.get("kept", 0), rep.get("requested", 0)
    rej = rep.get("rejected_by_gate") or {}
    chips = "".join(T.chip(f'{k.replace("_", " ")}: {v}', "bad") for k, v in rej.items()) or T.chip("nothing dropped", "ok")
    st.markdown(f'<div style="margin:.4rem 0 .2rem"><b>{title}</b> <span class="muted">kept {kept} of {req}</span></div>'
                f'{T.meter(kept / req if req else None, T.LIME)}<div style="margin-top:.35rem">{chips}</div>',
                unsafe_allow_html=True)


def stage_build(p: dict) -> None:
    st.markdown('<p class="lede">Every image is re-measured after drawing. If a check fails, the '
                'image is dropped, never patched. These are the counts.</p>', unsafe_allow_html=True)
    for g in p["gens"]:
        c = card(g)
        st.markdown(f"## {friendly(g)}")
        st.markdown(T.chip(f'contract tests: {c["contract_test"]}', "mint") +
                    "".join(T.chip(r, "butter") for r in c.get("requires") or []), unsafe_allow_html=True)
        cols = st.columns(3, gap="medium")
        for lv, col in zip((0, 1, 2), cols):
            with col:
                _gate_row(f"{LEVEL_NAME[lv]} render", ds_dir(g, lv))
                _gate_row(f"{LEVEL_NAME[lv]} photo", ds_dir(g, lv, True))
        lv = 1 if ds_dir(g, 1) else 0
        d, ph = ds_dir(g, lv), ds_dir(g, lv, True)
        with st.expander("Contact sheets and dropped photos"):
            a, b = st.columns(2)
            if d and (d / "contact.png").exists():
                a.image(str(d / "contact.png"), caption=f"{LEVEL_NAME[lv]} renders", width="stretch")
            if ph and (ph / "contact.png").exists():
                b.image(str(ph / "contact.png"), caption=f"{LEVEL_NAME[lv]} photos", width="stretch")
            rej = sorted((ph / "rejected").glob("*.jpg"))[:8] if ph and (ph / "rejected").exists() else []
            if rej:
                st.markdown("**Photos the gate threw out**, labelled with the check that failed:")
                rc = st.columns(4)
                for i, f in enumerate(rej):
                    rc[i % 4].image(str(f), caption=f.name.split("__")[0].replace("_", " "), width="stretch")


# ---------------------------------------------------------------------------- inspector

def _deg(d):
    return f"{d['found_deg']:.2f}° measured, {d['spec_deg']:.2f}° in the spec"


CHECKS = {
    "mark_geometry": ("Every mark sits where the spec puts it",
                      lambda d: f"worst error {d['worst_err']:.3g}, limit {d['gate']:.3g} (data units)"),
    "tick_positions": ("Axis ticks in the right place", lambda d: f"worst {d['worst_err_px']:.2f} px off"),
    "tick_labels": ("Tick labels read back as printed", lambda d: f"match {d['min_ncc']:.2f}, needs {d['gate']}"),
    "no_value_labels": ("No printed value gives the answer away",
                        lambda d: f"{d['stray_px']} stray pixels, limit {d['gate']}"),
    "legend_consistency": ("Legend colours match the series", lambda d: f"colour distance {d['worst_swatch_dist']:.1f}"),
    "px_floor": ("Big enough to read", lambda d: f"one tick step {d['r_px']:.0f} px, tolerance {d['t_px']:.1f} px"),
    "text_layout": ("No text overlaps or spills", lambda d: "all text inside, no overlaps"),
    "decidability_margins": ("Yes/no questions have a clear margin",
                             lambda d: f"{sum(d['measured'].values())} of {len(d['measured'])} margins hold in the image"),
    "target_visibility": ("The asked-about mark is visible",
                          lambda d: d.get("note") or f"ring covers {d['ring_frac'] * 100:.0f}%, spacing {d['min_spacing_px']:.0f} px"),
    "photo_registered": ("Photo locks onto the clean chart", lambda d: f"{d['inliers']} matched features (needs 25)"),
    "photo_frame": ("Page frame recovered from the labels", lambda d: f"{d['text_found']} labels found, {d['rms_px']:.2f} px error"),
    "photo_text": ("Every label unchanged", lambda d: f"match {d['min_ncc']:.2f}, beats a wrong label by {d['min_margin']:.2f}"),
    "photo_marks": ("Marks still within half the tolerance",
                    lambda d: f"worst {d['worst_axis_px']:.2f} px, limit {d['gate_px']:.1f} px"),
    "photo_colours": ("Series colours still match the legend", lambda d: ""),
    "photo_nothing_added": ("Nothing new drawn on the page", lambda d: f"{d['blobs']} new marks found"),
    "meniscus_bottom_recovered": ("Liquid level re-measured", lambda d: f"{d['found_ml']:.2f} ml measured, {d['spec_ml']:.2f} ml in the spec"),
    "meniscus_shape": ("Meniscus curve looks right", lambda d: f"rise {d['rise_px']:.1f} px, expected {d['expected_px']:.1f}"),
    "ticks_legible": ("Ticks far enough apart to count", lambda d: f"{d['minor_px']:.1f} px per minor tick"),
    "minute_hand_recovered": ("Minute hand re-measured", _deg),
    "hour_hand_recovered": ("Hour hand re-measured", _deg),
    "hands_separated": ("Hands do not overlap", lambda d: f"{d['gap_deg']:.0f}° apart"),
    "pointers_recovered": ("Every dial pointer re-measured", lambda d: f"worst {d['err_deg']:.2f}° off"),
    "usage_positive": ("Usage between readings is positive", lambda d: f"{d['previous']} to {d['reading']}"),
    "column_recovered": ("Liquid column re-measured", lambda d: f"{d['found_c']:.2f} °C measured, {d['spec_c']:.2f} °C in the spec"),
    "threshold_margin": ("Threshold question has a clear margin", lambda d: f"{d['margin_c']:.1f} °C"),
    "needle_recovered": ("Needle angle re-measured", _deg),
    "needle_visible": ("Needle stands out from the dial", lambda d: f"contrast {d['contrast']:.0f}"),
    "dial_in_frame": ("Whole dial in frame", lambda d: ""),
    "band_margin": ("Zone question has a clear margin", lambda d: f"margin {d['margin']:g}"),
    "needles_recovered": ("Every needle re-measured",
                          lambda d: f"worst {max(x['err_deg'] for x in d['gauges']):.2f}° off"),
    "occluded_needle_hidden": ("Hidden needle really is hidden", lambda d: f"{d.get('red_px', 0)} needle pixels visible"),
    "compare_margin": ("Comparison has a clear margin", lambda d: f"gap {d['gap']:g}, needs {d['needed']:g}"),
    "labels_unique": ("Nameplates are unique", lambda d: ""),
    "bars_recovered": ("Bar heights re-measured", lambda d: f"worst {d['worst_err_dex']:.4f} dex, limit {d['gate_dex']:.4f}"),
    "labels_legible": ("Labels legible", lambda d: f"font {d['font_px']:.0f} px"),
    "bars_not_clipped": ("No bar clipped", lambda d: ""),
    "bars_distinct": ("Bars clearly different", lambda d: f"smallest gap {d['min_gap_dex']:.2f} dex"),
    "gap_margin": ("Comparison has a clear margin", lambda d: f"{d['distance_from_half_dex']:.2f} dex from the cut"),
}


def receipt(checks: list[dict]) -> str:
    def row(c):
        title, fn = CHECKS.get(c["name"], (c["name"].replace("_", " ").capitalize(), lambda d: ""))
        try:
            det = fn(c.get("detail") or {})
        except (KeyError, TypeError, ValueError):
            det = ""
        tick = '<div class="tick">✓</div>' if c["passed"] else '<div class="tick x">✗</div>'
        return f'<div class="row">{tick}<div><div class="t">{T.esc(title)}</div><div class="d">{T.esc(det)}</div></div></div>'
    render = [c for c in checks if not c["name"].startswith("photo_")]
    photo = [c for c in checks if c["name"].startswith("photo_")]
    ok = sum(c["passed"] for c in checks)
    out = f'<div class="receipt"><div class="hd">Verification receipt: {ok}/{len(checks)} passed</div>'
    out += '<div class="sec">Measured in the render</div>' + "".join(map(row, render))
    if photo:
        out += '<div class="sec">Measured again in the photo</div>' + "".join(map(row, photo))
    return out + "</div>"


def _said(r: dict | None) -> str:
    if not r:
        return ""
    v = r.get("parsed")
    v = "no answer" if v in (None, "", []) else (f"{v[0]:g} {v[1]}" if isinstance(v, list) and len(v) == 2
                                                 and isinstance(v[0], (int, float)) else str(v))
    return f'{"✓" if r["correct"] else "✗"} {T.esc(v)}'


def _scene_dir_for(name: str | None) -> Path | None:
    if not name:
        return None
    for base in (DATA / "photoreal_scenes" / "raw", DATA / "photoreal_pilot" / "photoreal" / "scenes" / "raw"):
        if (base / name).exists():
            return base / name
    return None


def stage_inspect(p: dict) -> None:
    pid = p["id"]
    a, b, c = st.columns([2.4, 1.3, 1.1])
    gen = a.segmented_control("Generator", p["gens"], format_func=friendly, default=p["gens"][0],
                              key=f"ig-{pid}") or p["gens"][0]
    levels = [lv for lv in (0, 1, 2) if ds_dir(gen, lv)]
    if not levels:
        st.info("No local images for this generator yet.")
        return
    lv = b.segmented_control("Level", levels, format_func=LEVEL_NAME.get,
                             default=1 if 1 in levels else levels[0], key=f"il-{pid}-{gen}")
    lv = levels[0] if lv is None else lv
    styles = ["Clean render"] + (["Photo"] if ds_dir(gen, lv, True) else [])
    style = c.segmented_control("Version", styles, default=styles[-1], key=f"is-{pid}-{gen}-{lv}") or styles[0]
    photo = style == "Photo"
    d = ds_dir(gen, lv, photo)
    sc = scenes(d)
    res = results_for(gen, lv, photo)
    clean_res = results_for(gen, lv, False) if photo else {}
    tags = [t for t in res if "blind" not in t]
    f1, f2 = st.columns([2, 2])
    tag = f1.selectbox("Model answers from", tags, format_func=run_label, key=f"it-{pid}") if len(tags) > 1 else (tags[0] if tags else None)
    only_wrong = f2.toggle("Only images a model got wrong", key=f"iw-{pid}", disabled=not tag)
    if only_wrong and tag:
        sc = [s for s in sc if any(t["task_id"] in res[tag] and not res[tag][t["task_id"]]["correct"]
                                   for t in s["tasks"])] or sc
    k = f"ix-{d}-{only_wrong}"
    st.session_state.setdefault(k, 1)
    st.session_state[k] = min(st.session_state[k], len(sc))

    def step(n):
        st.session_state[k] = (st.session_state[k] - 1 + n) % len(sc) + 1

    def shuffle():
        st.session_state[k] = random.randint(1, len(sc))
    n1, n2, n3, n4 = st.columns([1, 1, 1, 5])
    n1.button("Previous", key=f"pv-{k}", on_click=step, args=(-1,), width="stretch")
    n2.button("Next", key=f"nx-{k}", on_click=step, args=(1,), width="stretch")
    n3.button("Surprise me", key=f"rn-{k}", on_click=shuffle, width="stretch")
    if len(sc) > 1:
        n4.slider("Image", 1, len(sc), key=k, label_visibility="collapsed")
    s = sc[st.session_state[k] - 1]
    ts = s["tasks"]
    prov = ts[0]["provenance"]

    left, right = st.columns([1.35, 1], gap="large")
    with left, st.container(key="insp"):
        st.image(str(d / s["image"]), width="stretch")
        receipt_html = receipt(ts[0].get("checks", []))
        st.markdown(f'<span class="muted">{T.esc(s["image"].split("/")[-1])}, seed {prov["seed"]}, '
                    f'image {st.session_state[k]} of {len(sc)}</span>', unsafe_allow_html=True)
        ph = prov.get("photo")
        if ph:
            clean_d = ds_dir(gen, lv)
            clean_img = ph.get("clean_image") or "images/" + re.sub(r"_v\d+$", "", Path(s["image"]).stem) + ".png"
            parts = []
            # The realism reference photo is not shown: some references contain people, and the
            # scene below is what the image model actually produced.
            scene = _scene_dir_for(ph.get("scene_file"))
            if scene:
                parts.append((T.thumb(str(scene), 184), "blank page, photographed by Qwen-Image-Edit"))
            if clean_d and (clean_d / clean_img).exists():
                parts.append((T.thumb(str(clean_d / clean_img), 184), "exact chart from the spec"))
            parts.append((T.thumb(str(d / s["image"]), 184), "composited photo"))
            arrow = '<span class="arrow">→</span>'
            st.markdown("**How this photo was made**")
            st.markdown('<div class="chain">' + arrow.join(
                f'<figure><img src="{u}" alt="{T.esc(cap)}"><figcaption>{T.esc(cap)}</figcaption></figure>'
                for u, cap in parts) + "</div>", unsafe_allow_html=True)
            st.markdown(f'<p class="muted">Scene: {T.esc(ph.get("medium", ""))}; {T.esc(ph.get("light", ""))}; '
                        f'{T.esc(ph.get("camera", ""))}. The image model never sees the chart, so it '
                        f'cannot change a value.</p>', unsafe_allow_html=True)
        st.markdown(receipt_html, unsafe_allow_html=True)
    with right:
        st.markdown(f"### {len(ts)} questions on this image")
        for t in ts:
            q = t["question"].split(" Finish")[0].split(" Answer with")[0]
            said = ""
            if tag and t["task_id"] in res.get(tag, {}):
                said = f'<div class="m">{run_label(tag).split(" (")[0]} said {_said(res[tag][t["task_id"]])}'
                base = t["task_id"].rsplit("-photo", 1)[0]
                if photo and base in clean_res.get(tag, {}):
                    said += f'; on the clean render {_said(clean_res[tag][base])}'
                said += "</div>"
            st.markdown(f'<div class="qa">{T.chip(t["family"].replace("_", " "), "lilac")}'
                        f'<div class="q">{T.esc(q)}</div><span class="a">{T.esc(fmt_answer(t))}</span>'
                        f'<span class="tol">{T.esc(fmt_tol(t))}</span>{said}</div>', unsafe_allow_html=True)
        with st.expander("The spec behind every answer"):
            st.markdown('<p class="muted">The image is drawn from this, and each answer is computed '
                        'from it by a small program. Nobody types an answer.</p>', unsafe_allow_html=True)
            st.json(prov.get("spec", {}), expanded=False)
            fams = {f.name: f for f in get_generator(gen).families()}
            for t in ts:
                f = fams.get(t["family"])
                try:
                    src = inspect.getsource(f.program) if f else ""
                except (OSError, TypeError):
                    src = ""
                if src:
                    st.markdown(f"**{t['family'].replace('_', ' ')}**")
                    st.code(src.strip(), language="python")


def stage_scores(p: dict) -> None:
    st.markdown('<p class="lede">How well models read these images, on clean renders and on '
                'photos of the same scenes.</p>', unsafe_allow_html=True)
    cal = calibrations()
    rows, cols_seen = [], []
    for g in p["gens"]:
        for lv in (0, 1, 2):
            if not ds_dir(g, lv):
                continue
            row = {"Generator": friendly(g), "Level": LEVEL_NAME[lv]}
            clean, photo = results_for(g, lv), results_for(g, lv, True)
            for tag, rs in clean.items():
                if "blind" in tag:
                    continue
                col = f"{run_label(tag).split(' (')[0]}, clean"
                row[col] = accuracy(rs)
                cols_seen.append(col)
            for tag, rs in photo.items():
                if "blind" in tag:
                    continue
                col = f"{run_label(tag).split(' (')[0]}, photo"
                row[col] = accuracy(rs)
                cols_seen.append(col)
            if not clean and g in cal and str(lv) in cal[g].get("accuracy_by_level", {}):
                row["Qwen3-VL 30B, clean"] = cal[g]["accuracy_by_level"][str(lv)]
                cols_seen.append("Qwen3-VL 30B, clean")
            rows.append(row)
    if not rows:
        st.info("No model has answered these questions yet.")
        return
    order = sorted(set(cols_seen), key=lambda c: ("photo" in c, c))
    for r in rows:
        for c in order:
            r[c] = None if r.get(c) is None else round(r[c] * 100, 1)
    st.dataframe(rows, hide_index=True, width="stretch",
                 column_order=["Generator", "Level", *order],
                 column_config={c: st.column_config.ProgressColumn(c, min_value=0, max_value=100,
                                                                   format="%.0f%%") for c in order})
    st.markdown('<p class="muted">Accuracy within the stated tolerance. Clean and photo rows '
                'use the same scenes and the same answers.</p>', unsafe_allow_html=True)
