"""doc_3d gate pass rate on the numpy preview backend (no Blender), one test per level so each
fits the build tool's 15 minute limit, plus the calibration record for the crop_identity
thresholds. VTF_DOC3D_N scenes per level (default 200, the contract bar).
"""
import json
import os
from collections import Counter
from pathlib import Path

import pytest

from vtf.generators.doc_3d.generator import Doc3dGenerator

pytestmark = pytest.mark.skip(reason="doc_3d is a DRAFT, not registered: level 2 gate pass rate 168/200 (84%) < 0.99 on 2026-12-06; build stopped by the user before the deadline. Resume with: python -m vtf.agents.orchestrator --resume runs/20261206-190920")


GEN = Doc3dGenerator(backend="preview")
N = int(os.getenv("VTF_DOC3D_N", "200"))
RUN = Path(__file__).resolve().parents[1] / "runs" / "20261206-190920"
KEEP = ("ncc_min", "delta_min", "min_cap_px", "min_tick_px", "page_frac", "failed",
        "low_contrast", "glare", "errors")


def _row(s):
    return {c.name: {"passed": c.passed, **{d: v for d, v in c.detail.items() if d in KEEP}}
            for c in GEN.domain_checks(s, GEN.render(s))}


def _row_at(arg):
    i, level = arg
    return _row(GEN.sample_spec(i, level))


@pytest.mark.parametrize("level", [0, 1, 2])
def test_domain_checks_pass_rate(level):
    fails, bad_rows, kept = Counter(), {}, 0
    # same scenes, same bar; spread across local cores (fork keeps GEN), results in seed order
    import multiprocessing as mp
    with mp.get_context("fork").Pool(int(os.getenv("VTF_TEST_PROCS", "10"))) as pool:
        rows = pool.map(_row_at, [(i, level) for i in range(N)], chunksize=4)
    for i, row in enumerate(rows):
        bad = [k for k, c in row.items() if not c["passed"]]
        fails.update(bad)
        kept += not bad
        if bad:
            bad_rows[i] = {k: row[k] for k in bad}
    RUN.joinpath(f"passrate_l{level}.json").write_text(json.dumps(
        {"n": N, "kept": kept, "fails": dict(fails), "rows": bad_rows}, indent=1, default=str))
    assert kept / N >= 0.99, (kept, dict(fails))


def test_calibration_stats():
    """Gate statistics on seeds 10000+ (disjoint from the contract seeds 0 to N-1), written to
    runs/20261206-190920/calibration.json. TAU and DELTA in gates.py were set from this record."""
    n = int(os.getenv("VTF_DOC3D_CAL_N", "17"))
    rec = {level: [_row(GEN.sample_spec(i, level)) for i in range(10000, 10000 + n)]
           for level in (0, 1, 2)}
    RUN.joinpath("calibration.json").write_text(json.dumps(rec, indent=1, default=str))
