"""Build the narrated demo video from demo/scenes.py.

    ~/anaconda3/envs/py11/bin/python demo/build_video.py            # everything
    ~/anaconda3/envs/py11/bin/python demo/build_video.py --only home charts_inspect   # re-capture some
    ~/anaconda3/envs/py11/bin/python demo/build_video.py --check     # also dump a frame every 10 s

Needs: the dashboard running (default http://localhost:8602, see README), Playwright Firefox,
Kokoro-82M (local, open weights), ffmpeg. Outputs demo/Text_2_Task_demo.mp4 and
demo/narration.srt; intermediate files go to demo/build/.
"""
from __future__ import annotations

import argparse
import ast
import glob
import hashlib
import html
import json
import math
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

import numpy as np
import soundfile as sf
from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
from scenes import SAY_AS, SCENES  # noqa: E402

BUILD = HERE / "build"
W, H, FPS_MOTION, FPS_OUT = 1920, 1080, 15, 30
SR = 24000
LEAD, GAP, TAIL = 0.5, 0.3, 0.6
ACCENT = "#1B6EB5"
INK = "#1d2433"
MUTED = "#5b6475"
VOICE, SPEED = "af_heart", 1.08
FONT_DIR = Path("/usr/share/fonts/truetype/liberation2")
SECRET = re.compile(r"kube|server_details|secret|passw|api[_-]?key|token|@|\.env|oc login", re.I)


# ----------------------------------------------------------------------------------- facts

def pct(x: float) -> str:
    return f"{int(100 * x + 0.5)} percent"


def facts() -> dict:
    """Every number the narration uses, read from files in the repo."""
    f: dict = {}
    deck = json.loads((ROOT / "deck/data.json").read_text())
    f["generators"] = deck["generators"]
    f["tasks"] = f"{deck['tasks']:,}"
    # orchestrator run: cost and minutes from the ResultMessage lines of each stage log
    run = ROOT / "runs/20261206-103925"
    cost = minutes = 0.0
    for log in ("intake", "research", "design", "build-1", "build-2"):
        txt = (run / f"{log}.log").read_text(errors="replace")
        res = [l for l in txt.splitlines() if l.startswith("ResultMessage(")]
        if not res:
            continue
        last = res[-1]   # stage total (research logs one ResultMessage per sub-agent, cumulative)
        cost += float(re.search(r"total_cost_usd=([0-9.]+)", last).group(1))
        if log == "research":
            minutes += sum(int(re.search(r"duration_ms=(\d+)", l).group(1)) for l in res) / 60000
        else:
            minutes += int(re.search(r"duration_ms=(\d+)", last).group(1)) / 60000
    f["run_cost"], f["run_minutes"] = round(cost, 2), round(minutes)
    f["run_cost_words"] = f"about {round(cost)} dollars"
    # fine-tune: base 2B vs 30B on the same task ids (data/finetune, data/finetune/lib30b)
    acc: dict = {}
    for gdir in sorted((ROOT / "data/finetune").iterdir()):
        g = gdir.name
        if not gdir.is_dir() or g == "lib30b":
            continue
        b_all, t_all, a_all = [], [], []
        for lv in (0, 1, 2):
            fb = glob.glob(str(gdir / f"l{lv}/results-*2b-base*.jsonl"))
            ft = glob.glob(str(ROOT / f"data/finetune/lib30b/{g}/l{lv}/results-*.jsonl"))
            fa = glob.glob(str(gdir / f"l{lv}/results-*2b-vtf*.jsonl"))
            if not (fb and ft):
                continue
            rb = {(r := json.loads(x))["task_id"]: r["correct"] for x in open(fb[0])}
            rt = {(r := json.loads(x))["task_id"]: r["correct"] for x in open(ft[0])}
            ra = {(r := json.loads(x))["task_id"]: r["correct"] for x in open(fa[0])} if fa else {}
            ids = [k for k in rb if k in rt]
            b_all += [rb[k] for k in ids]
            t_all += [rt[k] for k in ids]
            a_all += [ra[k] for k in ids if k in ra]
        if b_all:
            acc[g] = {"base": sum(b_all) / len(b_all), "ref": sum(t_all) / len(t_all), "n": len(b_all),
                      "after": (sum(a_all) / len(a_all)) if a_all else None}
    f["ft_acc"] = acc
    for g, a in acc.items():
        f[f"b_{g}"], f[f"t_{g}"] = pct(a["base"]), pct(a["ref"])
    after = {g: a["after"] for g, a in acc.items() if a["after"] is not None}
    f["after_summary"] = (", ".join(f"{pct(v)} on {g.replace('_', ' ')}" for g, v in list(after.items())[:3])
                          if after else "(not yet measured)")
    # training data and progress: counted on the cluster from /data/ft_data/train.jsonl and copied
    # into demo/assets by hand (see README); the counts below are read from that file's header.
    prog = [json.loads(x) for x in open(HERE / "assets/ft_progress.jsonl")] if (HERE / "assets/ft_progress.jsonl").exists() else []
    meta = json.loads((HERE / "assets/ft_data.json").read_text())
    f["ft_images"], f["ft_questions"] = f"{meta['conversations']:,}", f"{meta['questions']:,}"
    f["ft_progress"] = prog
    f["ft_step"] = prog[-1]["step"] if prog else 0
    f["ft_steps"] = prog[-1]["max_steps"] if prog else 0
    ft = json.loads((ROOT / "deck/finetune.json").read_text())
    f["ft_json"] = ft
    f["ft_test_q"], f["ft_sets"] = f"{ft['test_questions']:,}", ft["test_sets"]
    f["ft_before"], f["ft_after"], f["ft_big"] = pct(ft["before"]), pct(ft["after"]), pct(ft["big"])
    g3 = next(g for g in ft["groups"] if g["label"].startswith("3D gauges"))
    f["g3_before"], f["g3_after"], f["g3_big"] = pct(g3["before"]), pct(g3["after"]), pct(g3["big"])
    assert all(g["after"] > g["big"] for g in ft["groups"]), "narration says: above the 30B in every group"
    end = [p for p in prog if "train_runtime" in p]
    f["ft_minutes"] = round(end[-1]["train_runtime"] / 60) if end else 0
    # 3D documents run (runs/20261206-190920): intake, research and design are finished
    drun = ROOT / DOC_RUN
    dm, dc = run_stats(drun, ("intake", "research", "design"))
    f["doc_minutes"], f["doc_cost"] = round(dm), round(dc, 2)
    f["doc_cost_words"] = f"about {round(dc)} dollars"
    des = json.loads((drun / "design.json").read_text())
    f["doc_design"] = des
    f["doc_families"] = len(des["question_families"])
    f["doc_checks"] = len(des["gates"]["checks"])
    rev = (drun / "review.md").read_text()
    sev = {k: len(re.findall(rf"^\d+\. \*\*{k}\b", rev, re.M)) for k in ("Blocker", "Major", "Minor")}
    f["doc_issues"], f["doc_blockers"] = sum(sev.values()), sev["Blocker"]
    f["doc_sev"] = sev
    f["doc_revision"] = des.get("revision", 2)
    f["doc_secs"] = des["render_budget"]["target_seconds_per_frame"]
    f["doc_cards"] = [json.loads(x.read_text()) for x in sorted((drun / "cards").glob("*.json"))]
    f["doc_n_sources"] = len(list((drun / "sources").glob("*.txt")))
    f["doc_brief"] = json.loads((drun / "brief.json").read_text())
    md = (drun / "design.md").read_text()
    # the problem example and the clean vs photo pair (deck/data.json, written by deck/prep.py)
    fail = next(x for x in deck["fails"] if x["gen"] == "dial_meter")
    f["fail"] = fail
    f["fail_truth"], f["fail_said"] = fail["truth"], fail["said"]
    pp = deck["photo_pair"]
    f["clean_pct"], f["photo_pct"], f["pair_n"] = pct(pp["clean"]), pct(pp["photo"]), f"{pp['n']:,}"
    mg = next(g for g in ft["groups"] if g["label"] == "Meters")
    f["m_big"] = pct(mg["big"])
    req = json.loads((ROOT / "runs/20261206-103925/brief.json").read_text())["request"]
    f["one_line"] = req.split(" and grow")[0].rstrip(".") + "."
    nd = HERE / "assets/new_domains.json"
    f["new_domains"] = json.loads(nd.read_text()) if nd.exists() else None
    f["doc_levels"] = re.findall(r"^- (L\d): (.+)$", md.split("## Levels", 1)[1].split("##", 1)[0], re.M)
    return f


DOC_RUN = "runs/20261206-190920"


def run_stats(run: Path, logs) -> tuple[float, float]:
    """Minutes and Claude cost of the given stage logs (ResultMessage lines)."""
    cost = minutes = 0.0
    for log in logs:
        res = [l for l in (run / f"{log}.log").read_text(errors="replace").splitlines()
               if l.startswith("ResultMessage(")]
        if not res:
            continue
        cost += float(re.search(r"total_cost_usd=([0-9.]+)", res[-1]).group(1))
        if len(res) > 1:   # research: one ResultMessage per sub-agent; costs are cumulative
            minutes += sum(int(re.search(r"duration_ms=(\d+)", l).group(1)) for l in res) / 60000
        else:
            minutes += int(re.search(r"duration_ms=(\d+)", res[-1]).group(1)) / 60000
    return minutes, cost


def fill(text: str, f: dict) -> str:
    return text.format(**{k: v for k, v in f.items() if not isinstance(v, (dict, list))})


# ----------------------------------------------------------------------------------- TTS

_KOKORO = None


def tts(text: str) -> np.ndarray:
    global _KOKORO
    spoken = text
    for a, b in SAY_AS.items():
        spoken = re.sub(rf"(?<![\w-]){re.escape(a)}(?![\w-])", b, spoken)
    key = hashlib.sha1(f"{VOICE}|{SPEED}|{spoken}".encode()).hexdigest()[:16]
    cache = BUILD / "tts" / f"{key}.wav"
    if cache.exists():
        return sf.read(cache, dtype="float32")[0]
    if _KOKORO is None:
        from kokoro import KPipeline
        _KOKORO = KPipeline(lang_code="a", repo_id="hexgrad/Kokoro-82M")
    parts = [np.asarray(a, dtype=np.float32) for _, _, a in _KOKORO(spoken, voice=VOICE, speed=SPEED,
                                                                      split_pattern=None)]
    audio = np.concatenate(parts)
    cache.parent.mkdir(parents=True, exist_ok=True)
    sf.write(cache, audio, SR)
    return audio


def narrate(scene: dict, f: dict) -> dict:
    """Synthesize the scene; return the sentence start/end times and the scene length."""
    sents = [fill(s, f) for s in scene["say"]]
    t, cues, chunks = LEAD, [], [np.zeros(int(LEAD * SR), np.float32)]
    for i, s in enumerate(sents):
        a = tts(s)
        cues.append({"text": s, "start": t, "end": t + len(a) / SR})
        chunks.append(a)
        t += len(a) / SR
        if i < len(sents) - 1:
            chunks.append(np.zeros(int(GAP * SR), np.float32))
            t += GAP
    chunks.append(np.zeros(int(TAIL * SR), np.float32))
    audio = np.concatenate(chunks)
    dur = math.ceil(len(audio) / SR * FPS_OUT) / FPS_OUT
    audio = np.pad(audio, (0, int(round(dur * SR)) - len(audio)))
    d = BUILD / scene["id"]
    d.mkdir(parents=True, exist_ok=True)
    sf.write(d / "voice.wav", audio, SR)
    return {"cues": cues, "dur": dur}


# ----------------------------------------------------------------------------------- frames

class Recorder:
    """Collects frames per narration segment; durations are assigned in allocate()."""

    def __init__(self, d: Path):
        self.d = d
        if d.exists():
            shutil.rmtree(d / "frames", ignore_errors=True)
        (d / "frames").mkdir(parents=True, exist_ok=True)
        self.n = 0
        self.seg = 0
        self.items: list[dict] = []
        self.last: Path | None = None

    def path(self) -> Path:
        self.n += 1
        return self.d / "frames" / f"{self.n:05d}.jpg"

    def add(self, p: Path, kind: str, val: float) -> None:
        self.last = p
        self.items.append({"p": p, "kind": kind, "val": val, "seg": self.seg})

    def motion(self, p: Path) -> None:
        self.add(p, "motion", 1 / FPS_MOTION)

    def hold(self, w: float = 1.0) -> None:
        if self.last is not None:
            self.add(self.last, "hold", w)

    def mark(self, k: int) -> None:
        self.seg = k

    def allocate(self, bounds: list[float]) -> list[tuple[Path, float]]:
        """bounds[k] = start time of segment k; bounds[-1] = scene end."""
        out = []
        nseg = len(bounds) - 1
        for k in range(nseg):
            items = [it for it in self.items if it["seg"] == k]
            span = bounds[k + 1] - bounds[k]
            if not items:          # nothing new in this segment: extend the previous frame
                if out:
                    out[-1] = (out[-1][0], out[-1][1] + span)
                continue
            fixed = sum(it["val"] for it in items if it["kind"] == "motion")
            weights = sum(it["val"] for it in items if it["kind"] == "hold")
            scale = 1.0
            if weights == 0:
                scale = span / fixed if fixed else 1.0
            elif fixed > 0.8 * span:
                scale = 0.8 * span / fixed
            rest = span - fixed * scale
            for it in items:
                dur = it["val"] * scale if it["kind"] == "motion" else rest * it["val"] / weights
                out.append((it["p"], dur))
        return out


def segment_bounds(scene: dict, timing: dict) -> list[float]:
    marks = sorted({a["mark"] for a in scene["do"] if "mark" in a} | {0})
    cues = timing["cues"]
    starts = [0.0 if k == 0 else cues[k]["start"] - 0.15 for k in range(len(cues))]
    # segments are per sentence; sentences without a mark belong to the previous segment
    return [starts[k] for k in range(len(cues))] + [timing["dur"]], marks


# ----------------------------------------------------------------------------------- browser

CSS = """
* { scroll-behavior: auto !important; }
header[data-testid="stHeader"], [data-testid="stToolbar"], [data-testid="stDecoration"],
.stDeployButton { display: none !important; }
[data-testid="stStatusWidget"] { opacity: 0 !important; }
#demo-cursor { position: fixed; z-index: 2147483647; width: 30px; height: 30px; margin: -15px 0 0 -15px;
  border-radius: 50%; background: rgba(27,110,181,.28); border: 3px solid #1B6EB5;
  box-shadow: 0 0 0 4px rgba(255,255,255,.7); pointer-events: none; }
#demo-cursor.down { background: rgba(27,110,181,.55); transform: scale(.8); }
#demo-cursor.ring::after { content: ""; position: absolute; left: -17px; top: -17px; width: 58px; height: 58px;
  border-radius: 50%; border: 3px solid rgba(27,110,181,.5); }
"""
HIDE_ERR = '[data-testid="stException"] { display: none !important; }'


class Dash:
    def __init__(self, base: str):
        from playwright.sync_api import sync_playwright
        self.base = base.rstrip("/") + "/"
        self.pw = sync_playwright().start()
        self.br = self.pw.firefox.launch()
        self.pg = self.br.new_page(viewport={"width": W, "height": H})
        self.cur = [1500.0, 820.0]
        self.hide_err = False
        self.jump = False        # scenes with heavy images: jump instead of animating scrolls

    def close(self) -> None:
        self.br.close()
        self.pw.stop()

    # -- page state
    def settle(self, extra: float = 0.8) -> None:
        pg = self.pg
        pg.wait_for_timeout(500)
        for _ in range(240):
            busy = pg.evaluate("""() => {
              const w = document.querySelector('[data-testid="stStatusWidget"]');
              const running = w && /Running/.test(w.textContent || '');
              const stale = document.querySelector('[data-stale="true"]');
              const imgs = [...document.images].every(i => i.complete);
              return running || !!stale || !imgs; }""")
            if not busy:
                break
            pg.wait_for_timeout(400)
        pg.wait_for_timeout(int(extra * 1000))

    def inject(self) -> None:
        css = CSS + (HIDE_ERR if self.hide_err else "")
        self.pg.evaluate("""([css, x, y]) => {
          let s = document.getElementById('demo-css');
          if (!s) { s = document.createElement('style'); s.id = 'demo-css'; document.head.appendChild(s); }
          s.textContent = css;
          let c = document.getElementById('demo-cursor');
          if (!c) { c = document.createElement('div'); c.id = 'demo-cursor'; document.body.appendChild(c); }
          c.style.left = x + 'px'; c.style.top = y + 'px'; }""", [css, *self.cur])

    def goto(self, q: str, wait_css: str | None = None) -> None:
        self.pg.goto(self.base + q)
        self.pg.wait_for_selector('[data-testid="stSidebar"]', timeout=120000)
        if wait_css:
            self.pg.wait_for_selector(wait_css, timeout=120000)
        self.settle(2.5)
        self.settle(1.0)
        self.inject()

    def shot(self, rec: Recorder) -> Path:
        p = rec.path()
        self.pg.evaluate("() => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)))")
        self.pg.wait_for_timeout(90)
        self.pg.screenshot(path=str(p), type="jpeg", quality=90)
        return p

    # -- scrolling inside Streamlit's main container
    def scroller(self) -> str:
        return """(() => { const c = [...document.querySelectorAll('[data-testid="stMain"], section.stMain, .main, [data-testid="stAppViewContainer"]')]
          .find(e => e.scrollHeight > e.clientHeight + 5 && getComputedStyle(e).overflowY !== 'visible');
          return c || document.scrollingElement; })()"""

    def scroll_y(self) -> float:
        return self.pg.evaluate(f"() => {self.scroller()}.scrollTop")

    def scroll_max(self) -> float:
        return self.pg.evaluate(f"() => {{ const s = {self.scroller()}; return s.scrollHeight - s.clientHeight; }}")

    def scroll_to_y(self, rec: Recorder, y: float) -> None:
        y0 = self.scroll_y()
        y = max(0.0, min(y, self.scroll_max()))
        n = int(max(6, min(40, abs(y - y0) / 38)))
        if abs(y - y0) < 4:
            return
        if self.jump:
            self.pg.evaluate(f"(v) => {{ {self.scroller()}.scrollTop = v; }}", y)
            self.pg.wait_for_timeout(600)
            self.settle(0.4)
            rec.motion(self.shot(rec))
            return
        for i in range(1, n + 1):
            t = i / n
            e = t * t * (3 - 2 * t)
            self.pg.evaluate(f"(v) => {{ {self.scroller()}.scrollTop = v; }}", y0 + (y - y0) * e)
            self.pg.wait_for_timeout(30)
            rec.motion(self.shot(rec))
        self.pg.wait_for_timeout(300)

    def element_top(self, loc) -> float:
        box = loc.bounding_box()
        return box["y"] + self.scroll_y()

    # -- cursor
    def move(self, rec: Recorder, x: float, y: float, n: int = 10) -> None:
        x0, y0 = self.cur
        for i in range(1, n + 1):
            t = i / n
            e = t * t * (3 - 2 * t)
            cx, cy = x0 + (x - x0) * e, y0 + (y - y0) * e
            self.pg.evaluate("([x, y]) => { const c = document.getElementById('demo-cursor');"
                             " if (c) { c.style.left = x + 'px'; c.style.top = y + 'px'; } }", [cx, cy])
            rec.motion(self.shot(rec))
        self.cur = [x, y]

    def click(self, rec: Recorder, loc) -> None:
        loc.wait_for(state="visible", timeout=60000)
        box = loc.bounding_box()
        if box["y"] < 60 or box["y"] + box["height"] > H - 40:
            self.scroll_to_y(rec, self.scroll_y() + box["y"] - H * 0.35)
            box = loc.bounding_box()
        x, y = box["x"] + min(box["width"] / 2, 60), box["y"] + box["height"] / 2
        self.move(rec, x, y)
        self.pg.evaluate("() => document.getElementById('demo-cursor')?.classList.add('down', 'ring')")
        rec.motion(self.shot(rec))
        rec.motion(rec.last)
        loc.click()
        self.settle()
        if self.jump:
            self.settle(1.0)
        self.inject()
        self.pg.evaluate("() => document.getElementById('demo-cursor')?.classList.remove('down', 'ring')")
        rec.motion(self.shot(rec))


def run_ui(scene: dict, rec: Recorder, dash: Dash) -> None:
    pg = dash.pg
    dash.jump = scene.get("jump", False)
    for a in scene["do"]:
        if "mark" in a:
            rec.mark(a["mark"])
        elif "hide_errors" in a:
            dash.hide_err = a["hide_errors"]
            if "goto" not in a:
                try:
                    dash.inject()
                except Exception:
                    pass
        elif "goto" in a:
            dash.goto(a["goto"], a.get("wait_css"))
            if a.get("js"):
                pg.evaluate(a["js"])
                pg.wait_for_timeout(300)
            rec.motion(dash.shot(rec))
        elif "click" in a:
            loc = pg.locator("button:visible", has_text=re.compile(rf"^\s*{re.escape(a['click'])}\s*$")).first
            dash.click(rec, loc)
        elif "click_text" in a:
            loc = pg.get_by_text(a["click_text"], exact=False).first
            dash.click(rec, loc)
        elif "move" in a:
            dash.move(rec, *a["move"], n=14)
        elif "scroll" in a:
            dash.scroll_to_y(rec, dash.scroll_y() + a["scroll"])
        elif "scroll_to" in a:
            loc = pg.get_by_text(a["scroll_to"], exact=False)
            if loc.count() == 0:
                print(f"  (scroll_to: '{a['scroll_to']}' not on the page, skipped)", flush=True)
                continue
            dash.scroll_to_y(rec, dash.element_top(loc.first) - a.get("above", 40))
        elif "scroll_top" in a:
            dash.scroll_to_y(rec, 0)
        elif "warm" in a:        # load every lazy image off camera so later scrolls do not tear
            y0 = dash.scroll_y()
            for frac in (0.5, 1.0):
                pg.evaluate(f"(f) => {{ const s = {dash.scroller()}; s.scrollTop = (s.scrollHeight - s.clientHeight) * f; }}", frac)
                pg.wait_for_timeout(900)
                dash.settle(0.6)
            pg.evaluate(f"(v) => {{ {dash.scroller()}.scrollTop = v; }}", y0)
            pg.wait_for_timeout(700)
            dash.settle(0.6)
            rec.motion(dash.shot(rec))
        elif "select" in a:
            box = pg.locator('[data-testid="stSelectbox"]').first
            dash.click(rec, box)
            pg.keyboard.type(a["select"], delay=40)
            pg.wait_for_timeout(600)
            rec.motion(dash.shot(rec))
            opt = pg.locator('[role="option"]', has_text=a.get("pick", a["select"])).first
            box = opt.bounding_box()
            dash.move(rec, box["x"] + 80, box["y"] + box["height"] / 2, n=8)
            opt.click()
            dash.settle(1.2)
            dash.inject()
            rec.motion(dash.shot(rec))
        elif "hold" in a:
            if rec.last is None:
                rec.motion(dash.shot(rec))
            rec.hold(a["hold"])


# ----------------------------------------------------------------------------------- cards

def font(bold: bool, size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(str(FONT_DIR / ("LiberationSans-Bold.ttf" if bold else "LiberationSans-Regular.ttf")), size)


def wrap(draw: ImageDraw.ImageDraw, text: str, fnt, width: int) -> list[str]:
    words, lines, cur = text.split(), [], ""
    for w_ in words:
        t = (cur + " " + w_).strip()
        if draw.textlength(t, font=fnt) <= width:
            cur = t
        else:
            lines.append(cur)
            cur = w_
    return lines + [cur] if cur else lines


def card_image(card: dict, show: int, f: dict) -> Image.Image:
    im = Image.new("RGB", (W, H), "white")
    d = ImageDraw.Draw(im)
    d.rectangle([0, 0, 28, H], fill=ACCENT)
    d.rectangle([0, H - 10, W, H], fill=ACCENT)
    x, y = 170, 210
    title, size = fill(card["title"], f), 92
    while size > 60 and d.textlength(title, font=font(True, size)) > 1600:
        size -= 4
    d.text((x, y), title, font=font(True, size), fill=INK)
    y += size + 16
    y += 8
    d.text((x, y), fill(card["sub"], f), font=font(False, 50), fill=ACCENT)
    y += 92
    d.rectangle([x, y, x + 120, y + 7], fill=ACCENT)
    y += 46
    d.text((x, y), fill(card["tag"], f), font=font(True, 38), fill=INK)
    y += 96
    for i, line in enumerate(card["lines"][:show]):
        d.ellipse([x, y + 14, x + 16, y + 30], fill=ACCENT)
        for ln in wrap(d, fill(line, f), font(False, 38), 1500):
            d.text((x + 44, y), ln, font=font(False, 38), fill=MUTED)
            y += 52
        y += 22
    d.text((W - 520, H - 70), "Text 2 Task", font=font(True, 30), fill="#9aa3b2")
    return im


def run_card(scene: dict, rec: Recorder, f: dict) -> None:
    for a in scene["do"]:
        if "mark" in a:
            rec.mark(a["mark"])
        elif "show" in a:
            p = rec.path()
            card_image(scene["card"], a["show"], f).save(p, quality=94)
            rec.motion(p)
        elif "hold" in a:
            rec.hold(a["hold"])


# ----------------------------------------------------------------------------------- zoom

def run_zoom(scene: dict, rec: Recorder, bounds: list[float]) -> None:
    acts = [a for a in scene["do"] if "image" in a]
    for j, a in enumerate(acts):
        k = a["mark"]
        k_next = acts[j + 1]["mark"] if j + 1 < len(acts) else len(bounds) - 1
        span = bounds[k_next] - bounds[k]
        src = Image.open(ROOT / a["image"]).convert("RGB")
        # place the diagram on a white 16:9 canvas with a margin
        canvas_w = max(src.width, int(src.height * W / H)) * 1.08
        canvas_h = canvas_w * H / W
        base = Image.new("RGB", (int(canvas_w), int(canvas_h)), "white")
        base.paste(src, ((base.width - src.width) // 2, (base.height - src.height) // 2))
        path = a["path"]
        nfr = max(2, int(span * FPS_MOTION))
        rec.mark(k)
        for i in range(nfr):
            t = i / (nfr - 1)
            seg = min(len(path) - 2, int(t * (len(path) - 1)))
            u = t * (len(path) - 1) - seg
            u = u * u * (3 - 2 * u)
            z, cx, cy = [path[seg][j] + (path[seg + 1][j] - path[seg][j]) * u for j in range(3)]
            cw, ch = base.width / z, base.height / z
            x0 = min(max(cx * base.width - cw / 2, 0), base.width - cw)
            y0 = min(max(cy * base.height - ch / 2, 0), base.height - ch)
            fr = base.resize((W, H), Image.LANCZOS, box=(x0, y0, x0 + cw, y0 + ch))
            p = rec.path()
            fr.save(p, quality=92)
            rec.add(p, "hold", 1.0)


# ----------------------------------------------------------------------------------- terminal

def parse_log(path: Path) -> tuple[list[tuple[str, str]], dict]:
    """Readable lines from an Agent SDK message log: tool calls, agent text, and the result."""
    lines, result = [], {}
    repo = str(ROOT) + "/"
    for raw in path.read_text(errors="replace").splitlines():
        if raw.startswith("AssistantMessage("):
            model = re.search(r"model='([^']+)'", raw)
            for m in re.finditer(r"ToolUseBlock\(id='[^']*', name='([^']+)', input=(\{.*?\})\)\]", raw):
                name, args = m.group(1), m.group(2)
                try:
                    inp = ast.literal_eval(args)
                except Exception:
                    inp = {}
                arg = (inp.get("description") or inp.get("query") or inp.get("file_path") or
                       inp.get("test_path") or inp.get("pattern") or inp.get("command") or "")
                arg = str(arg).replace(repo, "").splitlines()[0] if arg else ""
                tool = name.replace("mcp__", "").replace("__", ".")
                lines.append(("tool", f"{tool}  {arg}"[:150]))
            for m in re.finditer(r"TextBlock\(text=(['\"])(.*?)\1\)", raw):
                txt = m.group(2).replace("\\n", "\n").replace("\\'", "'").replace('\\"', '"')
                txt = txt.replace(repo, "").split("\n")[0].strip("`*# ")
                if len(txt) > 8:
                    lines.append(("say", txt[:150]))
            if model and "model" not in result:
                result["model"] = model.group(1)
        elif raw.startswith("ResultMessage("):
            result["cost"] = float(re.search(r"total_cost_usd=([0-9.]+)", raw).group(1))
            result["turns"] = result.get("turns", 0) + int(re.search(r"num_turns=(\d+)", raw).group(1))
            result["ms"] = result.get("ms", 0) + int(re.search(r"duration_ms=(\d+)", raw).group(1))
    lines = [(k, t) for k, t in lines if not SECRET.search(t)]
    return lines, result


def pick(lines: list, n: int) -> list:
    if len(lines) <= n:
        return lines
    idx = sorted({round(i * (len(lines) - 1) / (n - 1)) for i in range(n)})
    return [lines[i] for i in idx]


TERM_HTML = """<!doctype html><html><head><meta charset="utf-8"><style>
body{margin:0;background:#eef2f8;font-family:'Liberation Sans',sans-serif;}
.win{position:absolute;left:90px;top:70px;width:1740px;height:940px;background:#0f1722;border-radius:14px;
 box-shadow:0 18px 50px rgba(15,23,34,.35);overflow:hidden}
.bar{height:46px;background:#1c2736;display:flex;align-items:center;padding:0 18px;color:#9fb0c6;font-size:19px}
.dot{width:14px;height:14px;border-radius:50%;margin-right:9px}
.body{padding:18px 28px;height:850px;overflow:hidden;font-family:'Liberation Mono',monospace;font-size:21px;line-height:1.5}
.l{white-space:pre;overflow:hidden;text-overflow:ellipsis;display:none}
.stage{color:#ffffff;font-weight:bold;margin-top:10px} .stage b{color:#6fb6ff}
.tool{color:#8fd19e} .say{color:#c9d4e3} .res{color:#ffd479} .hdr{color:#9fb0c6}
.cap{position:absolute;left:90px;top:1022px;color:#5b6475;font-size:22px}
</style></head><body><div class="win"><div class="bar"><span class="dot" style="background:#ff5f57"></span>
<span class="dot" style="background:#febc2e"></span><span class="dot" style="background:#28c840"></span>
<span style="margin-left:14px">python -m vtf.agents.orchestrator &nbsp; (replay of %RUN%)</span></div>
<div class="body" id="b">%LINES%</div></div>
<div class="cap">Real agent messages from the run logs, shortened. Images, checks and scoring ran on our own server.</div>
<script>function show(n){const ls=[...document.querySelectorAll('.l')];ls.forEach((l,i)=>l.style.display=i<n?'block':'none');
const b=document.getElementById('b');b.scrollTop=b.scrollHeight;}</script></body></html>"""


def run_terminal(scene: dict, rec: Recorder, bounds: list[float], dash: Dash, f: dict) -> None:
    run = ROOT / scene["run"]
    brief = json.loads((run / "brief.json").read_text())
    groups: dict[str, list[str]] = {}
    req = brief.get("request", "")
    groups["header"] = [f'<div class="l hdr">$ python -m vtf.agents.orchestrator "{html.escape(req[:118])}..."</div>']
    names = {"intake": "intake", "research": "research (scout + readers)", "design": "design + critic",
             "build-1": "build", "build-2": "build, second pass"}
    budget = dict({"intake": 4, "research": 11, "design": 11, "build-1": 14, "build-2": 4}, **scene.get("budget", {}))
    stages = scene.get("stages", list(names))
    for log in stages:
        title = names[log]
        lines, res = parse_log(run / f"{log}.log")
        out = [f'<div class="l stage">&#9654; <b>{title}</b>  <span class="hdr">{html.escape(res.get("model", ""))}</span></div>']
        for kind, t in pick(lines, budget[log]):
            pre = "  &#8627; " if kind == "tool" else "  "
            out.append(f'<div class="l {kind}">{pre}{html.escape(t)}</div>')
        out.append(f'<div class="l res">  done: {res.get("turns", 0)} turns, {res.get("ms", 0) / 60000:.1f} min, '
                   f'${res.get("cost", 0):.2f}</div>')
        groups[log] = out
    if "summary" in scene:
        groups["summary"] = [f'<div class="l stage">{fill(scene["summary"], f)}</div>']
    else:
        groups["summary"] = [f'<div class="l stage">&#10003; <b>run complete</b>: about {f["run_minutes"]} minutes, '
                             f'${f["run_cost"]:.2f} of Claude calls; a person approved each checkpoint</div>']
    order = ["header"] + stages + ["summary"]
    all_lines = [l for g in order for l in groups[g]]
    page = BUILD / scene["id"] / "terminal.html"
    page.write_text(TERM_HTML.replace("%LINES%", "\n".join(all_lines)).replace("%RUN%", scene["run"]))
    pg = dash.pg
    pg.goto(page.as_uri())
    pg.wait_for_timeout(500)
    shown = 0
    for a in scene["do"]:
        if "mark" in a:
            rec.mark(a["mark"])
            continue
        gs = a["reveal"] if isinstance(a["reveal"], list) else [a["reveal"]]
        add = sum(len(groups[g]) for g in gs)
        for i in range(add):
            shown += 1
            pg.evaluate("(n) => show(n)", shown)
            p = rec.path()
            pg.screenshot(path=str(p), type="jpeg", quality=90)
            rec.add(p, "hold", 1.0)
        rec.hold(3.0)


# ----------------------------------------------------------------------------------- html panels

PANEL_CSS = """
* { scroll-behavior: auto !important; }
body{margin:0;width:1920px;height:1080px;background:#fff;font-family:'Liberation Sans',sans-serif;color:#1d2433;
 position:relative;overflow:hidden}
.side{position:absolute;left:0;top:0;width:28px;height:1080px;background:#1B6EB5}
.foot{position:absolute;left:0;bottom:0;width:1920px;height:10px;background:#1B6EB5}
h1{position:absolute;left:150px;top:70px;margin:0;font-size:62px}
.sub{position:absolute;left:152px;top:156px;font-size:30px;color:#1B6EB5}
.s{opacity:0;transition:none} .on{opacity:1}
.cols{position:absolute;left:150px;top:250px;width:1640px;display:flex;gap:40px}
.col{flex:1;border:2px solid #d9e1ec;border-radius:18px;padding:28px 30px;background:#f7f9fc}
.col h2{margin:0 0 6px;font-size:34px;color:#1B6EB5} .col p{font-size:24px;line-height:1.45;color:#3b4456;margin:10px 0}
.col img{border-radius:10px;border:1px solid #d9e1ec}
code{font-family:'Liberation Mono',monospace;font-size:20px;background:#e9eef6;padding:2px 6px;border-radius:5px}
.note{position:absolute;left:150px;bottom:44px;font-size:22px;color:#5b6475}
ul.big{position:absolute;left:150px;top:260px;width:1600px;font-size:38px;line-height:1.5;color:#3b4456;padding-left:40px}
ul.big li{margin-bottom:16px} ul.big li::marker{color:#1B6EB5}
.req{position:absolute;left:150px;top:240px;width:1560px;font-size:27px;line-height:1.5;color:#2b3345;
 border-left:8px solid #1B6EB5;padding:10px 0 10px 34px;background:#f7f9fc}
.chip{display:inline-block;font-size:21px;border:2px solid #c9d3e2;border-radius:20px;padding:4px 14px;margin:0 8px 8px 0;background:#fff}
.chip.lil{background:#e6eefa;border-color:#1B6EB5;color:#174f86}
.grid{position:absolute;left:150px;top:215px;width:1640px;display:grid;grid-template-columns:1fr 1fr 1fr;gap:28px}
.col.doc{padding:20px 24px} .col.doc h2{font-size:25px} .col.doc p{font-size:19px;margin:6px 0} .col .k{color:#5b6475;font-size:20px}
ul.li{font-size:29px;line-height:1.55;color:#3b4456;padding-left:26px;margin:8px 0} ul.li .m{color:#8a93a3;font-size:19px}
ul.li.sm{font-size:25px} ul.li li::marker{color:#1B6EB5}
.tag{position:absolute;left:150px;top:720px;font-size:46px;font-weight:bold;color:#1d2433}
.tile{display:inline-block;vertical-align:top;margin:0 14px;text-align:center}
.tile img{height:330px;border-radius:12px;border:1px solid #d9e1ec;display:block}
.tile span{display:block;font-size:24px;color:#3b4456;margin-top:10px}
.row{position:absolute;left:150px;width:1640px;text-align:center;white-space:nowrap}
.qa{font-size:30px;line-height:1.5;color:#3b4456}
.qa .lab{font-size:22px;color:#5b6475;text-transform:uppercase;letter-spacing:1px;margin-top:26px}
.ok{color:#1f8a57;font-weight:bold;font-size:52px} .bad{color:#c0392b;font-weight:bold;font-size:52px}
.bars{position:absolute;left:150px;top:250px;width:1640px}
.bar{display:flex;align-items:center;height:56px;margin-bottom:10px}
.bar .n{width:380px;font-size:28px;color:#1d2433;text-align:right;padding-right:22px}
.bar .t{height:40px;border-radius:6px} .bar .v{font-size:28px;font-weight:bold;margin-left:14px}
.prompt{position:absolute;left:210px;top:420px;width:1500px;min-height:110px;font-size:46px;line-height:1.35;color:#1d2433;
 border:3px solid #1B6EB5;border-radius:22px;padding:34px 44px;background:#f7f9fc;box-shadow:0 10px 30px rgba(27,110,181,.12)}
.caret{display:inline-block;width:4px;height:50px;background:#1B6EB5;vertical-align:middle;margin-left:4px}
.nd{display:inline-block;vertical-align:top;width:500px;margin:0 18px 20px;text-align:left}
.nd img{width:500px;height:270px;object-fit:contain;background:#f2f4f8;border-radius:12px;border:1px solid #d9e1ec}
.nd p{font-size:21px;margin:8px 0 0;color:#3b4456} .nd b{color:#1f8a57}
"""


def panel_html(name: str, f: dict) -> str:
    a = lambda p: (ROOT / p).as_uri()  # noqa: E731
    if name == "gpu":
        body = f"""<h1>The GPU side</h1><div class="sub">OpenShift cluster, one H100 shared by turns, no Claude calls on the server</div>
<div class="cols">
<div class="col s" data-s="1"><h2>Worker build</h2><p>Builds every generator at three levels, renders the Blender gauges on CPU workers, then calibrates the levels with the served model.</p>
<p><code>deploy/worker/pipeline.sh</code></p><img src="{a('deck/assets/g_gauge3d_a.jpg')}" width="232"> <img src="{a('deck/assets/g_gauge3d_b.jpg')}" width="232"></div>
<div class="col s" data-s="2"><h2>Photoreal pipeline</h2><p>The image model photographs a blank page; the exact chart is composited onto it; a gate checks every photo against its spec.</p>
<p><code>deploy/worker/pipeline_photoreal.sh</code></p><img src="{a('deck/assets/chain_scene.jpg')}" width="232"> <img src="{a('deck/assets/chain_chart.jpg')}" width="232"><br><img src="{a('deck/assets/chain_photo.jpg')}" width="232"></div>
<div class="col s" data-s="3"><h2>vLLM evaluation</h2><p>Qwen3-VL-30B-A3B-Instruct-FP8 served inside the cluster (internal service only) scores every set, clean and photo.</p>
<p><code>python -m vtf.harness.evaluate --client openai</code></p><p>Results come back to the dashboard as accuracy by model, task and level.</p></div>
</div><div class="note">Credentials and cluster addresses are kept out of the repo sync and out of this video.</div>"""
    elif name == "finetune":
        ca, cb = BUILD / "finetune_chart_a.png", BUILD / "finetune_chart_b.png"
        group_chart(f, ca, after=False)
        group_chart(f, cb, after=True)
        loss = BUILD / "finetune_loss.png"
        loss_chart(f, loss)
        body = f"""<h1>Fine-tuning a 2B model on factory data</h1>
<div class="sub">Accuracy on the same {f['ft_test_q']} test questions ({f['ft_sets']} test sets), all three models</div>
<img class="s x1" data-s="1" src="{ca.as_uri()}" style="position:absolute;left:120px;top:215px;width:1150px">
<img class="s" data-s="2" src="{cb.as_uri()}" style="position:absolute;left:120px;top:215px;width:1150px;background:#fff">
<div class="s" data-s="2" style="position:absolute;left:1320px;top:230px;width:500px">
<img src="{loss.as_uri()}" width="500"><p style="font-size:22px;color:#3b4456;line-height:1.4">Training loss, {f['ft_steps']} steps, one epoch, {f['ft_minutes']} minutes on one H100.</p></div>
<div class="s" data-s="3" style="position:absolute;left:1320px;top:660px;width:500px;font-size:22px;line-height:1.45;color:#3b4456;border-left:6px solid #E08A2E;padding-left:18px">
Test images come from the same generators with seeds never used in training (0 to 199; training starts at 1,000,000), so most of the gain is in distribution.</div>
<div class="s" data-s="4" style="position:absolute;left:1320px;top:850px;width:500px;font-size:22px;line-height:1.45;color:#3b4456;border-left:6px solid #2E9E6A;padding-left:18px">
<b>Transfer:</b> no 3D gauge was in the training set. 2B base {f['g3_before'].replace(' percent', '%')}, fine-tuned {f['g3_after'].replace(' percent', '%')}, 30B {f['g3_big'].replace(' percent', '%')}.</div>
<div class="note">Macro average over the test sets; every model answered the same questions. Source: deck/finetune.json, computed from data/finetune on matched task ids.</div>"""
    elif name == "closing":
        body = """<h1>What we deliver</h1><div class="sub">Verified visual data for any domain</div>
<ul class="big s" data-s="1"><li>Generators with contract tests: determinism, gates, nuisance invariance, negative tests</li>
<li>Datasets whose answers are computed, with a verification receipt for every image</li>
<li>Photo versions checked against their specs; failures dropped, never patched</li>
<li>Baseline scores on open models, and a dashboard to inspect every answer</li></ul>
<div class="tag s" data-s="2">Every answer is computed, never typed.</div>"""
    elif name == "docs_request":
        br = f["doc_brief"]
        chips = "".join(f'<span class="chip lil">{html.escape(x.replace("_", " "))}</span>' for x in br["skills"])
        chips += "".join(f'<span class="chip">{html.escape(x["type"])}</span>' for x in br["answer_types"])
        body = f"""<h1>A new request: documents in 3D</h1><div class="sub">Typed into the same orchestrator, in plain English ({DOC_RUN})</div>
<div class="s req" data-s="1">"{html.escape(br["request"])}"</div>
<div class="s" data-s="2" style="position:absolute;left:150px;top:820px;width:1620px"><b style="font-size:24px;margin-right:14px">Brief:</b>{chips}</div>"""
    elif name == "docs_research":
        cells = []
        for c in f["doc_cards"]:
            lic = c.get("licence") or "unknown"
            lic = lic if isinstance(lic, str) else lic.get("code", "unknown")
            rel = c.get("relevance_to_doc_3d", "")
            rel = rel[:150].rsplit(" ", 1)[0] + "..." if len(rel) > 150 else rel
            cells.append(f"""<div class="col doc"><h2>{html.escape(c["title"].split(":")[0])}</h2>
<p class="k">{html.escape(c.get("kind", "").split(" (")[0])}</p>
<p><span class="chip">licence: {html.escape(lic)}</span><span class="chip lil">{len(c.get("prior_work_quotes", []))} quotes saved</span></p>
<p>{html.escape(rel)}</p></div>""")
        body = f"""<h1>What the research agents read</h1><div class="sub">{f["doc_n_sources"]} sources saved with their text; every claim carries a word for word quote</div>
<div class="grid s" data-s="1">{"".join(cells)}</div>"""
    elif name == "docs_design":
        des, sev = f["doc_design"], f["doc_sev"]
        fam = "".join(f"<li>{html.escape(q['name'].replace('_', ' '))} <span class='m'>{html.escape(q['answer_type'].replace('_', ' '))}</span></li>"
                      for q in des["question_families"])
        chk = "".join(f"<li>{html.escape(c['name'].replace('_', ' '))}</li>" for c in des["gates"]["checks"])
        lv = "".join(f"<li><b>{k}</b> {html.escape(v)}</li>" for k, v in f["doc_levels"])
        rb, sz = des["render_budget"], des.get("sizes", {})
        body = f"""<h1>The design for doc_3d</h1><div class="sub">Revision {f["doc_revision"]}, after the critic's review; approved by the user</div>
<div class="cols" style="top:230px">
<div class="col s" data-s="1"><h2>{f["doc_families"]} question types</h2><ul class="li">{fam}</ul></div>
<div class="col s" data-s="2"><h2>{f["doc_checks"]} image checks</h2><ul class="li">{chk}</ul></div>
<div class="col s" data-s="3" style="flex:1.5"><h2>Levels 0 to 2</h2><ul class="li sm">{lv}</ul></div></div>
<div class="note s" data-s="3" style="font-size:24px;color:#1d2433;bottom:60px">Critic: {f["doc_issues"]} issues ({sev["Blocker"]} blockers, {sev["Major"]} major, {sev["Minor"]} minor), fixed in revision {f["doc_revision"]}.
Render budget: Cycles, {rb["cycles_samples"]} samples, about {rb["target_seconds_per_frame"]} s per frame; pilot {sz.get("pilot", "?")} scenes, full set {sz.get("full", "?")}.</div>"""
    elif name == "problem":
        x = f["fail"]
        body = f"""<h1>Strong models still misread simple instruments</h1>
<div class="sub">A real answer from Qwen3-VL 30B on one of our test images</div>
<img src="{a('deck/assets/fail_dial_meter.jpg')}" style="position:absolute;left:150px;top:270px;width:900px;border-radius:14px;border:1px solid #d9e1ec">
<div class="qa" style="position:absolute;left:1120px;top:250px;width:680px">
<div class="lab">Question</div><div>{html.escape(x['q'])}</div>
<div class="s" data-s="1"><div class="lab">Qwen3-VL 30B said</div><div class="bad">{html.escape(x['said'])}</div></div>
<div class="s" data-s="2"><div class="lab">Correct answer, computed from the spec</div><div class="ok">{html.escape(x['truth'])}</div></div></div>
<div class="tag s" data-s="3" style="top:760px;font-size:40px">Labelled data you can trust is slow and costly to make by hand.</div>"""
    elif name == "instruments_gallery":
        t = lambda p, lab: f'<div class="tile"><img src="{a(p)}"><span>{lab}</span></div>'  # noqa: E731
        body = f"""<h1>Use case 1: reading instruments</h1><div class="sub">Every image drawn from a spec, at three difficulty levels</div>
<div class="row s" data-s="1" style="top:235px">{t('deck/assets/s_analog_clock.jpg', 'Clock')}{t('deck/assets/s_gauge_panel.jpg', 'Instrument panel')}{t('deck/assets/s_dial_meter.jpg', 'Electricity meter')}</div>
<div class="row s" data-s="2" style="top:640px">{t('deck/assets/s_measuring_cylinder.jpg', 'Measuring cylinder')}{t('deck/assets/s_thermometer.jpg', 'Thermometer')}
{t('deck/assets/g_gauge3d_a.jpg', 'Photoreal 3D gauge')}{t('deck/assets/g_gauge3d_b.jpg', 'Photoreal 3D gauge')}</div>"""
    elif name == "instruments_score":
        lab = {"dial_meter": "Electricity meter", "measuring_cylinder": "Measuring cylinder", "gauge_3d": "Photoreal 3D gauge",
               "analog_clock": "Clock", "thermometer": "Thermometer", "gauge_panel": "Instrument panel",
               "analog_gauge": "Single gauge", "chart_bar": "Bar chart", "chart_line": "Line chart", "chart_scatter": "Scatter plot"}
        acc = f["ft_acc"]
        gens = sorted([g for g in lab if g in acc], key=lambda g: acc[g]["ref"])
        rows = []
        for g in gens:
            v = acc[g]["ref"] * 100
            col = "#1B6EB5" if g.startswith("chart") else "#E08A2E"
            step = 2 if g.startswith("chart") else 1
            rows.append(f'<div class="bar s" data-s="{step}"><div class="n">{lab[g]}</div><div class="t" style="width:{v * 11:.0f}px;background:{col}"></div>'
                        f'<div class="v" style="color:{col}">{int(v + 0.5)}%</div></div>')
        body = f"""<h1>Instruments are where the 30B fails</h1>
<div class="sub">Qwen3-VL 30B, accuracy within tolerance on our test sets (clean images)</div>
<div class="bars">{"".join(rows)}</div>
<div class="note">Orange: instruments. Blue: charts, for comparison. Source: data/finetune/lib30b, matched test questions.</div>"""
    elif name == "charts_score":
        body = f"""<h1>Same questions, harder pictures</h1><div class="sub">Qwen3-VL 30B on {f['pair_n']} matched chart questions</div>
<div style="position:absolute;left:150px;top:250px;width:760px;text-align:center"><img src="{a('deck/assets/chain_chart.jpg')}" style="height:520px;border-radius:12px;border:1px solid #d9e1ec">
<div class="s" data-s="1" style="font-size:30px;color:#3b4456;margin-top:14px">Clean render <b style="font-size:64px;color:#1B6EB5;margin-left:16px">{f['clean_pct'].replace(' percent', '%')}</b></div></div>
<div style="position:absolute;left:1010px;top:250px;width:760px;text-align:center"><img src="{a('deck/assets/chain_photo.jpg')}" style="height:520px;border-radius:12px;border:1px solid #d9e1ec">
<div class="s" data-s="2" style="font-size:30px;color:#3b4456;margin-top:14px">Photo <b style="font-size:64px;color:#E08A2E;margin-left:16px">{f['photo_pct'].replace(' percent', '%')}</b></div></div>
<div class="note">Source: deck/data.json photo_pair; every photo answer is the clean chart's answer.</div>"""
    elif name == "one_line":
        txt = f["one_line"]
        body = f"""<h1>What you type</h1><div class="sub">One sentence starts a new benchmark</div>
<div class="prompt"><span id="ty"></span><span class="caret"></span></div>
<div class="tag s" data-s="1" style="top:700px;left:210px">That is the whole request.</div>
<script>const TXT = {json.dumps(txt)}; function anim(t) {{ document.getElementById('ty').textContent = TXT.slice(0, Math.round(TXT.length * t)); }}</script>"""
    elif name == "verify":
        body = f"""<h1>Two rules keep the data honest</h1><div class="sub">Checked by code on every image, before it is kept</div>
<img src="{a('deck/assets/ui_receipt.png')}" style="position:absolute;left:150px;top:230px;height:760px;border-radius:12px;border:1px solid #d9e1ec;box-shadow:0 8px 24px rgba(0,0,0,.08)">
<ul class="big s" data-s="1" style="left:900px;top:220px;width:900px;font-size:36px"><li><b>Every answer is computed</b> from the spec, never typed.</li></ul>
<ul class="big s" data-s="2" style="left:900px;top:350px;width:900px;font-size:36px"><li><b>Every image is measured again</b> and must match its spec.</li></ul>
<div class="s" data-s="3" style="position:absolute;left:900px;top:520px;width:900px">
<div style="font-size:30px;color:#3b4456;margin-bottom:14px">A failed check drops the image. It is never patched.</div>
<div style="display:flex;gap:24px"><div style="text-align:center"><img src="{a('deck/assets/rej_photo_text.jpg')}" style="width:420px;border-radius:10px;border:3px solid #c0392b"><div style="font-size:24px;color:#c0392b">Dropped: text added</div></div>
<div style="text-align:center"><img src="{a('deck/assets/rej_photo_frame.jpg')}" style="width:420px;border-radius:10px;border:3px solid #c0392b"><div style="font-size:24px;color:#c0392b">Dropped: chart cut off</div></div></div></div>"""
    elif name == "new_domains":
        nd = f["new_domains"] or {"items": []}
        cells = "".join(f"""<div class="nd"><img src="{(ROOT / it['image']).as_uri()}"><p>{html.escape(it['question'])}</p>
<p>Computed answer: <b>{html.escape(str(it['answer']))}</b></p></div>""" for it in nd["items"][:6])
        body = f"""<h1>{html.escape(nd.get('title', 'Next domains: first pilot images'))}</h1><div class="sub">{html.escape(nd.get('sub', 'Pilot images from generators being built now, each with a computed answer'))}</div>
<div class="row s" data-s="1" style="top:230px;white-space:normal">{cells}</div>"""
    else:
        raise ValueError(name)
    return (f"<!doctype html><html><head><meta charset='utf-8'><style>{PANEL_CSS}</style></head><body>"
            f"<div class='side'></div><div class='foot'></div>{body}<script>function show(n){{document.querySelectorAll('.s')"
            f".forEach(e=>e.classList.toggle('on', +e.dataset.s<=n));}}</script></body></html>")


def finetune_chart(f: dict, out: Path, after: bool) -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    label = {"chart_bar": "Bar chart", "chart_line": "Line chart", "chart_scatter": "Scatter plot",
             "chart_bar_photo": "Bar chart, photo", "chart_line_photo": "Line chart, photo",
             "chart_scatter_photo": "Scatter, photo", "log_bar_chart": "Log-scale bar chart",
             "analog_gauge": "Analog gauge", "gauge_panel": "Instrument panel", "gauge_3d": "3D gauge",
             "analog_clock": "Clock", "thermometer": "Thermometer", "measuring_cylinder": "Measuring cylinder",
             "dial_meter": "Electricity meter"}
    acc = f["ft_acc"]
    gens = sorted(acc, key=lambda g: acc[g]["ref"])
    y = np.arange(len(gens))
    fig, ax = plt.subplots(figsize=(11.2, 7.6), dpi=100)
    h = 0.38 if not after else 0.27
    ax.barh(y + h / 2, [acc[g]["ref"] * 100 for g in gens], h, color="#1B6EB5", label="Qwen3-VL 30B (reference)")
    ax.barh(y - h / 2, [acc[g]["base"] * 100 for g in gens], h, color="#E08A2E", label="Qwen3-VL 2B base")
    if after:
        ax.barh(y - 1.5 * h, [(acc[g]["after"] or 0) * 100 for g in gens], h, color="#2E9E6A",
                label="Qwen3-VL 2B fine-tuned")
    ax.set_yticks(y, [label.get(g, g) for g in gens], fontsize=14)
    ax.set_xlim(0, 100)
    ax.set_xlabel("Accuracy within tolerance (%)", fontsize=14)
    ax.tick_params(axis="x", labelsize=12)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    ax.grid(axis="x", color="#e3e8ef")
    ax.set_axisbelow(True)
    ax.legend(loc="lower right", fontsize=13, frameon=False)
    fig.tight_layout()
    fig.savefig(out, facecolor="white")
    plt.close(fig)


def group_chart(f: dict, out: Path, after: bool) -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    ft = f["ft_json"]
    groups = [{"label": "Overall", "before": ft["before"], "after": ft["after"], "big": ft["big"]}] + ft["groups"]
    y = np.arange(len(groups))[::-1]
    fig, ax = plt.subplots(figsize=(11.5, 7.4), dpi=100)
    h = 0.26
    series = [("before", "Qwen3-VL 2B base", "#E08A2E"), ("big", "Qwen3-VL 30B", "#1B6EB5")]
    if after:
        series.insert(1, ("after", "Qwen3-VL 2B fine-tuned", "#2E9E6A"))
    for i, (k, lab, col) in enumerate(series):
        off = (1 - i) * h if len(series) == 3 else (0.5 - i) * h
        vals = [g[k] * 100 for g in groups]
        ax.barh(y + off, vals, h, color=col, label=lab)
        for yy, v in zip(y + off, vals):
            ax.text(v + 1, yy, f"{int(v + 0.5)}%", va="center", fontsize=12, color="#1d2433")
    ax.set_yticks(y, [g["label"].replace(" (not in training)", "\n(not in training)") for g in groups], fontsize=15)
    ax.set_xlim(0, 108)
    ax.set_xlabel("Accuracy within tolerance (%)", fontsize=14)
    for sp in ("top", "right"):
        ax.spines[sp].set_visible(False)
    ax.grid(axis="x", color="#e3e8ef")
    ax.set_axisbelow(True)
    ax.legend(loc="lower center", bbox_to_anchor=(0.45, 1.0), ncol=3, fontsize=13, frameon=False)
    fig.tight_layout()
    fig.savefig(out, facecolor="white")
    plt.close(fig)


def loss_chart(f: dict, out: Path) -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    prog = [p for p in f["ft_progress"] if "loss" in p]
    fig, ax = plt.subplots(figsize=(5.2, 3.4), dpi=100)
    if prog:
        ax.plot([p["step"] for p in prog], [p["loss"] for p in prog], color="#1B6EB5", lw=2.2)
        ax.set_xlim(0, prog[-1]["max_steps"])
    ax.set_xlabel("optimizer step", fontsize=12)
    ax.set_ylabel("training loss", fontsize=12)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    ax.grid(color="#e3e8ef")
    fig.tight_layout()
    fig.savefig(out, facecolor="white")
    plt.close(fig)


def run_html(scene: dict, rec: Recorder, dash: Dash, f: dict) -> None:
    page = BUILD / scene["id"] / "panel.html"
    page.write_text(panel_html(scene["panel"], f))
    pg = dash.pg
    pg.goto(page.as_uri())
    pg.wait_for_timeout(600)
    for a in scene["do"]:
        if "mark" in a:
            rec.mark(a["mark"])
        elif "show" in a:
            pg.evaluate("(n) => show(n)", a["show"])
            p = rec.path()
            pg.screenshot(path=str(p), type="jpeg", quality=92)
            rec.motion(p)
        elif "anim" in a:        # call anim(t) for t in (0, 1]; one motion frame each
            n = a.get("n", 30)
            for i in range(1, n + 1):
                pg.evaluate("(t) => anim(t)", i / n)
                p = rec.path()
                pg.screenshot(path=str(p), type="jpeg", quality=92)
                rec.motion(p)
        elif "hold" in a:
            rec.hold(a["hold"])


# ----------------------------------------------------------------------------------- assembly

def ffprobe_dur(p: Path, stream: str) -> float:
    out = subprocess.run(["ffprobe", "-v", "error", "-select_streams", stream, "-show_entries",
                          "stream=duration", "-of", "csv=p=0", str(p)], capture_output=True, text=True).stdout
    try:
        return float(out.strip().splitlines()[0])
    except (ValueError, IndexError):
        return float("nan")


def encode(scene: dict, frames: list[tuple[Path, float]], dur: float) -> Path:
    d = BUILD / scene["id"]
    lst = d / "frames.txt"
    with open(lst, "w") as fh:
        for p, t in frames:
            fh.write(f"file '{p}'\nduration {max(t, 0.001):.4f}\n")
        fh.write(f"file '{frames[-1][0]}'\n")
    out = d / "clip.mp4"
    fade = f"fade=t=in:st=0:d=0.25:color=white,fade=t=out:st={dur - 0.3:.3f}:d=0.3:color=white"
    cmd = ["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", str(lst), "-i", str(d / "voice.wav"),
           "-vf", f"scale={W}:{H},fps={FPS_OUT},format=yuv420p,{fade}", "-c:v", "libx264", "-preset", "medium",
           "-crf", "20", "-r", str(FPS_OUT), "-c:a", "aac", "-b:a", "160k", "-ar", "48000", "-ac", "2",
           "-t", f"{dur:.3f}", "-movflags", "+faststart", str(out)]
    subprocess.run(cmd, check=True)
    return out


def srt_time(t: float) -> str:
    ms = int(round(t * 1000))
    return f"{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d},{ms % 1000:03d}"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="http://localhost:8602")
    ap.add_argument("--only", nargs="*", help="re-capture only these scenes (others reuse demo/build)")
    ap.add_argument("--check", action="store_true", help="dump a frame every 10 s to demo/build/check")
    ap.add_argument("--out", default=str(HERE / "Text_2_Task_demo.mp4"))
    a = ap.parse_args()
    BUILD.mkdir(exist_ok=True)
    f = facts()
    scenes = [s for s in SCENES if s.get("enabled", True)]
    dash = None
    clips, report = [], []
    t0 = 0.0
    srt = []
    try:
        for sc in scenes:
            timing = narrate(sc, f)
            d = BUILD / sc["id"]
            clip = d / "clip.mp4"
            redo = a.only is None or sc["id"] in a.only or not clip.exists()
            if redo:
                print(f"[{sc['id']}] capture ({timing['dur']:.1f} s of narration)", flush=True)
                bounds, _ = segment_bounds(sc, timing)
                rec = Recorder(d)
                if sc["kind"] in ("ui", "terminal", "html") and dash is None:
                    dash = Dash(a.base)
                if sc["kind"] == "ui":
                    run_ui(sc, rec, dash)
                elif sc["kind"] == "card":
                    run_card(sc, rec, f)
                elif sc["kind"] == "zoom":
                    run_zoom(sc, rec, bounds)
                elif sc["kind"] == "terminal":
                    run_terminal(sc, rec, bounds, dash, f)
                elif sc["kind"] == "html":
                    run_html(sc, rec, dash, f)
                frames = rec.allocate(bounds)
                encode(sc, frames, timing["dur"])
                (d / "timing.json").write_text(json.dumps(timing, indent=1))
            clips.append(clip)
            vd, ad = ffprobe_dur(clip, "v:0"), ffprobe_dur(clip, "a:0")
            report.append((sc["id"], t0, timing["dur"], vd, ad))
            for c in timing["cues"]:
                srt.append((t0 + c["start"], t0 + c["end"], c["text"]))
            t0 += vd
    finally:
        if dash:
            dash.close()
    lst = BUILD / "clips.txt"
    lst.write_text("".join(f"file '{c}'\n" for c in clips))
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", str(lst),
                    "-c", "copy", "-movflags", "+faststart", a.out], check=True)
    with open(HERE / "narration.srt", "w") as fh:
        for i, (s, e, t) in enumerate(srt, 1):
            fh.write(f"{i}\n{srt_time(s)} --> {srt_time(e)}\n{t}\n\n")
    total_v, total_a = ffprobe_dur(Path(a.out), "v:0"), ffprobe_dur(Path(a.out), "a:0")
    print(f"\n{'scene':22s} {'start':>7s} {'narr':>6s} {'video':>6s} {'audio':>6s}")
    for sid, st_, nd, vd, ad in report:
        print(f"{sid:22s} {st_:7.1f} {nd:6.1f} {vd:6.2f} {ad:6.2f}")
    print(f"total video {total_v:.1f} s, audio {total_a:.1f} s -> {a.out}")
    (BUILD / "timings.json").write_text(json.dumps(
        [{"id": r[0], "start": round(r[1], 2), "narration": r[2], "video": r[3], "audio": r[4]} for r in report],
        indent=1))
    if a.check:
        chk = BUILD / "check"
        shutil.rmtree(chk, ignore_errors=True)
        chk.mkdir()
        subprocess.run(["ffmpeg", "-v", "error", "-i", a.out, "-vf", "fps=1/10,scale=960:540",
                        str(chk / "t%03d.jpg")], check=True)
        print("check frames in", chk)


if __name__ == "__main__":
    main()
