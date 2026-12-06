"""Analysis report over every results-*.jsonl in a dataset folder.

  python -m vtf.harness.report --data data/panel_l2            # writes data/panel_l2/report.md

Sections: accuracy per model and family (95% Wilson intervals), sighted versus blind versus a
guessing baseline, capability curves per knob, error taxonomy, abstention, and round-number bias.
Everything is computed from tasks.jsonl and the cached results; no model is called.
"""
from __future__ import annotations

import argparse
import collections
import json
import math
from pathlib import Path

from vtf.harness.score import ABSTAIN


def wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    if n == 0:
        return 0.0, 0.0
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return max(0.0, c - h), min(1.0, c + h)


def acc_cell(xs: list[bool]) -> str:
    if not xs:
        return "-"
    lo, hi = wilson(sum(xs), len(xs))
    return f"{sum(xs) / len(xs):.2f} [{lo:.2f}, {hi:.2f}] n={len(xs)}"


# ---- generator-specific views (the only domain knowledge in this file) -------------------------

def target_gauge(task: dict) -> dict | None:
    """The single gauge a reading question is about, or None for multi-gauge questions."""
    spec, fam = task["provenance"]["spec"], task["family"]
    if "gauges" not in spec:
        return spec if fam == "read_value" and "vmax" in spec else None
    if fam == "spatial_read":
        return spec["gauges"][spec["spatial"][1]]
    if fam == "read_or_abstain":
        return spec["gauges"][spec["abstain_target"]]
    return None


def knobs_of(task: dict) -> dict[str, str]:
    spec = task["provenance"]["spec"]
    k = {"level": str(task["provenance"]["level"])}
    if "numerals" in spec:  # analog_clock
        k["numerals"] = spec["numerals"]
        k["hand_style"] = spec["hand_style"]
        k["second_hand"] = "yes" if spec["second"] is not None else "no"
        k["rotated"] = "yes" if abs(spec["rotation_deg"]) > 3 else "no"
    if "digits" in spec:  # dial_meter
        k["n_dials"] = str(len(spec["digits"]))
        k["directions"] = "alternating" if len(set(spec["directions"])) > 1 else "all clockwise"
    if "value_c" in spec:  # thermometer
        k["liquid"] = "red" if spec["liquid"][0] > 150 else "blue"
        k["c_minor"] = str(spec["c_minor"])
    if "meniscus_minor" in spec:  # measuring_cylinder
        k["capacity_ml"] = str(spec["capacity"])
        k["minor_ml"] = str(spec["minor"])
    if "gauges" in spec:  # panel
        k["n_gauges"] = str(len(spec["gauges"]))
        k["mixed_ranges"] = str(len({(g["vmin"], g["vmax"]) for g in spec["gauges"]}) > 1)
        k["occluded_gauge_on_panel"] = str(spec["occluded"] is not None)
        k["glare"] = "yes" if spec["glare"] else "no"
        k["light"] = "dim (<0.8)" if spec["light"] < 0.8 else "normal"
        k["tilt_max"] = str(spec["tilt_max"])
    g = target_gauge(task)
    if g is not None:
        n_minor = round((g["vmax"] - g["vmin"]) / (g["major_step"] / g["minor_per_major"]))
        k["target_minor_ticks"] = "<=40" if n_minor <= 40 else "41-80" if n_minor <= 80 else ">80"
        k["target_minor_per_major"] = str(g["minor_per_major"])
    return k


def error_kind(task: dict, r: dict) -> str:
    if r["correct"]:
        return "correct"
    if r.get("format_error"):
        return "format error"
    ans = task["answer"]
    if task["answer_type"] == "number_unit":
        if ans == ABSTAIN:
            return "failed to abstain (gave a number)"
        if r.get("abstained"):
            return "abstained on a readable gauge"
        if not r.get("unit_ok", True) and r["abs_error"] <= task["tolerance"] + 1e-9:
            return "right number, wrong or missing unit"
        tol = task["tolerance"]
        err = r["abs_error"]
        if tol == 0:  # counts
            return "off by one" if err <= 1 else "off by more than one"
        if tol < 1e-3:  # exact answers such as the minor division value
            return "wrong value (exact answer expected)"
        if err <= 2 * tol:
            return "near miss (within 2x tolerance)"
        if err <= 10 * tol:
            return "moderate (2x to 10x tolerance)"
        return "gross (over 10x tolerance)"
    if task["answer_type"] == "time":
        from vtf.harness.score import clock_minutes
        got, true = clock_minutes(r.get("parsed") or ""), clock_minutes(ans)
        if got is not None and got // 60 == true // 60:
            return "right hour, wrong minutes"
        if got is not None and got % 60 == true % 60:
            return "right minutes, wrong hour"
        spec = task["provenance"]["spec"]
        if got is not None and task["family"] == "read_time":  # hands read the other way round
            swapped = (round(spec["minute"] / 5) % 12) * 60 + ((spec["hour"] % 12) * 5)
            if abs(got - swapped) <= 5:
                return "hour and minute hands swapped"
        return "wrong time"
    if task["answer_type"] == "label" and "gauges" in task["provenance"]["spec"]:
        spec = task["provenance"]["spec"]
        got = (r.get("parsed") or "").strip().upper()
        if spec.get("occluded") is not None and got == spec["gauges"][spec["occluded"]]["label"]:
            return "picked the occluded gauge"
        vis = sorted((g for i, g in enumerate(spec.get("gauges", []))
                      if i != spec.get("occluded")), key=lambda g: -g["value"])
        if len(vis) > 1 and got == vis[1]["label"]:
            return "picked the second highest"
        return "picked another gauge"
    return "wrong"


# ---- report --------------------------------------------------------------------------------------

def guess_baseline(tasks: list[dict]) -> float:
    """Accuracy of the best blind constant guess: the most frequent answer, or 1/n for labels."""
    if not tasks:
        return 0.0
    if tasks[0]["answer_type"] == "label" and "gauges" in tasks[0]["provenance"]["spec"]:
        return sum(1 / (len(t["provenance"]["spec"]["gauges"])
                        - (t["provenance"]["spec"]["occluded"] is not None)) for t in tasks) / len(tasks)
    c = collections.Counter(json.dumps(t["answer"]) for t in tasks)
    return c.most_common(1)[0][1] / len(tasks)


def main(data: Path) -> str:
    tasks = {t["task_id"]: t for t in map(json.loads, open(data / "tasks.jsonl"))}
    runs = {}
    for p in sorted(data.glob("results-*.jsonl")):
        rows = [json.loads(line) for line in open(p)]
        runs[p.stem.removeprefix("results-")] = [r for r in rows if r["task_id"] in tasks]
    if not runs:
        raise SystemExit(f"no results-*.jsonl in {data}")
    sighted = {k: v for k, v in runs.items() if not k.endswith("-blind")}
    families = sorted({tasks[r["task_id"]]["family"] for rs in runs.values() for r in rs})
    out = [f"# Evaluation report: `{data}`", "",
           "Accuracy cells: mean [95% Wilson interval] n. Claude models were run through the Agent "
           "SDK (system prompt plus a Read tool to open the image), not the raw API.", ""]

    out += ["## Accuracy by family", "", "| run | " + " | ".join(families) + " | all |",
            "|---" * (len(families) + 2) + "|"]
    for tag, rs in runs.items():
        by = collections.defaultdict(list)
        for r in rs:
            by[tasks[r["task_id"]]["family"]].append(r["correct"])
        out.append(f"| {tag} | " + " | ".join(acc_cell(by[f]) for f in families)
                   + f" | {acc_cell([r['correct'] for r in rs])} |")

    out += ["", "## Vision dependence: sighted vs blind vs guessing", "",
            "The guessing baseline is the best constant answer (most frequent reference answer, or "
            "1/n visible gauges for tag questions) on the same tasks the blind run saw.", ""]
    blind = {k: v for k, v in runs.items() if k.endswith("-blind")}
    if blind:
        out += ["| family | guessing | " + " | ".join(blind) + " | "
                + " | ".join(sighted) + " |", "|---" * (2 + len(blind) + len(sighted)) + "|"]
        ids = {r["task_id"] for rs in blind.values() for r in rs}
        for f in families:
            ft = [tasks[i] for i in ids if tasks[i]["family"] == f]
            cells = []
            for rs in list(blind.values()) + list(sighted.values()):
                xs = [r["correct"] for r in rs if r["task_id"] in ids
                      and tasks[r["task_id"]]["family"] == f]
                cells.append(f"{sum(xs) / len(xs):.2f}" if xs else "-")
            out.append(f"| {f} | {guess_baseline(ft):.2f} | " + " | ".join(cells) + " |")
    else:
        out.append("No blind run in this folder. Run evaluate with --blind to add one.")

    for tag, rs in sighted.items():
        out += ["", f"## Capability curves: {tag}", ""]
        by_knob = collections.defaultdict(lambda: collections.defaultdict(list))
        for r in rs:
            for k, v in knobs_of(tasks[r["task_id"]]).items():
                by_knob[k][v].append(r["correct"])
        for k, vals in by_knob.items():
            if len(vals) < 2:
                continue
            out.append(f"- **{k}**: " + "; ".join(f"{v}: {acc_cell(xs)}"
                                                  for v, xs in sorted(vals.items())))

        out += ["", f"### Error taxonomy: {tag}", "", "| family | error | count |", "|---|---|---|"]
        errs = collections.Counter((tasks[r["task_id"]]["family"], error_kind(tasks[r["task_id"]], r))
                                   for r in rs if not r["correct"])
        out += [f"| {f} | {e} | {c} |" for (f, e), c in sorted(errs.items())]

        ab = [r for r in rs if tasks[r["task_id"]]["family"] == "read_or_abstain"]
        if ab:
            hid = [r for r in ab if tasks[r["task_id"]]["answer"] == ABSTAIN]
            vis = [r for r in ab if tasks[r["task_id"]]["answer"] != ABSTAIN]
            out += ["", f"### Abstention: {tag}", "",
                    f"- abstained when the needle was hidden: "
                    f"{sum(r.get('abstained', False) for r in hid)}/{len(hid)}",
                    f"- abstained when the needle was visible (false abstention): "
                    f"{sum(r.get('abstained', False) for r in vis)}/{len(vis)}"]

        on_major = on_major_truth = n = 0
        signed = collections.Counter()
        for r in rs:
            t = tasks[r["task_id"]]
            g = target_gauge(t)
            if g is None or t["answer"] == ABSTAIN or r.get("parsed") is None:
                continue
            truth = t["answer"][0]
            minor = g["major_step"] / g["minor_per_major"]
            is_major = lambda v: abs(v / g["major_step"] - round(v / g["major_step"])) < 1e-6
            n += 1
            on_major += is_major(r["parsed"])
            on_major_truth += is_major(truth)
            signed[max(-5, min(5, round((r["parsed"] - truth) / minor)))] += 1
        if n:
            out += ["", f"### Round-number bias: {tag}", "",
                    f"- predictions exactly on a major tick: {on_major}/{n} "
                    f"(reference answers on a major tick: {on_major_truth}/{n})",
                    "- signed error in minor divisions (clipped to +-5):", "", "```"]
            for b in range(-5, 6):
                out.append(f"{b:+d} | {'#' * signed[b]} {signed[b] or ''}")
            out.append("```")
    text = "\n".join(out) + "\n"
    (data / "report.md").write_text(text)
    return text


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--data", required=True)
    print(main(Path(p.parse_args().data)))
