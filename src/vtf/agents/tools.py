"""Custom tools for the research agents, served in-process to the Claude Agent SDK."""
from __future__ import annotations

import json
import re
import subprocess
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any

import httpx
from claude_agent_sdk import create_sdk_mcp_server, tool

SOURCES_DIR = Path("runs/current/sources")


def _text(t: str) -> dict[str, Any]:
    return {"content": [{"type": "text", "text": t}]}


@tool("arxiv_search", "Search arXiv. Returns title, id, year, abstract for each hit.",
      {"query": str, "max_results": int})
async def arxiv_search(args: dict[str, Any]) -> dict[str, Any]:
    async with httpx.AsyncClient(timeout=30) as c:
        r = await c.get("https://export.arxiv.org/api/query",
                        params={"search_query": f"all:{args['query']}",
                                "max_results": args.get("max_results", 10)})
    ns = {"a": "http://www.w3.org/2005/Atom"}
    hits = [{"title": " ".join(e.findtext("a:title", "", ns).split()),
             "id": e.findtext("a:id", "", ns), "published": e.findtext("a:published", "", ns)[:10],
             "abstract": " ".join(e.findtext("a:summary", "", ns).split())[:800]}
            for e in ET.fromstring(r.text).findall("a:entry", ns)]
    return _text(json.dumps(hits, indent=1))


@tool("s2_search", "Search Semantic Scholar. Returns title, year, citations, url, abstract.",
      {"query": str, "limit": int})
async def s2_search(args: dict[str, Any]) -> dict[str, Any]:
    async with httpx.AsyncClient(timeout=30) as c:
        r = await c.get("https://api.semanticscholar.org/graph/v1/paper/search",
                        params={"query": args["query"], "limit": args.get("limit", 10),
                                "fields": "title,year,citationCount,url,abstract,externalIds"})
    return _text(r.text[:20000])


@tool("hf_dataset_search", "Search Hugging Face Hub datasets by keyword.", {"query": str})
async def hf_dataset_search(args: dict[str, Any]) -> dict[str, Any]:
    from huggingface_hub import HfApi
    ids = [d.id for d in HfApi().list_datasets(search=args["query"], limit=20)]
    return _text(json.dumps(ids))


@tool("fetch_source", "Download a paper or page as raw text and save it for quote checking. "
      "Use for every source you will cite. Returns the saved path and the first 3000 chars.",
      {"url": str, "slug": str})
async def fetch_source(args: dict[str, Any]) -> dict[str, Any]:
    SOURCES_DIR.mkdir(parents=True, exist_ok=True)
    async with httpx.AsyncClient(timeout=60, follow_redirects=True) as c:
        r = await c.get(args["url"])
    if "pdf" in r.headers.get("content-type", ""):
        import io
        from pypdf import PdfReader
        text = "\n".join(p.extract_text() or "" for p in PdfReader(io.BytesIO(r.content)).pages)
    else:
        from bs4 import BeautifulSoup
        text = BeautifulSoup(r.text, "html.parser").get_text(" ")
    path = SOURCES_DIR / f"{args['slug']}.txt"
    path.write_text(text)
    return _text(f"saved: {path}\n\n{text[:3000]}")


def _norm(s: str) -> str:
    return re.sub(r"\s+", " ", s).strip().lower()


def quote_check(source_path: str, quotes: list[str]) -> dict[str, bool]:
    """Deterministic: does each quoted span literally appear in the saved source?"""
    hay = _norm(Path(source_path).read_text())
    return {q: _norm(q) in hay for q in quotes}


@tool("run_contract_tests", "Run the contract tests for a generator package and return the report.",
      {"test_path": str})
async def run_contract_tests(args: dict[str, Any]) -> dict[str, Any]:
    from vtf.agents import remote
    if remote.enabled():  # VTF_REMOTE=1: run on the cluster worker (32 CPUs) with the synced code
        p = remote.run(f"python -m pytest -q -p no:cacheprovider -n {remote.WORKERS} "
                       f"{args['test_path']}", timeout=1800)
        return _text(f"[ran on the cluster worker, {remote.WORKERS} parallel processes]\nexit={p.returncode}\n{p.stdout[-6000:]}\n"
                     f"{p.stderr[-2000:]}")
    p = subprocess.run(["python", "-m", "pytest", "-q", args["test_path"]],
                       capture_output=True, text=True, timeout=900)
    return _text(f"exit={p.returncode}\n{p.stdout[-6000:]}\n{p.stderr[-2000:]}")


research_server = create_sdk_mcp_server(
    name="research", version="0.1.0",
    tools=[arxiv_search, s2_search, hf_dataset_search, fetch_source])
build_server = create_sdk_mcp_server(name="build", version="0.1.0", tools=[run_contract_tests])
