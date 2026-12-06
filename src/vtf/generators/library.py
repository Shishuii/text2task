"""The generator library: list, describe, catalogue, scaffold, verify and bulk-build generators.

  python -m vtf.generators.library list
  python -m vtf.generators.library describe gauge_panel
  python -m vtf.generators.library catalog                    # writes generators/catalog.json
  python -m vtf.generators.library new thermometer --domain "industrial instruments"
  python -m vtf.generators.library verify [name ...]          # runs each contract test file
  python -m vtf.generators.library build-all --n 200 --levels 0 1 2 --out data/library --workers 8

The catalogue is what the design agent reads to decide between reusing a generator and writing one.
A generator enters REGISTRY only after `verify` passes for it (CLAUDE.md hard rule).
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

from vtf.generators.registry import REGISTRY, get_generator

ROOT = Path(__file__).resolve().parents[3]          # repo root (src/vtf/generators/library.py)
CATALOG = Path(__file__).with_name("catalog.json")


def card(name: str) -> dict:
    cls = REGISTRY[name]
    g = cls()
    meta = dict(getattr(cls, "meta", {}))
    test = meta.get("contract_test", f"tests/test_{name}_contract.py")
    return {
        "name": name, "version": g.version, **meta,
        "contract_test": test, "contract_test_exists": (ROOT / test).exists(),
        "families": [{"name": f.name, "skill": f.skill, "answer_type": f.answer_type}
                     for f in g.families()],
        "knobs": [{"name": k.name, "kind": k.kind, "levels": [str(v) for v in k.levels]}
                  for k in g.knobs()],
        "levels": 3,
    }


def catalog() -> list[dict]:
    return [card(n) for n in REGISTRY]


def summary_for_agents() -> str:
    """Compact text the design agent sees: one line per generator with its families and tags."""
    return "\n".join(f"- {c['name']} v{c['version']} [{c.get('status', '?')}] {c.get('domain', '')}: "
                     f"{c.get('description', '')} Families: "
                     f"{', '.join(f['name'] for f in c['families'])}. Tags: "
                     f"{', '.join(c.get('tags', []))}. Requires: {c.get('requires') or 'nothing'}"
                     for c in catalog())


GEN_TEMPLATE = '''"""{title} generator: spec -> image, questions, answers, domain checks.

Scaffolded by `python -m vtf.generators.library new {name}`. Fill in every TODO, then make
tests/test_{name}_contract.py pass before registering it.
"""
from __future__ import annotations

import random

from PIL import Image, ImageDraw
from pydantic import BaseModel

from vtf.core.contract import CheckResult, Family, Knob, Render


class {cls}Spec(BaseModel):
    seed: int
    level: int
    # TODO: semantic fields (decide answers) and nuisance fields (never feed an answer)


class {cls}Generator:
    name = "{name}"
    version = "0.1.0"
    meta = {{"domain": "{domain}", "image": "TODO", "description": "TODO",
             "tags": [], "status": "draft", "requires": [],
             "contract_test": "tests/test_{name}_contract.py"}}

    def knobs(self) -> list[Knob]:
        return []  # TODO: Knob(name, "semantic" | "nuisance", [easiest, ..., hardest])

    def sample_spec(self, seed: int, level: int) -> {cls}Spec:
        rng = random.Random(seed)  # all randomness from the seed
        return {cls}Spec(seed=seed, level=level)

    def render(self, s: {cls}Spec) -> Render:
        img = Image.new("RGB", (512, 512), "white")
        ImageDraw.Draw(img)  # TODO: draw the scene from the spec only
        return Render(img, {{}})

    def families(self) -> list[Family]:
        return []  # TODO: Family(name, skill, answer_type, template, program, tolerance)

    def domain_checks(self, s: {cls}Spec, r: Render) -> list[CheckResult]:
        return []  # TODO: re-measure the image with classical CV; never trust the spec alone
'''

TEST_TEMPLATE = '''"""Contract tests for {name}. Same bar as tests/test_gauge_contract.py."""
import hashlib

import pytest

from vtf.generators.{name}.generator import {cls}Generator

GEN = {cls}Generator()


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


def test_has_families_and_checks():
    s = GEN.sample_spec(0, 0)
    assert GEN.families(), "define at least one question family"
    assert GEN.domain_checks(s, GEN.render(s)), "define at least one domain check"


def test_nuisance_does_not_change_answers():
    pytest.fail("TODO: switch every nuisance knob off and assert every family's answer is unchanged")


def test_check_catches_wrong_image():
    pytest.fail("TODO: render a spec with a wrong semantic value, check it against the original spec, "
                "and assert a domain check fails")


def test_answer_balance():
    pytest.fail("TODO: assert yes/no, label and count answers are not dominated by one value")
'''


def scaffold(name: str, domain: str) -> list[Path]:
    if name in REGISTRY:
        raise SystemExit(f"{name} is already registered")
    cls = "".join(p.capitalize() for p in name.split("_"))
    pkg = ROOT / "src/vtf/generators" / name
    test = ROOT / "tests" / f"test_{name}_contract.py"
    if pkg.exists() or test.exists():
        raise SystemExit(f"refusing to overwrite {pkg} or {test}")
    pkg.mkdir(parents=True)
    (pkg / "__init__.py").touch()
    (pkg / "generator.py").write_text(GEN_TEMPLATE.format(
        name=name, cls=cls, domain=domain, title=name.replace("_", " ").capitalize()))
    test.write_text(TEST_TEMPLATE.format(name=name, cls=cls))
    return [pkg / "generator.py", test]


def verify(names: list[str]) -> dict[str, bool]:
    out = {}
    for n in names or list(REGISTRY):
        c = card(n)
        if not c["contract_test_exists"]:
            out[n] = False
            print(f"[{n}] FAIL: no contract test at {c['contract_test']}")
            continue
        p = subprocess.run([sys.executable, "-m", "pytest", "-q", str(ROOT / c["contract_test"])],
                           cwd=ROOT, capture_output=True, text=True)
        out[n] = p.returncode == 0
        last = (p.stdout.strip().splitlines() or ["?"])[-1]
        print(f"[{n}] {'PASS' if out[n] else 'FAIL'}: {last}")
    return out


def build_all(names: list[str], n: int, levels: list[int], out: Path, workers: int) -> dict:
    from vtf.harness.build import build
    stats = {}
    for name in names or list(REGISTRY):
        for lv in levels:
            d = out / name / f"l{lv}"
            stats[f"{name}/l{lv}"] = s = build(get_generator(name), n, 0, lv, d, workers=workers)
            print(f"[{name} l{lv}] {s}")
    report = out / "library_build_report.json"
    merged = json.loads(report.read_text()) if report.exists() else {}
    merged.update(stats)  # several build-all calls can share one output folder
    report.write_text(json.dumps(merged, indent=2))
    return stats


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("list")
    d = sub.add_parser("describe")
    d.add_argument("name")
    sub.add_parser("catalog")
    nw = sub.add_parser("new")
    nw.add_argument("name")
    nw.add_argument("--domain", default="TODO")
    v = sub.add_parser("verify")
    v.add_argument("names", nargs="*")
    b = sub.add_parser("build-all")
    b.add_argument("names", nargs="*")
    b.add_argument("--n", type=int, default=200)
    b.add_argument("--levels", type=int, nargs="+", default=[0, 1, 2])
    b.add_argument("--out", default="data/library")
    b.add_argument("--workers", type=int, default=1)
    a = p.parse_args()
    if a.cmd == "list":
        for c in catalog():
            print(f"{c['name']:16s} v{c['version']:6s} {c.get('status', '?'):9s} "
                  f"{len(c['families'])} families  test={'yes' if c['contract_test_exists'] else 'NO'}"
                  f"  requires={c.get('requires') or '-'}  {c.get('domain', '')}")
    elif a.cmd == "describe":
        print(json.dumps(card(a.name), indent=2))
    elif a.cmd == "catalog":
        CATALOG.write_text(json.dumps(catalog(), indent=2))
        print(f"wrote {CATALOG}")
    elif a.cmd == "new":
        for f in scaffold(a.name, a.domain):
            print("created", f)
    elif a.cmd == "verify":
        sys.exit(0 if all(verify(a.names).values()) else 1)
    else:
        build_all(a.names, a.n, a.levels, Path(a.out), a.workers)
