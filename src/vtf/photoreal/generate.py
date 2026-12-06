"""GPU step with Qwen-Image-Edit-2511 (Apache-2.0) plus the 8-step Lightning LoRA.

--mode scenes (default): photograph a BLANK marked page in many settings (scenes.py); charts are
  put on the pages later by composite.py, so the model never touches chart content.
    python -m vtf.photoreal.generate scenes --n 600 --out /data/photoreal/scenes --refs /data/photo_refs
--mode direct: ask the model to photograph the chart itself. Kept for comparison only: in the pilot
  it redrew chart content in 20 of 20 images and the gate kept none.

    python -m vtf.photoreal.generate --src /data/library/chart_bar/l1 --out /data/photoreal/chart_bar/l1 \
        --refs /data/photo_refs --per-scene 2 --scenes 200
Resumable: existing candidates are skipped. Writes <out>/raw/*.jpg and <out>/candidates.jsonl.
"""
from __future__ import annotations

import argparse
import json
import math
import time
from pathlib import Path

import torch
from PIL import Image

from vtf.photoreal.scenes import blank_page, scene_prompt
from vtf.photoreal.variations import sample_variation

BASE = "Qwen/Qwen-Image-Edit-2511"
LORA = ("lightx2v/Qwen-Image-Edit-2511-Lightning",
        "Qwen-Image-Edit-2511-Lightning-8steps-V1.0-bf16.safetensors")
NEG = "text changes, wrong numbers, extra labels, blurry chart, covered chart, cropped chart"


def load_pipe(steps_mode: str):
    from diffusers import FlowMatchEulerDiscreteScheduler, QwenImageEditPlusPipeline
    if steps_mode == "lightning":
        sched = FlowMatchEulerDiscreteScheduler.from_config({   # Qwen-Image-Lightning settings
            "base_image_seq_len": 256, "base_shift": math.log(3), "invert_sigmas": False,
            "max_image_seq_len": 8192, "max_shift": math.log(3), "num_train_timesteps": 1000,
            "shift": 1.0, "shift_terminal": None, "stochastic_sampling": False,
            "time_shift_type": "exponential", "use_beta_sigmas": False,
            "use_dynamic_shifting": True, "use_exponential_sigmas": False,
            "use_karras_sigmas": False})
        pipe = QwenImageEditPlusPipeline.from_pretrained(BASE, scheduler=sched,
                                                         torch_dtype=torch.bfloat16)
        pipe.load_lora_weights(LORA[0], weight_name=LORA[1])
        pipe.fuse_lora()
    else:
        pipe = QwenImageEditPlusPipeline.from_pretrained(BASE, torch_dtype=torch.bfloat16)
    pipe.to("cuda")
    pipe.set_progress_bar_config(disable=True)
    return pipe


def run_scenes(pipe, a, refs, steps, cfg) -> None:
    out = Path(a.out)
    (out / "raw").mkdir(parents=True, exist_ok=True)
    page = blank_page()
    log = open(out / "scenes.jsonl", "a")
    t0, done = time.time(), 0
    for i in range(a.n):
        name = f"scene_{i:05d}.jpg"
        if (out / "raw" / name).exists():
            continue
        v = sample_variation(f"scene{i}", 0, refs)
        v["prompt"] = scene_prompt(v)
        images = [page] + ([Image.open(v["ref"]).convert("RGB")] if v["ref"] else [])
        g = torch.Generator("cuda").manual_seed(v["seed"])
        res = pipe(image=images, prompt=v["prompt"], negative_prompt=NEG, num_inference_steps=steps,
                   true_cfg_scale=cfg, generator=g, height=a.height, width=a.width).images[0]
        res.save(out / "raw" / name, quality=94)
        log.write(json.dumps({"scene": name, **v, "model": BASE, "mode": a.mode,
                              "steps": steps}) + "\n")
        log.flush()
        done += 1
        if done % 20 == 0:
            print(f"{out}: {done} scenes in {time.time() - t0:.0f}s", flush=True)
    print(f"DONE scenes {out}: {done} new in {time.time() - t0:.0f}s", flush=True)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("what", choices=["scenes", "direct"])
    ap.add_argument("--n", type=int, default=600, help="scenes: how many")
    ap.add_argument("--out", default="/data/photoreal/scenes")
    ap.add_argument("--width", type=int, default=1536)
    ap.add_argument("--height", type=int, default=1152)
    ap.add_argument("--src", nargs="*", default=[], help="direct: built dataset dirs")
    ap.add_argument("--out-root", default="/data/photoreal", help="direct: <out-root>/<gen>/<level>")
    ap.add_argument("--refs", default="/data/photo_refs")
    ap.add_argument("--per-scene", type=int, default=2)
    ap.add_argument("--scenes", type=int, default=200)
    ap.add_argument("--mode", choices=["lightning", "full"], default="lightning")
    a = ap.parse_args()
    refs = sorted(str(p) for p in Path(a.refs).glob("ref_*.jpg"))
    pipe = load_pipe(a.mode)
    steps, cfg = (8, 1.0) if a.mode == "lightning" else (40, 4.0)
    if a.what == "scenes":
        run_scenes(pipe, a, refs, steps, cfg)
        return
    for src in map(Path, a.src):
        out = Path(a.out_root) / src.parent.name / src.name
        (out / "raw").mkdir(parents=True, exist_ok=True)
        scenes = []
        for line in open(src / "tasks.jsonl"):
            img = json.loads(line)["image"]
            if img not in scenes:
                scenes.append(img)
        scenes = scenes[:a.scenes]
        log = open(out / "candidates.jsonl", "a")
        t0, done = time.time(), 0
        for img in scenes:
            scene = Path(img).stem
            chart = Image.open(src / img).convert("RGB")
            for k in range(a.per_scene):
                name = f"{scene}_v{k}.jpg"
                if (out / "raw" / name).exists():
                    continue
                v = sample_variation(scene, k, refs)
                images = [chart] + ([Image.open(v["ref"]).convert("RGB")] if v["ref"] else [])
                g = torch.Generator("cuda").manual_seed(v["seed"])
                res = pipe(image=images, prompt=v["prompt"], negative_prompt=NEG,
                           num_inference_steps=steps, true_cfg_scale=cfg, generator=g,
                           num_images_per_prompt=1).images[0]
                res.save(out / "raw" / name, quality=93)
                log.write(json.dumps({"source": str(src), "scene_image": img, "variant": k,
                                      "raw": f"raw/{name}", **{x: v[x] for x in v},
                                      "model": BASE, "mode": a.mode, "steps": steps}) + "\n")
                log.flush()
                done += 1
            if done and done % 20 == 0:
                print(f"{out}: {done} in {time.time() - t0:.0f}s", flush=True)
        print(f"DONE {out}: {done} new candidates in {time.time() - t0:.0f}s", flush=True)


if __name__ == "__main__":
    main()
