"""Human audit: export a stratified sample for people to answer, then score their answers.

  # 1. export 150 tasks, stratified by (dataset, level, family); answers go to a separate key file
  python -m vtf.harness.audit export --data data/panel_l1 data/panel_l2 --n 150 --out data/audit

  # 2. two people fill the 'answer' column of their own copy of audit_sheet.csv, then:
  python -m vtf.harness.audit score --out data/audit --sheets alice.csv bob.csv

Annotators write answers the way a model would after 'Answer:' (for example '42 psi', 'PI-381',
'3', 'cannot be determined'). The same deterministic scorer grades people and models.
"""
from __future__ import annotations

import argparse
import collections
import csv
import json
import random
import shutil
from pathlib import Path

from vtf.harness.score import score


def export(datas: list[Path], n: int, out: Path, seed: int = 0) -> None:
    strata = collections.defaultdict(list)
    for d in datas:
        for line in open(d / "tasks.jsonl"):
            t = json.loads(line)
            t["_data"] = str(d)
            strata[(str(d), t["provenance"]["level"], t["family"])].append(t)
    rng = random.Random(seed)
    keys = sorted(strata)
    per, extra = divmod(n, len(keys))
    picked = []
    for i, k in enumerate(keys):  # equal allocation per stratum, remainder spread over the first few
        picked += rng.sample(strata[k], min(len(strata[k]), per + (i < extra)))
    rng.shuffle(picked)
    (out / "images").mkdir(parents=True, exist_ok=True)
    with open(out / "audit_sheet.csv", "w", newline="") as fs, open(out / "answer_key.jsonl", "w") as fk:
        w = csv.writer(fs)
        w.writerow(["audit_id", "image", "question", "answer", "notes"])
        for i, t in enumerate(picked):
            aid = f"A{i:04d}"
            src = Path(t["_data"]) / t["image"]
            dst = out / "images" / f"{aid}{src.suffix}"
            shutil.copyfile(src, dst)
            w.writerow([aid, f"images/{dst.name}", t["question"], "", ""])
            fk.write(json.dumps({"audit_id": aid, **{k: v for k, v in t.items() if k != "_data"},
                                 "source_data": t["_data"]}) + "\n")
    print(f"wrote {len(picked)} tasks from {len(keys)} strata to {out}/audit_sheet.csv "
          f"(answer key: {out}/answer_key.jsonl; do not share it with annotators)")


def _grade(key: dict, sheet: Path) -> dict[str, dict]:
    graded = {}
    for row in csv.DictReader(open(sheet, newline="")):
        if row["audit_id"] in key and row["answer"].strip():
            t = key[row["audit_id"]]
            graded[row["audit_id"]] = {"family": t["family"], "answer": row["answer"].strip(),
                                       **score(t, "Answer: " + row["answer"].strip())}
    return graded


def score_sheets(out: Path, sheets: list[Path]) -> str:
    key = {t["audit_id"]: t for t in map(json.loads, open(out / "answer_key.jsonl"))}
    graded = {s.stem: _grade(key, s) for s in sheets}
    lines = ["# Human audit", "", f"{len(key)} tasks in the audit set.", "",
             "| annotator | answered | accuracy | " + " | ".join(
                 sorted({t["family"] for t in key.values()})) + " |"]
    fams = sorted({t["family"] for t in key.values()})
    lines.append("|---" * (3 + len(fams)) + "|")
    for name, g in graded.items():
        by = collections.defaultdict(list)
        for r in g.values():
            by[r["family"]].append(r["correct"])
        acc = sum(r["correct"] for r in g.values()) / max(1, len(g))
        lines.append(f"| {name} | {len(g)} | {acc:.2f} | " + " | ".join(
            f"{sum(by[f]) / len(by[f]):.2f}" if by[f] else "-" for f in fams) + " |")
    if len(graded) >= 2:
        (a, ga), (b, gb) = list(graded.items())[:2]
        both = sorted(set(ga) & set(gb))
        if both:
            agree = sum(ga[i]["correct"] == gb[i]["correct"] for i in both)
            p_a = sum(ga[i]["correct"] for i in both) / len(both)
            p_b = sum(gb[i]["correct"] for i in both) / len(both)
            pe = p_a * p_b + (1 - p_a) * (1 - p_b)
            kappa = (agree / len(both) - pe) / (1 - pe) if pe < 1 else 1.0
            both_wrong = [i for i in both if not ga[i]["correct"] and not gb[i]["correct"]]
            lines += ["", f"## Agreement: {a} vs {b}", "",
                      f"- tasks answered by both: {len(both)}",
                      f"- same correctness verdict: {agree}/{len(both)} "
                      f"(Cohen's kappa on correctness: {kappa:.2f})",
                      f"- both wrong (check these tasks for a generator or question bug): "
                      f"{len(both_wrong)}"]
            lines += [f"  - {i}: {key[i]['family']}, reference {key[i]['answer']}, "
                      f"{a}: {ga[i]['answer']!r}, {b}: {gb[i]['answer']!r}" for i in both_wrong]
    text = "\n".join(lines) + "\n"
    (out / "audit_report.md").write_text(text)
    return text


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    sub = p.add_subparsers(dest="cmd", required=True)
    e = sub.add_parser("export")
    e.add_argument("--data", nargs="+", required=True)
    e.add_argument("--n", type=int, default=150)
    e.add_argument("--out", default="data/audit")
    e.add_argument("--seed", type=int, default=0)
    s = sub.add_parser("score")
    s.add_argument("--out", default="data/audit")
    s.add_argument("--sheets", nargs="+", required=True)
    a = p.parse_args()
    if a.cmd == "export":
        export([Path(d) for d in a.data], a.n, Path(a.out), a.seed)
    else:
        print(score_sheets(Path(a.out), [Path(x) for x in a.sheets]))
