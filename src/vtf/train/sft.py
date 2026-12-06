"""Supervised fine-tune of a small Qwen3-VL model on factory conversations (one image, its questions).

Full fine-tune, fp32 master weights with bf16 autocast, loss only on the assistant answers. The
prompt layout matches vtf.harness.evaluate's OpenAI client exactly: one user turn holding the image
then the question; later questions about the same image follow as extra turns.

    python -m vtf.train.sft --model /data/hf/.../snapshots/<rev> --data /data/ft_data/train.jsonl \
        --out /data/ft/qwen3vl-2b-vtf
"""
from __future__ import annotations

import argparse
import json
import math
import random
import time
from pathlib import Path

import torch
from PIL import Image
from transformers import (AutoProcessor, Qwen3VLForConditionalGeneration, Trainer, TrainerCallback,
                          TrainingArguments)


class Convs(torch.utils.data.Dataset):
    def __init__(self, path: str, limit: int | None, max_turns: int):
        self.rows = [json.loads(l) for l in open(path)][:limit]
        self.max_turns = max_turns

    def __len__(self) -> int:
        return len(self.rows)

    def __getitem__(self, i: int) -> dict:
        return self.rows[i]


class Collate:
    def __init__(self, processor, max_turns: int):
        self.p, self.max_turns = processor, max_turns
        tok = processor.tokenizer
        self.im_start = tok.convert_tokens_to_ids("<|im_start|>")
        self.im_end = tok.convert_tokens_to_ids("<|im_end|>")
        self.assistant = tok.encode("assistant\n", add_special_tokens=False)

    def messages(self, row: dict) -> list[dict]:
        msgs = []
        for k, t in enumerate(row["turns"][: self.max_turns]):
            content = ([{"type": "image"}] if k == 0 else []) + [{"type": "text", "text": t["q"]}]
            msgs.append({"role": "user", "content": content})
            msgs.append({"role": "assistant", "content": [{"type": "text", "text": t["a"]}]})
        return msgs

    def __call__(self, rows: list[dict]) -> dict:
        texts = [self.p.apply_chat_template(self.messages(r), tokenize=False) for r in rows]
        imgs = [Image.open(r["image"]).convert("RGB") for r in rows]
        batch = self.p(text=texts, images=imgs, padding=True, return_tensors="pt")
        ids = batch["input_ids"]
        labels = torch.full_like(ids, -100)
        n = len(self.assistant)
        for b in range(ids.shape[0]):
            row = ids[b].tolist()
            i = 0
            while i < len(row):
                if row[i] == self.im_start and row[i + 1:i + 1 + n] == self.assistant:
                    s = i + 1 + n
                    e = s
                    while e < len(row) and row[e] != self.im_end:
                        e += 1
                    labels[b, s:e + 1] = ids[b, s:e + 1]   # the answer and its <|im_end|>
                    i = e
                i += 1
        batch["labels"] = labels
        return batch


class Progress(TrainerCallback):
    def __init__(self, path: Path):
        self.path, self.t0 = path, time.time()

    def on_log(self, args, state, control, logs=None, **kw):
        rec = {"step": state.global_step, "max_steps": state.max_steps,
               "elapsed_s": round(time.time() - self.t0), **(logs or {})}
        with open(self.path, "a") as f:
            f.write(json.dumps(rec) + "\n")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", required=True)
    ap.add_argument("--data", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--epochs", type=float, default=1.0)
    ap.add_argument("--lr", type=float, default=1e-5)
    ap.add_argument("--batch", type=int, default=8)
    ap.add_argument("--accum", type=int, default=2)
    ap.add_argument("--max-turns", type=int, default=8)
    ap.add_argument("--limit", type=int, default=None)
    ap.add_argument("--check", action="store_true", help="print one batch's masked targets and exit")
    a = ap.parse_args()

    processor = AutoProcessor.from_pretrained(a.model)
    processor.tokenizer.padding_side = "right"
    ds = Convs(a.data, a.limit, a.max_turns)
    collate = Collate(processor, a.max_turns)
    if a.check:
        b = collate([ds[i] for i in range(2)])
        for k in range(2):
            keep = b["labels"][k][b["labels"][k] != -100]
            print(repr(processor.tokenizer.decode(keep)))
        print({k: tuple(v.shape) for k, v in b.items()})
        return

    torch.backends.cuda.matmul.allow_tf32 = True
    model = Qwen3VLForConditionalGeneration.from_pretrained(a.model, dtype=torch.float32,
                                                            attn_implementation="sdpa")
    model.config.use_cache = False
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    steps = math.ceil(len(ds) / (a.batch * a.accum) * a.epochs)
    print(f"train: {len(ds)} conversations, {steps} optimizer steps", flush=True)
    kw = dict(
        output_dir=str(out / "ckpt"), num_train_epochs=a.epochs, learning_rate=a.lr,
        per_device_train_batch_size=a.batch, gradient_accumulation_steps=a.accum,
        lr_scheduler_type="cosine", warmup_steps=max(1, int(0.03 * steps)), weight_decay=0.0, max_grad_norm=1.0,
        bf16=True, tf32=True, gradient_checkpointing=True,
        gradient_checkpointing_kwargs={"use_reentrant": False},
        logging_steps=10, save_strategy="no", report_to=[], remove_unused_columns=False,
        dataloader_num_workers=8, dataloader_pin_memory=True, optim="adamw_torch_fused", seed=0)
    import dataclasses
    known = {f.name for f in dataclasses.fields(TrainingArguments)}
    dropped = sorted(set(kw) - known)
    if dropped:   # transformers renames options between major versions; say what was skipped
        print("TrainingArguments: skipping unknown options", dropped, flush=True)
    args = TrainingArguments(**{k: v for k, v in kw.items() if k in known})
    trainer = Trainer(model=model, args=args, train_dataset=ds, data_collator=collate,
                      callbacks=[Progress(out / "progress.jsonl")])
    trainer.train()
    model = trainer.model.to(torch.bfloat16)
    model.config.use_cache = True
    model.save_pretrained(out, safe_serialization=True)
    processor.save_pretrained(out)
    (out / "DONE").write_text(time.strftime("%Y-%m-%d %H:%M:%S UTC", time.gmtime()))
    print("saved", out, flush=True)


if __name__ == "__main__":
    random.seed(0)
    main()
