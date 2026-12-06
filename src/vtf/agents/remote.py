"""Run the orchestrator's heavy steps (contract tests, pilot build) on the cluster worker.

Enabled with VTF_REMOTE=1. Code is copied with deploy/worker/sync.sh (code only: never data, .kube,
server_details.txt or .env); commands run in the worker pod's /data/vtf. Only the repo-local
kubeconfig is used.
"""
from __future__ import annotations

import os
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
WORKERS = 30   # the worker pod sees all 32 node CPUs; leave 2 for vLLM and the shell
NS = "vtf-models"


def enabled() -> bool:
    return os.environ.get("VTF_REMOTE") == "1"


def _env() -> dict:
    return {**os.environ, "KUBECONFIG": str(ROOT / ".kube" / "config")}


def _pod() -> str:
    out = subprocess.run(["oc", "-n", NS, "get", "pod", "-l", "app=vtf-worker", "-o", "name"],
                         capture_output=True, text=True, env=_env(), check=True).stdout
    return out.split()[0].split("/", 1)[1]


def sync() -> None:
    subprocess.run(["bash", str(ROOT / "deploy/worker/sync.sh")], cwd=ROOT, env=_env(),
                   capture_output=True, text=True, check=True)


def run(cmd: str, timeout: int) -> subprocess.CompletedProcess:
    """Run a shell command in the worker's /data/vtf after syncing the current code."""
    sync()
    return subprocess.run(["oc", "-n", NS, "exec", _pod(), "--", "bash", "-c",
                           f"cd /data/vtf && export PYTHONPATH=/data/pylib-cpu${{PYTHONPATH:+:$PYTHONPATH}} && {cmd}"],
                          capture_output=True, text=True, env=_env(), timeout=timeout)


def fetch(remote_dir: str, local_dir: Path) -> None:
    """Copy a directory from the worker (tar stream) into local_dir."""
    local_dir.mkdir(parents=True, exist_ok=True)
    tar = subprocess.Popen(["oc", "-n", NS, "exec", _pod(), "--", "tar", "c", "-C", remote_dir, "."],
                           stdout=subprocess.PIPE, env=_env())
    subprocess.run(["tar", "x", "-C", str(local_dir)], stdin=tar.stdout, check=True)
    tar.wait()
