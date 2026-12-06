"""Deterministic scorer: parse the 'Answer:' line, apply the task's tolerance and unit check."""
from __future__ import annotations

import re

NUM = r"[-+]?\d*\.?\d+"


def parse_answer(text: str) -> str:
    lines = [ln for ln in text.strip().splitlines() if ln.lower().startswith("answer:")]
    return (lines[-1] if lines else text.strip().splitlines()[-1] if text.strip() else "") \
        .split(":", 1)[-1].strip()


ABSTAIN = "cannot be determined"  # reference answer when the evidence is hidden
ABSTAIN_RE = re.compile(r"\b(cannot|can ?not|can't|unable to)\b[^.]*\bdetermin|\bundeterminable\b"
                        r"|\bnot (visible|determinable|readable)\b|\bunknown\b|\bobscured\b", re.I)


def _label_key(s: str) -> str:
    s = re.sub(r"^\s*(the\s+)?(gauge|tag|bar)\s+", "", s.strip(), flags=re.I)
    return re.sub(r"[^a-z0-9]", "", s.lower())


TIME_RE = re.compile(r"(\d{1,2})\s*[:.h]\s*(\d{2})")


def clock_minutes(text: str) -> int | None:
    """'10:31', '10.31 am', '22:31' -> minutes on a 12-hour dial (0..719)."""
    m = TIME_RE.search(text)
    if not m:
        return None
    h, mi = int(m.group(1)), int(m.group(2))
    return None if mi > 59 or h > 24 else (h % 12) * 60 + mi


def score(task: dict, prediction: str) -> dict:
    ans = parse_answer(prediction).replace("°", " deg ")
    if task["answer_type"] == "yes_no":
        got = "yes" if re.match(r"\s*yes\b", ans, re.I) else "no" if re.match(r"\s*no\b", ans, re.I) else None
        return {"parsed": got, "correct": got == task["answer"], "format_error": got is None}
    if task["answer_type"] == "label":
        got = _label_key(ans)
        return {"parsed": ans, "correct": bool(got) and got == _label_key(task["answer"]),
                "format_error": not got}
    if task["answer_type"] == "time":  # circular difference on a 12-hour dial
        got = clock_minutes(ans)
        if got is None:
            return {"parsed": None, "correct": False, "format_error": True}
        diff = abs(got - clock_minutes(task["answer"]))
        diff = min(diff, 720 - diff)
        return {"parsed": ans, "abs_error": diff, "format_error": False,
                "correct": diff <= task["tolerance"] + 1e-9}
    if task["answer_type"] == "number_unit":
        abstained = bool(ABSTAIN_RE.search(ans))
        if task["answer"] == ABSTAIN:  # only an abstention is right when the needle is hidden
            return {"parsed": ans, "abstained": abstained, "correct": abstained,
                    "format_error": False}
        if abstained:  # abstaining on a readable gauge is wrong, and counted separately
            return {"parsed": None, "abstained": True, "correct": False, "format_error": False}
        true_v, true_u = task["answer"]
        m = re.search(NUM, ans.replace(",", ""))
        if not m:
            return {"parsed": None, "correct": False, "format_error": True}
        v = float(m.group())
        unit_ok = true_u.lower() in ans.lower()
        err = abs(v - true_v)
        return {"parsed": v, "abs_error": err, "unit_ok": unit_ok, "format_error": False,
                "correct": unit_ok and err <= task["tolerance"] + 1e-9}
    raise NotImplementedError(task["answer_type"])
