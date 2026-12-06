"""Collect images and numbers for the submission deck into deck/assets and deck/data.json."""
import glob, json, shutil, sys
from pathlib import Path
from PIL import Image
sys.path.insert(0, "src")
R = Path("."); A = Path("deck/assets"); A.mkdir(parents=True, exist_ok=True)

def crop(src, box, dst):
    Image.open(src).convert("RGB").crop(box).save(A / dst)

crop(A / "tpl-02.png", (0, 0, 1920, 119), "header.png")
crop(A / "tpl-02.png", (0, 1051, 1920, 1080), "footer.png")
crop(A / "tpl-01.png", (0, 0, 1920, 1080), "title_full.png")
crop(A / "tpl-11.png", (0, 0, 1920, 1080), "thanks_full.png")

def ds(gen, lv, photo=False):
    name = gen + ("_photo" if photo else "")
    for b in ("data/library", "data/server_samples"):
        d = Path(b) / name / f"l{lv}"
        for f in ("tasks.jsonl", "tasks_sample.jsonl"):
            if (d / f).exists():
                return d, [json.loads(l) for l in open(d / f)]
    return None, []

def first(gen, lv, idx, photo=False, fam=None):
    d, ts = ds(gen, lv, photo)
    imgs = []
    for t in ts:
        if t["image"] not in imgs: imgs.append(t["image"])
    img = imgs[min(idx, len(imgs) - 1)]
    rows = [t for t in ts if t["image"] == img]
    return d / img, rows

picks = {"chart_bar_photo": ("chart_bar", 1, 0, True), "chart_bar_photo2": ("chart_bar", 1, 7, True),
         "chart_bar_photo3": ("chart_bar", 1, 15, True), "chart_line": ("chart_line", 1, 2, False),
         "chart_scatter": ("chart_scatter", 1, 3, False), "analog_clock": ("analog_clock", 1, 2, False),
         "thermometer": ("thermometer", 1, 1, False), "dial_meter": ("dial_meter", 1, 1, False),
         "measuring_cylinder": ("measuring_cylinder", 1, 2, False), "gauge_3d": ("gauge_3d", 1, 1, False),
         "gauge_panel": ("gauge_panel", 2, 1, False), "log_bar_chart": ("log_bar_chart", 1, 1, False),
         "analog_gauge": ("analog_gauge", 1, 1, False)}
data = {"samples": {}}
for k, (g, lv, i, ph) in picks.items():
    p, rows = first(g, lv, i, ph)
    im = Image.open(p).convert("RGB"); im.thumbnail((1400, 1400)); im.save(A / f"s_{k}.jpg", quality=90)
    data["samples"][k] = {"w": im.width, "h": im.height,
                          "qa": [{"family": r["family"], "q": r["question"].split(" Finish")[0].split(" Answer with")[0],
                                  "a": r["answer"], "tol": r.get("tolerance")} for r in rows],
                          "checks": rows[0].get("checks", [])}

# photo chain for the hero photo: realism reference, blank page photographed, exact chart, composite
pilot = Path("data/photoreal_pilot")
_, rows = first("chart_bar", 1, 0, True)
# prefer an example whose style reference is a neutral CC0 office photo (no people, no events)
import re
cred = {c["file"]: c for c in json.load(open("data/photo_refs/credits.json"))}
neutral = lambda f: f in cred and cred[f]["licence"].startswith("cc0") and \
    re.search(r"graph|chart|analytic|laptop|office", cred[f]["title"], re.I)
_, all_rows = ds("chart_bar", 1, True)
good = [r for r in all_rows if r["provenance"]["photo"].get("scene_file") and neutral(r["provenance"]["photo"].get("ref"))]
good.sort(key=lambda r: r["image"] != "images/chart_bar-10_v0.jpg")   # the example chosen for the deck
if good:
    rows = [r for r in all_rows if r["image"] == good[0]["image"]]
ph = rows[0]["provenance"]["photo"]
hero = Path("data/library/chart_bar_photo/l1") / rows[0]["image"]
clean = Path("data/library/chart_bar/l1") / (ph.get("clean_image") or "images/chart_bar-0.png")
scene_name = ph.get("scene_file")
if not scene_name:   # pilot rows predate scene_file: look it up in the pilot candidates
    scene_name = next(json.loads(l)["scene_file"] for l in open(pilot / "chart_bar_composite/l1/candidates.jsonl")
                      if json.loads(l)["raw"].endswith(Path(rows[0]["image"]).name))
scene = next(p for p in (Path("data/photoreal_scenes/raw") / scene_name,
                         pilot / "photoreal/scenes/raw" / scene_name) if p.exists())
ref = Path("data/photo_refs") / ph["ref"]
for src, dst in [(scene, "chain_scene.jpg"), (ref, "chain_ref.jpg"), (clean, "chain_chart.jpg"), (hero, "chain_photo.jpg")]:
    im = Image.open(src).convert("RGB"); im.thumbnail((1200, 1200)); im.save(A / dst, quality=90)
# rejected photos that show their reason clearly (chosen by eye), else the first of that reason
rej = sorted(glob.glob("data/library/chart_*_photo/l*/rejected/*.jpg"))
data["rejected"] = []
for key, prefer in [("photo_text", "chart_bar_photo/l0/rejected/photo_text__chart_bar-0_v1.jpg"),
                    ("photo_frame", "chart_bar_photo/l1/rejected/photo_frame__chart_bar-15_v1.jpg"),
                    ("photo_nothing_added", "chart_bar_photo/l0/rejected/photo_nothing_added__chart_bar-1_v1.jpg")]:
    cands = [x for x in rej if x.endswith(prefer)] + [x for x in rej if f"/{key}__" in x]
    if cands:
        im = Image.open(cands[0]).convert("RGB"); im.thumbnail((900, 900)); im.save(A / f"rej_{key}.jpg", quality=88)
        data["rejected"].append(key)

# worked example: the clean chart behind the hero photo, its spec, questions, answers and model answers
F = "results-openai-Qwen_Qwen3-VL-30B-A3B-Instruct-FP8-default.jsonl"
def load_res(p):
    return {json.loads(l)["task_id"]: json.loads(l) for l in open(p)} if Path(p).exists() else {}
_, clean_rows = ds("chart_bar", 1)
ex_rows = [r for r in clean_rows if r["image"] == (ph.get("clean_image") or "images/chart_bar-0.png")]
res_clean = load_res(f"data/server_samples/chart_bar/l1/{F}")
res_photo = load_res(f"data/library/chart_bar_photo/l1/{F}")
hero_tag = rows[0]["task_id"].rsplit("-photo", 1)[1]
def short_q(q):
    return re.split(r" Finish with| Answer with| Answer yes", q)[0]
def fmt(a):
    if isinstance(a, list):
        v, u = a; v = int(v) if float(v).is_integer() else v
        return f"{v:,} {u}".strip() if isinstance(v, int) else f"{v} {u}".strip()
    return str(a)
data["example"] = {
    "spec": ex_rows[0]["provenance"]["spec"] if ex_rows else {},
    "qa": [{"family": r["family"], "q": short_q(r["question"]), "a": fmt(r["answer"]), "tol": r.get("tolerance"),
            "clean_ok": res_clean.get(r["task_id"], {}).get("correct"),
            "photo_ok": res_photo.get(f"{r['task_id']}-photo{hero_tag}", {}).get("correct"),
            "photo_said": res_photo.get(f"{r['task_id']}-photo{hero_tag}", {}).get("parsed")} for r in ex_rows],
    "checks": [c["name"] for c in (ex_rows[0]["checks"] if ex_rows else []) if c["passed"]],
}

# real model failures: Qwen3-VL 30B wrong answers on medium (level 1) instruments
data["fails"] = []
for g, tid, label in [("dial_meter", "dial_meter-3-read_meter", "Electricity meter"),
                      ("analog_clock", "analog_clock-2-read_time", "Clock"),
                      ("thermometer", "thermometer-3-read_celsius", "Thermometer"),
                      ("measuring_cylinder", "measuring_cylinder-7-read_volume", "Measuring cylinder")]:
    d, ts = ds(g, 1)
    t = next((x for x in ts if x["task_id"] == tid), None)
    r = load_res(f"data/server_samples/{g}/l1/{F}").get(tid)
    if not t or not r or r["correct"]:
        continue
    im = Image.open(d / t["image"]).convert("RGB")
    bg = Image.new("RGB", im.size, im.getpixel((2, 2)))      # trim flat margins around tall instruments
    from PIL import ImageChops
    box = ImageChops.difference(im, bg).getbbox()
    if box:
        pad = 16; im = im.crop((max(0, box[0] - pad), max(0, box[1] - pad), min(im.width, box[2] + pad), min(im.height, box[3] + pad)))
    im.thumbnail((900, 900)); im.save(A / f"fail_{g}.jpg", quality=90)
    unit = t["answer"][1] if isinstance(t["answer"], list) else ""
    said = r["parsed"]; said = int(said) if isinstance(said, float) and said.is_integer() else said
    said = f"{said:,}" if isinstance(said, int) else str(said)
    data["fails"].append({"gen": g, "label": label, "q": short_q(t["question"]), "truth": fmt(t["answer"]),
                          "said": f"{said} {unit}".strip(), "tol": t.get("tolerance")})

# the chart orchestrator run: cost and time per stage, verified quotes
run = Path("runs/20261206-103925")
stages = {}
for f in sorted(run.glob("*.log")):
    m = re.findall(r"duration_ms=(\d+).*?total_cost_usd=([0-9.]+)", f.read_text())
    if m:
        stages[f.stem] = {"minutes": int(m[-1][0]) / 60000, "cost": float(m[-1][1])}
cv = json.load(open(run / "cards_verification.json")) if (run / "cards_verification.json").exists() else {}
data["request"] = json.load(open(run / "brief.json"))["request"] if (run / "brief.json").exists() else ""
data["agent_run"] = {"stages": stages, "cost": sum(v["cost"] for v in stages.values()),
                     "minutes": sum(v["minutes"] for v in stages.values()), "cards": len(cv),
                     "quotes": sum(v["quotes"] for v in cv.values()), "verified": sum(v["verified"] for v in cv.values())}
data["chart_questions"] = sum(sum(1 for _ in open(f)) for g in ("chart_bar", "chart_line", "chart_scatter")
                              for f in glob.glob(f"data/library/{g}/l*/tasks.jsonl"))
data["new_charts"] = [g for g in ("chart_grouped_bar", "chart_stacked_bar", "chart_pie")
                      if glob.glob(f"data/library/{g}/l*/tasks.jsonl")]
# fine-tuning results, written by the training run when it finishes (never filled by hand)
data["finetune"] = json.load(open("deck/finetune.json")) if Path("deck/finetune.json").exists() else None

# numbers
cal = {}
for f in glob.glob("data/server_samples/*_calibration.json") + glob.glob("data/library/*_calibration.json"):
    c = json.load(open(f)); cal[c["generator"]] = c["accuracy_by_level"]
data["calibration"] = cal
lib = {}
for f in ("data/server_samples/library_build_report.json", "data/library/library_build_report.json"):
    if Path(f).exists(): lib.update(json.load(open(f)))
from vtf.generators.registry import REGISTRY, get_generator
fams = {n: len(get_generator(n).families()) for n in REGISTRY}
lib = {k: v for k, v in lib.items() if k.split("/")[0] in REGISTRY}
data["generators"] = len(REGISTRY)
data["tasks"] = sum(v["kept"] * fams.get(k.split("/")[0], 0) for k, v in lib.items())
data["scenes_kept"] = sum(v["kept"] for v in lib.values())
data["scenes_req"] = sum(v["requested"] for v in lib.values())
photo = {}
for f in glob.glob("data/library/chart_*_photo/l*/build_report.json"):
    r = json.load(open(f)); photo[f.split("/")[2] + "/" + f.split("/")[3]] = r
data["photo"] = photo
data["photo_tasks"] = sum(sum(1 for _ in open(Path(f).parent / "tasks.jsonl"))
                          for f in glob.glob("data/library/chart_*_photo/l*/build_report.json"))
# Qwen on the same questions: clean chart vs its verified photo (sighted run only, paired by task id)
F = "results-openai-Qwen_Qwen3-VL-30B-A3B-Instruct-FP8-default.jsonl"
pair = [0, 0, 0]
for k in photo:
    g, lv = k.split("/")[0].removesuffix("_photo"), k.split("/")[1]
    cf, pf = Path(f"data/server_samples/{g}/{lv}/{F}"), Path(f"data/library/{k}/{F}")
    if not (cf.exists() and pf.exists()):
        continue
    clean = {json.loads(l)["task_id"]: json.loads(l)["correct"] for l in open(cf)}
    for l in open(pf):
        r = json.loads(l); b = r["task_id"].rsplit("-photo", 1)[0]
        if b in clean:
            pair[0] += clean[b]; pair[1] += r["correct"]; pair[2] += 1
data["photo_pair"] = {"clean": pair[0] / pair[2], "photo": pair[1] / pair[2], "n": pair[2]} if pair[2] else None
res = {}
for f in glob.glob("data/**/results-*.jsonl", recursive=True):
    rs = [json.loads(l) for l in open(f)]
    if rs:
        res[f.replace("data/", "")] = [len(rs), sum(r["correct"] for r in rs) / len(rs)]
data["results"] = res

# hand-picked images for the redesigned deck (chosen by eye from contact sheets: sharp, well lit, no people)
PICKS = {"hero": "data/library/chart_bar_photo/l0/images/chart_bar-70_v2.jpg",
         "g_gauge3d_a": "data/server_samples/gauge_3d/l0/images/gauge_3d-11.png",
         "g_gauge3d_b": "data/server_samples/gauge_3d/l0/images/gauge_3d-4.png",
         "g_bar_photo": "data/library/chart_bar_photo/l1/images/chart_bar-51_v0.jpg",
         "g_line_photo": "data/library/chart_line_photo/l1/images/chart_line-28_v1.jpg",
         "g_scatter_photo": "data/library/chart_scatter_photo/l0/images/chart_scatter-58_v0.jpg"}
for k, f in PICKS.items():
    if Path(f).exists():
        im = Image.open(f).convert("RGB"); im.thumbnail((1600, 1600)); im.save(A / f"{k}.jpg", quality=90)
hero_rows = [json.loads(l) for l in open("data/library/chart_bar_photo/l0/tasks.jsonl") if '"images/chart_bar-70_v2.jpg"' in l]
data["hero"] = [{"family": r["family"], "q": short_q(r["question"]), "a": fmt(r["answer"]), "tol": r.get("tolerance")} for r in hero_rows]
json.dump(data, open("deck/data.json", "w"), indent=1, default=str)
print(json.dumps({k: v for k, v in data.items() if k not in ("samples", "results")}, default=str)[:1500])
