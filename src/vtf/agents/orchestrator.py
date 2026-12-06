"""Stage-by-stage orchestrator. Python owns the workflow and the checkpoints; agents do one stage each.

Usage:  python -m vtf.agents.orchestrator "create a dataset for me to recognise meters"
        python -m vtf.agents.orchestrator --resume runs/<id>   # skip stages whose outputs exist
Set VTF_ECONOMY=1 to spend less Claude usage: cheaper models on the low-risk roles, fewer sources
read, a shorter build ladder. Heavy compute (full builds, calibration) belongs on the server.
"""
from __future__ import annotations

import asyncio
import datetime as dt
import importlib
import json
import os
import subprocess
import sys
from pathlib import Path

from dotenv import load_dotenv
from claude_agent_sdk import AgentDefinition, ClaudeAgentOptions, ResultMessage, query

from vtf.agents import tools as T
from vtf.generators import library as LIB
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
N_CANDIDATES, N_READ = 12, 8
BUDGET = {"research": 6.0, "design": 4.0, "build": 8.0}

ECONOMY = os.environ.get("VTF_ECONOMY") == "1"
if ECONOMY:  # quote_check, the checkpoints and the contract tests still guard every stage
    ROLES.update({
        "intake":   (SONNET, "low"),
        "research": (HAIKU, "low"),
        "reader":   (SONNET, "low"),
        "designer": (OPUS, "medium"),
        "critic":   (SONNET, "high"),
    })
    BUILD_EFFORT_LADDER = ["medium", "high"]
    N_CANDIDATES, N_READ = 8, 5
    BUDGET = {"research": 3.0, "design": 3.0, "build": 6.0}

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
    result = None
    with open(run_dir / f"{name}.log", "w") as log:
        async for m in query(prompt=prompt, options=opts):  # drain fully so the stream closes cleanly
            log.write(repr(m) + "\n")
            if isinstance(m, ResultMessage):
                print(f"[{name}] {model} @ {effort}: {m.subtype}, turns={m.num_turns}, "
                      f"est. cost ${m.total_cost_usd}")
                result = m
    return result


def checkpoint(what: str, path: Path) -> None:
    print(f"\n=== CHECKPOINT: {what} ===\nReview {path}")
    if input("Approve and continue? [y/N] ").strip().lower() != "y":
        sys.exit("Stopped at checkpoint. Edit the file, then rerun.")


def contract_tests_pass() -> tuple[bool, str]:
    # The full suite takes over 15 minutes once the chart tests are in, so allow an hour; a timeout
    # counts as a failure with a report, never a crash that loses the run.
    try:
        p = subprocess.run([sys.executable, "-m", "pytest", "-q", "tests"],
                           capture_output=True, text=True, timeout=3600)
    except subprocess.TimeoutExpired as e:
        out = e.stdout.decode() if isinstance(e.stdout, bytes) else (e.stdout or "")
        return False, f"pytest timed out after {e.timeout:.0f} s\n{out[-3500:]}"
    return p.returncode == 0, p.stdout[-4000:]


async def build_with_escalation(prompt: str, run_dir: Path) -> bool:
    """Write a generator, raising effort only if the contract tests keep failing."""
    feedback = ""
    for attempt, effort in enumerate(BUILD_EFFORT_LADDER, 1):
        await run_stage(f"build-{attempt}", prompt + feedback, run_dir, role="builder",
                        effort=effort, budget=BUDGET["build"],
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
        # readers have written either evidence[].quote or quotes[].verbatim_quote; accept both
        items = card.get("evidence") or card.get("quotes") or []
        quotes = [e.get("quote") or e.get("verbatim_quote") for e in items if isinstance(e, dict)]
        quotes = [q for q in quotes if q]
        src = card.get("source_text_path") or str(run_dir / "sources" / f"{card.get('slug', card_path.stem)}.txt")
        found = T.quote_check(src, quotes) if quotes and Path(src).exists() else {q: False for q in quotes}
        report[card_path.stem] = {"quotes": len(quotes), "verified": sum(found.values()),
                                  "unverified": [q for q, ok in found.items() if not ok]}
    (run_dir / "cards_verification.json").write_text(json.dumps(report, indent=2))
    return report


async def main(request: str, resume: Path | None = None) -> None:
    run_dir = resume or Path("runs") / dt.datetime.now().strftime("%Y%m%d-%H%M%S")
    (run_dir / "cards").mkdir(parents=True, exist_ok=True)
    T.SOURCES_DIR = run_dir / "sources"
    print(f"run {run_dir} economy={ECONOMY}")

    def done(f: str) -> bool:  # resume: a stage whose output exists was already run and approved
        return resume is not None and (run_dir / f).exists()

    # 1 Understand
    if done("brief.json"):
        print("brief.json exists, skipping intake")
    else:
      await run_stage("intake", f"Request: {request!r}. Write {run_dir}/brief.json with keys: "
                    "request, purpose (evaluate|train), domain, skills, answer_types, realism, "
                    "size {pilot, full}, constraints, models_to_test. Ask nothing; state assumptions "
                    "in an 'assumptions' list.", run_dir, role="intake", allowed=["Read", "Write"])
      checkpoint("brief", run_dir / "brief.json")

    # 2 Research
    if resume is not None and any((run_dir / "cards").glob("*.json")):
        print("cards exist, skipping research")
    else:
      await run_stage("research", f"Read {run_dir}/brief.json. Use the scout agent to write "
                    f"{run_dir}/sources.json (top {N_CANDIDATES} candidates). Then run one reader "
                    f"agent per top-{N_READ} source, in parallel, each writing "
                    f"{run_dir}/cards/<slug>.json.",
                    run_dir, role="research", budget=BUDGET["research"],
                    allowed=["Read", "Write", "Agent", "WebSearch", "mcp__research__*"])
    print(json.dumps(verify_cards(run_dir), indent=1))

    # 3 Design
    if done("design.json"):
        print("design.json exists, skipping design")
    else:
      await run_stage("design", f"Read {run_dir}/brief.json, the cards in {run_dir}/cards and "
                    f"{run_dir}/cards_verification.json (ignore unverified claims). Generator "
                    f"library (reuse one if it fits; run `python -m vtf.generators.library "
                    f"describe <name>` for knobs):\n{LIB.summary_for_agents()}\n"
                    f"Write {run_dir}/design.md and "
                    f"{run_dir}/design.json with: reuse_generator (name or null), backend, "
                    "question_families (name, skill, answer_type, program description, tolerance "
                    "rule), knobs (name, kind, levels), gates, novelty_vs_prior_art. Then ask the "
                    f"critic agent to review it into {run_dir}/review.md and revise the design.",
                    run_dir, role="designer", budget=BUDGET["design"],
                    allowed=["Read", "Write", "Edit", "Agent"])
    checkpoint("design", run_dir / "design.md")

    # 4 Build (reuse first, write code only if needed)
    design = json.loads((run_dir / "design.json").read_text())
    name = design.get("reuse_generator")
    if name not in REG.REGISTRY:
        prompt = (f"Implement the generator in {run_dir}/design.json. Start by running "
                  "`python -m vtf.generators.library new <name> --domain <domain>`, which creates "
                  "src/vtf/generators/<name>/generator.py and a failing contract test skeleton; "
                  "fill in every TODO and set meta['status'] to 'verified' only when tests pass. "
                  "Follow the TaskGenerator contract in "
                  "src/vtf/core/contract.py and the gauge generator as a pattern. Write "
                  "tests/test_<name>_contract.py mirroring tests/test_gauge_contract.py. Call "
                  "run_contract_tests until they pass, then register it in "
                  "src/vtf/generators/registry.py and add "
                  f"\"generator_name\": \"<name>\" to {run_dir}/design.json.")
        from vtf.agents import remote
        if remote.enabled():
            prompt += (" Heavy work runs on the cluster worker: run tests only through "
                       "run_contract_tests (it syncs the code and runs pytest on the worker with 30 "
                       "parallel processes, so keep tests independent of each other). Do not run pytest, Blender or large renders locally; a quick "
                       "single-scene smoke check with python is fine.")
        if not await build_with_escalation(prompt, run_dir):
            sys.exit(f"Build failed after {len(BUILD_EFFORT_LADDER)} attempts; "
                     f"see {run_dir}/build-*.log")
        name = json.loads((run_dir / "design.json").read_text()).get("generator_name", name)

    # 5 Verify (pure code, no model in this path)
    importlib.reload(REG)  # pick up a generator the build agent just registered
    from vtf.agents import remote
    if remote.enabled():  # VTF_REMOTE=1: render the pilot on the cluster worker, fetch it back
        rdir = f"/data/runs/{run_dir.name}/pilot"
        p = remote.run(f"rm -rf {rdir} && python -m vtf.harness.build --generator {name} --n 200 "
                       f"--seed 10000 --level 1 --out {rdir} --workers {remote.WORKERS}", timeout=7200)
        if p.returncode != 0:
            sys.exit(f"remote pilot build failed:\n{p.stdout[-3000:]}\n{p.stderr[-3000:]}")
        remote.fetch(rdir, run_dir / "pilot")
        stats = (p.stdout.strip().splitlines() or ["(no output)"])[-1] + " [built on the cluster worker]"
    else:
        stats = build(REG.get_generator(name), n=200, seed0=10_000, level=1, out=run_dir / "pilot")
    print("pilot build:", stats)
    checkpoint("verified pilot sample", run_dir / "pilot")


if __name__ == "__main__":
    args = sys.argv[1:]
    if args[:1] == ["--resume"]:
        asyncio.run(main("", resume=Path(args[1])))
    else:
        asyncio.run(main(" ".join(args) or "create a dataset for me to recognise meters"))
