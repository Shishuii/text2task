import asyncio
import importlib

import pytest

from vtf.agents import orchestrator as O

LEVELS = {"low", "medium", "high", "xhigh", "max"}


def _load(monkeypatch, economy: bool):
    """Reload the orchestrator under a known VTF_ECONOMY setting.

    ROLES, AGENTS and BUILD_EFFORT_LADDER are fixed at import time from VTF_ECONOMY, and the
    orchestrator runs this suite in a subprocess that inherits its environment. Without the
    reload, a run started with VTF_ECONOMY=1 checks economy values against default expectations.
    """
    if economy:
        monkeypatch.setenv("VTF_ECONOMY", "1")
    else:
        monkeypatch.delenv("VTF_ECONOMY", raising=False)
    return importlib.reload(O)


@pytest.fixture(autouse=True)
def _restore_module():
    yield
    importlib.reload(O)  # monkeypatch has restored the env by now; match the module to it


def _run_escalation(mod, monkeypatch, tmp_path, results):
    calls, it = [], iter(results)

    async def fake_stage(name, prompt, run_dir, *, role, allowed, budget=3.0, effort=None):
        calls.append((name, effort, "still fail" in prompt))

    monkeypatch.setattr(mod, "run_stage", fake_stage)
    monkeypatch.setattr(mod, "contract_tests_pass", lambda: next(it))
    return asyncio.run(mod.build_with_escalation("build it", tmp_path)), calls


def test_roles_have_valid_models_and_efforts(monkeypatch):
    m = _load(monkeypatch, economy=False)
    for role, (model, effort) in m.ROLES.items():
        assert model.startswith("claude-") and effort in LEVELS, role
    assert m.ROLES["critic"][1] == "xhigh" and m.ROLES["designer"][1] == "high"
    assert m.AGENTS["critic"].effort == "xhigh" and m.AGENTS["scout"].effort == "low"


def test_economy_roles_are_valid(monkeypatch):
    m = _load(monkeypatch, economy=True)
    for role, (model, effort) in m.ROLES.items():
        assert model.startswith("claude-") and effort in LEVELS, role
    assert m.BUILD_EFFORT_LADDER == ["medium", "high"]
    assert m.AGENTS["critic"].effort == m.ROLES["critic"][1]


def test_build_escalates_effort_only_after_failures(monkeypatch, tmp_path):
    m = _load(monkeypatch, economy=False)
    ok, calls = _run_escalation(m, monkeypatch, tmp_path,
                                [(False, "1 failed"), (False, "1 failed"), (True, "ok")])
    assert ok
    assert calls == [("build-1", "medium", False), ("build-2", "medium", True), ("build-3", "high", True)]


def test_economy_build_escalates_then_gives_up(monkeypatch, tmp_path):
    m = _load(monkeypatch, economy=True)
    ok, calls = _run_escalation(m, monkeypatch, tmp_path,
                                [(False, "1 failed"), (False, "1 failed"), (True, "ok")])
    assert not ok
    assert calls == [("build-1", "medium", False), ("build-2", "high", True)]
