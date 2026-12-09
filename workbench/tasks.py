"""Synthetic task suite: generated from a seed, never loaded from a data file.

Every item has a prompt and an expected answer that a script can check, so quality is measured the same way on
every machine. The same seed and size always produce the same suite, and `suite_fingerprint` proves it.

The four task kinds are deliberately ordinary jobs people hand to a small local model:
  extract   pull four fields out of a free-text order note and return JSON
  arith     a two-step word problem with one integer answer
  classify  put a short book blurb into one of four shelves
  sort      put a list of words in alphabetical order and return them comma-separated
All content is invented: a fictional garden-supply shop and a fictional library.
"""
from __future__ import annotations

import hashlib
import json
import random
from dataclasses import asdict, dataclass, field

KINDS = ("extract", "arith", "classify", "sort")

ITEMS = ["clay pot", "seed tray", "watering can", "trowel", "bag of compost", "plant label", "pruning shears",
         "hose nozzle", "bulb planter", "garden twine"]
DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"]
ORDER_TEMPLATES = [
    "Hi, could you send {q} x {item} at ${p} each? We'd like delivery on {day}. Thanks!",
    "Order note: {item}, quantity {q}, unit price ${p}. Please deliver {day}.",
    "Please put aside {q} of the {item} (listed at ${p} apiece) and bring them over on {day}.",
    "For {day} delivery: {item} - {q} units - ${p} per unit.",
]

SHELVES = {
    "mystery": ["a detective", "a missing heirloom", "a locked room", "an anonymous letter", "a midnight alibi"],
    "science": ["tide pools", "how volcanoes form", "the life of bees", "orbital mechanics", "soil microbes"],
    "cooking": ["slow-cooked stews", "sourdough starters", "weeknight noodles", "spice blends", "summer preserves"],
    "travel": ["a coastal rail journey", "mountain villages", "night markets", "a river crossing by ferry",
               "island hopping"],
}
BLURB_TEMPLATES = [
    "A book about {topic}, full of {extra}.",
    "Readers follow {topic} across {extra}.",
    "{Topic}, explained with {extra}.",
]
EXTRAS = ["short chapters", "careful detail", "vivid scenes", "many small surprises", "clear diagrams"]

WORDS = ["maple", "cedar", "birch", "aspen", "willow", "alder", "hazel", "rowan", "larch", "elm", "spruce", "yew",
         "juniper", "linden", "poplar", "sorrel", "fennel", "thyme", "basil", "clover"]

INSTRUCTIONS = {
    "extract": ("Read the order note and return only a JSON object with the keys "
                '"item" (string), "quantity" (integer), "unit_price" (number) and "delivery_day" (string). '
                "No other text."),
    "arith": "Solve the problem. Reply with only the final answer as a whole number.",
    "classify": "Which shelf does this book belong on: mystery, science, cooking or travel? Reply with one word.",
    "sort": "Sort these words alphabetically. Reply with only the sorted words, separated by commas.",
}


@dataclass(frozen=True)
class Task:
    id: str
    kind: str
    prompt: str
    expected: object
    meta: dict = field(default_factory=dict)


def _extract(rng: random.Random, i: int) -> Task:
    item, q, day = rng.choice(ITEMS), rng.randint(2, 40), rng.choice(DAYS)
    price = rng.choice([1.5, 2.25, 3.0, 4.75, 6.5, 8.0, 12.4, 15.99])
    note = rng.choice(ORDER_TEMPLATES).format(item=item, q=q, p=f"{price:.2f}", day=day)
    return Task(f"extract-{i:03d}", "extract", f"{INSTRUCTIONS['extract']}\n\nOrder note: {note}",
                {"item": item, "quantity": q, "unit_price": price, "delivery_day": day})


def _arith(rng: random.Random, i: int) -> Task:
    trays, per, sold = rng.randint(3, 12), rng.randint(4, 15), rng.randint(1, 20)
    total = trays * per
    sold = min(sold, total - 1)
    text = (f"A greenhouse has {trays} seed trays with {per} seedlings in each tray. "
            f"{sold} seedlings are sold. How many seedlings are left?")
    return Task(f"arith-{i:03d}", "arith", f"{INSTRUCTIONS['arith']}\n\n{text}", total - sold)


def _classify(rng: random.Random, i: int) -> Task:
    shelf = rng.choice(sorted(SHELVES))
    topic = rng.choice(SHELVES[shelf])
    tpl = rng.choice(BLURB_TEMPLATES)
    blurb = tpl.format(topic=topic, Topic=topic[:1].upper() + topic[1:], extra=rng.choice(EXTRAS))
    return Task(f"classify-{i:03d}", "classify", f"{INSTRUCTIONS['classify']}\n\nBlurb: {blurb}", shelf)


def _sort(rng: random.Random, i: int) -> Task:
    words = rng.sample(WORDS, rng.randint(5, 8))
    return Task(f"sort-{i:03d}", "sort", f"{INSTRUCTIONS['sort']}\n\nWords: {', '.join(words)}", sorted(words))


MAKERS = {"extract": _extract, "arith": _arith, "classify": _classify, "sort": _sort}


def generate(seed: int = 7, per_kind: int = 10, kinds: tuple[str, ...] = KINDS) -> list[Task]:
    """The suite for this seed: `per_kind` items of each kind, in a fixed order."""
    unknown = set(kinds) - set(KINDS)
    if unknown:
        raise ValueError(f"unknown task kinds: {sorted(unknown)}")
    rng = random.Random(seed)
    return [MAKERS[k](rng, i) for k in kinds for i in range(per_kind)]


def suite_fingerprint(tasks: list[Task]) -> str:
    """A short hash of the whole suite. Equal fingerprints mean two runs asked exactly the same questions."""
    blob = json.dumps([asdict(t) for t in tasks], sort_keys=True).encode()
    return hashlib.sha256(blob).hexdigest()[:12]
