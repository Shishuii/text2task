"""Turn built task datasets into fine-tuning conversations, and cut fixed evaluation subsets.

Targets are the reference answers from program(spec), written in the 'Answer: ...' form the
questions ask for. Every target is checked with the scorer before it is kept, so the model is
only ever trained on text that scores as correct.

    python -m vtf.train.make_sft train --root /data/ft_data --out /data/ft_data/train.jsonl
    python -m vtf.train.make_sft eval --lib /data/library --out /data/ft_eval --images 60
"""
from __future__ import annotations

import argparse
import collections
import json
import random
from pathlib import Path

from vtf.harness.score import score


def fmt_number(v: float) -> str:
    if float(v).is_integer():
        return str(int(v))
    return f"{v:.6f}".rstrip("0").rstrip(".")


def target(row: dict) -> str:
    a, t = row["answer"], row["answer_type"]
    if t == "number_unit" and isinstance(a, (list, tuple)):
        v, u = a
        u = {"deg": "degrees"}.get(u, u)
        return f"Answer: {fmt_number(v)} {u}".rstrip()
    return f"Answer: {a}"


def dataset_dirs(root: Path) -> list[Path]:
    return sorted(p.parent for p in root.glob("*/l*/tasks.jsonl"))


def cmd_train(a: argparse.Namespace) -> None:
    rng = random.Random(0)
    convs, bad, per_gen = [], collections.Counter(), collections.Counter()
    for d in dataset_dirs(Path(a.root)):
        by_img = collections.defaultdict(list)
        for line in open(d / "tasks.jsonl"):
            r = json.loads(line)
            ans = target(r)
            if not score(r, ans)["correct"]:
                bad[d.parent.name] += 1
                continue
            by_img[r["image"]].append({"q": r["question"], "a": ans})
        for img, turns in by_img.items():
            rng.shuffle(turns)
            convs.append({"image": str((d / img).resolve()), "gen": d.parent.name, "turns": turns})
            per_gen[d.parent.name] += len(turns)
    rng.shuffle(convs)
    with open(a.out, "w") as f:
        for c in convs:
            f.write(json.dumps(c) + "\n")
    print(json.dumps({"images": len(convs), "questions": sum(per_gen.values()),
                      "per_generator": per_gen, "targets_failing_scorer": bad}))


def cmd_eval(a: argparse.Namespace) -> None:
    """First N images (all their questions) of every test dataset, image paths made absolute."""
    out = Path(a.out)
    summary = {}
    for d in dataset_dirs(Path(a.lib)):
        rows, imgs = [], []
        for line in open(d / "tasks.jsonl"):
            r = json.loads(line)
            if r["image"] not in imgs:
                if len(imgs) == a.images:
                    continue
                imgs.append(r["image"])
            r["image"] = str((d / r["image"]).resolve())
            rows.append(r)
        o = out / d.parent.name / d.name
        o.mkdir(parents=True, exist_ok=True)
        with open(o / "tasks.jsonl", "w") as f:
            for r in rows:
                f.write(json.dumps(r) + "\n")
        summary[f"{d.parent.name}/{d.name}"] = len(rows)
    print(json.dumps(summary))


def main() -> None:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    t = sub.add_parser("train")
    t.add_argument("--root", required=True)
    t.add_argument("--out", required=True)
    e = sub.add_parser("eval")
    e.add_argument("--lib", required=True)
    e.add_argument("--out", required=True)
    e.add_argument("--images", type=int, default=60)
    a = ap.parse_args()
    {"train": cmd_train, "eval": cmd_eval}[a.cmd](a)


if __name__ == "__main__":
    main()
