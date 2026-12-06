"""Evaluation runner. Clients share one method: answer(image_path | None, question) -> str.

  python -m vtf.harness.evaluate --data data/pilot --client claude_sdk --model sonnet --limit 30
  python -m vtf.harness.evaluate --data data/pilot --client ollama --model <vision-model-name>
  python -m vtf.harness.evaluate --data data/pilot --client claude_sdk --blind   # no image
  python -m vtf.harness.evaluate --data data/pilot --client claude_sdk --model claude-opus-5-5 --effort low
  python -m vtf.harness.evaluate --data data/pilot --client hf --model <hf-repo-id>   # local GPU

Local open-weight models run in the py11 conda env (torch + transformers):
  conda run -n py11 python -m vtf.harness.evaluate --data data/panel_l2 --client hf --model <repo>
"""
from __future__ import annotations

import argparse
import asyncio
import base64
import collections
import json
import threading
from pathlib import Path

import httpx
from dotenv import load_dotenv

from vtf.harness.score import score


load_dotenv()  # the SDK does not read .env by itself


class ClaudeSDKClient:
    """Uses your Claude login through the Agent SDK. The model views the image with the Read tool.
    This measures Claude inside an agent harness; say so when you report results."""

    def __init__(self, model: str, effort: str | None = None):
        self.model, self.effort = model, effort  # None = the model's own default effort

    async def answer(self, image: Path | None, question: str) -> str:
        # imported here so environments without the SDK (py11, for local models) can still run
        from claude_agent_sdk import ClaudeAgentOptions, ResultMessage, query
        if image is None:
            prompt, tools = f"{question}\n(You cannot see the image. Give your best guess.)", []
        else:
            prompt, tools = f"Use the Read tool to view {image.resolve()}, then answer.\n{question}", ["Read"]
        opts = ClaudeAgentOptions(model=self.model, effort=self.effort, tools=tools,
                                  allowed_tools=tools, max_turns=4,
                                  # a Read of a large PNG arrives base64-encoded in one message;
                                  # the SDK default (1 MB) is too small for panel images
                                  max_buffer_size=16 * 1024 * 1024,
                                  system_prompt="You answer questions about images. Do not modify files.")
        result = ""
        async for m in query(prompt=prompt, options=opts):  # drain fully so the stream closes cleanly
            if isinstance(m, ResultMessage):
                result = m.result or ""
        return result


class OllamaClient:
    """Local open-weight vision model served by Ollama (http://localhost:11434)."""

    def __init__(self, model: str, effort: str | None = None):
        self.model = model  # effort does not apply to Ollama models

    async def answer(self, image: Path | None, question: str) -> str:
        msg = {"role": "user", "content": question}
        if image is not None:
            msg["images"] = [base64.b64encode(image.read_bytes()).decode()]
        async with httpx.AsyncClient(timeout=300) as c:
            r = await c.post("http://localhost:11434/api/chat",
                             json={"model": self.model, "messages": [msg], "stream": False})
        return r.json()["message"]["content"]


class HFClient:
    """Open-weight vision-language model run locally with transformers, greedy decoding.
    `model` is a Hugging Face repo id. Images larger than MAX_PIXELS are downscaled (aspect kept),
    and the run log says so. One GPU, so calls are serialised whatever --concurrency says."""

    MAX_PIXELS = 1_300_000  # panel images are ~1.13 MP, so they pass through unchanged
    _lock = threading.Lock()

    def __init__(self, model: str, effort: str | None = None):
        import torch
        from transformers import AutoModelForImageTextToText, AutoProcessor
        self.torch = torch
        # bf16 only where the GPU does it natively (Ampere+); Turing cards such as the 2080 Ti use fp16
        cuda = torch.cuda.is_available()
        dtype = (torch.bfloat16 if cuda and torch.cuda.get_device_capability() >= (8, 0)
                 else torch.float16 if cuda else torch.float32)
        self.processor = AutoProcessor.from_pretrained(model)
        self.model = AutoModelForImageTextToText.from_pretrained(
            model, dtype=dtype, device_map="auto" if cuda else None).eval()
        print(f"[hf] loaded {model} as {dtype} on {self.model.device}")

    def _generate(self, image: Path | None, question: str) -> str:
        from PIL import Image
        content = []
        if image is not None:
            img = Image.open(image).convert("RGB")
            if img.width * img.height > self.MAX_PIXELS:
                s = (self.MAX_PIXELS / (img.width * img.height)) ** 0.5
                img = img.resize((int(img.width * s), int(img.height * s)), Image.LANCZOS)
            content.append({"type": "image", "image": img})
        else:
            question += "\n(You cannot see the image. Give your best guess.)"
        content.append({"type": "text", "text": question})
        inputs = self.processor.apply_chat_template(
            [{"role": "user", "content": content}], add_generation_prompt=True, tokenize=True,
            return_dict=True, return_tensors="pt").to(self.model.device)
        with self._lock, self.torch.inference_mode():
            out = self.model.generate(**inputs, max_new_tokens=768, do_sample=False)
        return self.processor.decode(out[0, inputs["input_ids"].shape[1]:], skip_special_tokens=True)

    async def answer(self, image: Path | None, question: str) -> str:
        return await asyncio.to_thread(self._generate, image, question)


class OpenAICompatClient:
    """Any OpenAI-compatible chat endpoint, such as a vLLM server.
    Base URL from VLLM_BASE_URL (default http://localhost:8000/v1, e.g. an `oc port-forward`),
    key from VLLM_API_KEY. Greedy decoding so reruns are comparable."""

    def __init__(self, model: str, effort: str | None = None):
        import os
        self.model = model
        self.base = os.getenv("VLLM_BASE_URL", "http://localhost:8000/v1").rstrip("/")
        self.headers = {"Authorization": f"Bearer {os.getenv('VLLM_API_KEY', 'EMPTY')}"}

    async def answer(self, image: Path | None, question: str) -> str:
        content = []
        if image is not None:
            b64 = base64.b64encode(image.read_bytes()).decode()
            content.append({"type": "image_url",
                            "image_url": {"url": f"data:image/{image.suffix.lstrip('.')};base64,{b64}"}})
        else:
            question += "\n(You cannot see the image. Give your best guess.)"
        content.append({"type": "text", "text": question})
        async with httpx.AsyncClient(timeout=600) as c:
            r = await c.post(f"{self.base}/chat/completions", headers=self.headers,
                             json={"model": self.model, "temperature": 0, "max_tokens": 4096,
                                   "messages": [{"role": "user", "content": content}]})
        r.raise_for_status()
        return r.json()["choices"][0]["message"]["content"] or ""


CLIENTS = {"claude_sdk": ClaudeSDKClient, "ollama": OllamaClient, "hf": HFClient,
           "openai": OpenAICompatClient}


async def run(data: Path, client_name: str, model: str, limit: int, blind: bool,
              effort: str | None = None, concurrency: int = 1) -> None:
    client = CLIENTS[client_name](model, effort)
    tasks = [json.loads(line) for line in open(data / "tasks.jsonl")][:limit]
    tag = f"{client_name}-{model}-{effort or 'default'}{'-blind' if blind else ''}".replace("/", "_")
    out = data / f"results-{tag}.jsonl"
    done = {json.loads(line)["task_id"] for line in open(out)} if out.exists() else set()
    by_family = collections.defaultdict(list)
    sem = asyncio.Semaphore(concurrency)
    with open(out, "a") as f:
        async def one(t: dict) -> None:
            async with sem:
                img = None if blind else data / t["image"]
                try:
                    pred = await client.answer(img, t["question"])
                except Exception as e:  # not cached, so a rerun retries it
                    print(f"[skip] {t['task_id']}: {type(e).__name__}: {str(e)[:200]}")
                    return
            s = score(t, pred)
            f.write(json.dumps({"task_id": t["task_id"], "family": t["family"],
                                "level": t["provenance"]["level"], "prediction": pred, **s}) + "\n")
            f.flush()  # each answer is cached as soon as it lands

        # cache: reruns skip answered tasks and cost nothing
        await asyncio.gather(*(one(t) for t in tasks if t["task_id"] not in done))
    for line in open(out):
        r = json.loads(line)
        by_family[r["family"]].append(r["correct"])
    for fam, xs in by_family.items():
        print(f"{tag:40s} {fam:16s} acc={sum(xs) / len(xs):.2f} (n={len(xs)})")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--data", default="data/pilot")
    p.add_argument("--client", default="claude_sdk", choices=list(CLIENTS))
    p.add_argument("--model", default="sonnet")
    p.add_argument("--limit", type=int, default=30)
    p.add_argument("--blind", action="store_true")
    p.add_argument("--effort", choices=["low", "medium", "high", "xhigh", "max"], default=None,
                   help="Claude only. Omit to use the model's default and report it as 'default'.")
    p.add_argument("--concurrency", type=int, default=1, help="Tasks answered in parallel.")
    a = p.parse_args()
    asyncio.run(run(Path(a.data), a.client, a.model, a.limit, a.blind, a.effort, a.concurrency))
