"""Score a model's reply against a task's expected answer. Every score is between 0 and 1.

Scoring is strict about content and lenient about wrapping: a JSON object inside a code fence counts, extra
whitespace or a trailing period does not cost points, but a wrong field or a wrong number does.
"""
from __future__ import annotations

import json
import re

from .tasks import CATALOG, Task


def _names(singular: str, plural: str) -> set[str]:
    """Every fair way to name a catalog item: singular, plural, and for "pair of pruning shears" just the product."""
    names = {singular, plural}
    for n in (singular, plural):
        head, sep, product = n.partition(" of ")
        if sep and head in {"bag", "bags", "pack", "packs", "pair", "pairs", "roll", "rolls"}:
            names.add(product)
    return names


_ITEM_NAMES = {_s: _names(_s, _p) for _s, _p, *_ in CATALOG}

_THINK = re.compile(r"<think>.*?</think>", re.S | re.I)
_FENCE = re.compile(r"```(?:json)?\s*(.*?)```", re.S | re.I)
_INT = re.compile(r"-?\d[\d,]*")


def clean(reply: str) -> str:
    """Drop a reasoning block some models emit before the answer."""
    return _THINK.sub("", reply or "").strip()


def _json_object(text: str):
    m = _FENCE.search(text)
    if m:
        text = m.group(1)
    start, end = text.find("{"), text.rfind("}")
    if start < 0 or end <= start:
        return None
    try:
        obj = json.loads(text[start:end + 1])
    except json.JSONDecodeError:
        return None
    return obj if isinstance(obj, dict) else None


def _norm(s) -> str:
    return re.sub(r"\s+", " ", str(s)).strip().strip(".").lower()


def check_extract(reply: str, expected: dict) -> dict[str, bool]:
    obj = _json_object(reply)
    out = {"valid_json": obj is not None}
    for key, want in expected.items():
        got = (obj or {}).get(key)
        if isinstance(want, (int, float)) and not isinstance(want, bool):
            try:
                out[key] = abs(float(str(got).replace("$", "")) - float(want)) < 1e-6
            except (TypeError, ValueError):
                out[key] = False
        else:     # "bags of compost" or "compost" for "bag of compost" is still the right item
            out[key] = got is not None and _norm(got) in {_norm(n) for n in _ITEM_NAMES.get(want, {want})}
    return out


def check_arith(reply: str, expected: int) -> dict[str, bool]:
    nums = _INT.findall(reply)
    return {"answer": bool(nums) and int(nums[-1].replace(",", "")) == expected}


def check_classify(reply: str, expected: str) -> dict[str, bool]:
    shelves = {"mystery", "science", "cooking", "travel"}
    named = {w for w in re.findall(r"[a-z]+", reply.lower()) if w in shelves}
    return {"one_shelf": len(named) == 1, "answer": named == {expected}}


def check_sort(reply: str, expected: list[str]) -> dict[str, bool]:
    got = [_norm(w) for w in reply.strip().splitlines()[0].split(",")] if reply.strip() else []
    want = [w.lower() for w in expected]
    return {"same_words": sorted(got) == sorted(want), "answer": got == want}


CHECKS = {"extract": check_extract, "arith": check_arith, "classify": check_classify, "sort": check_sort}
# The score that counts: extract gives partial credit per field; the others need the right answer.
_SCORED = {"extract": lambda c: sum(v for k, v in c.items() if k != "valid_json") / (len(c) - 1)}


def checks(task: Task, reply: str) -> dict[str, bool]:
    """Every named check for this reply, so a report can say what went wrong, not only how much."""
    return CHECKS[task.kind](clean(reply), task.expected)


def score_checks(kind: str, c: dict[str, bool]) -> float:
    return float(_SCORED[kind](c)) if kind in _SCORED else float(c["answer"])


def score(task: Task, reply: str) -> float:
    return score_checks(task.kind, checks(task, reply))


def score_extract(reply: str, expected: dict) -> float:
    return score_checks("extract", check_extract(clean(reply), expected))


def score_arith(reply: str, expected: int) -> float:
    return score_checks("arith", check_arith(clean(reply), expected))


def score_classify(reply: str, expected: str) -> float:
    return score_checks("classify", check_classify(clean(reply), expected))


def score_sort(reply: str, expected: list[str]) -> float:
    return score_checks("sort", check_sort(clean(reply), expected))
