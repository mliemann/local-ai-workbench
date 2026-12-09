"""Synthetic task suite: generated from a seed, never loaded from a data file.

Every item has a prompt and an expected answer that a script can check, so quality is measured the same way on
every machine. The same seed and size always produce the same suite, and `suite_fingerprint` proves it.

The four task kinds are ordinary jobs people hand to a small local model, set in one invented world: a small
garden-supply shop that also runs a lending library of gardening and other books.
  extract   pull four fields out of a customer's order message and return JSON
  arith     a two-step stock or garden word problem with one whole-number answer
  classify  put a short book blurb on one of four library shelves
  sort      put a list of plant names in alphabetical order, comma-separated
"""
from __future__ import annotations

import hashlib
import json
import random
from dataclasses import asdict, dataclass, field

KINDS = ("extract", "arith", "classify", "sort")

# The shop's price list: (singular, plural, unit price, a sensible order range).
CATALOG = [
    ("clay pot", "clay pots", 4.50, (2, 24)),
    ("seed tray", "seed trays", 2.25, (5, 40)),
    ("watering can", "watering cans", 14.99, (1, 4)),
    ("hand trowel", "hand trowels", 8.75, (1, 6)),
    ("bag of compost", "bags of compost", 6.50, (2, 20)),
    ("pack of plant labels", "packs of plant labels", 3.20, (1, 10)),
    ("pair of pruning shears", "pairs of pruning shears", 19.95, (1, 3)),
    ("hose nozzle", "hose nozzles", 7.40, (1, 5)),
    ("bulb planter", "bulb planters", 11.00, (1, 4)),
    ("roll of garden twine", "rolls of garden twine", 2.80, (1, 12)),
]
DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"]
ORDER_TEMPLATES = [
    "Hi, could you send {q} {items} at ${p} each? Delivery on {day} would be ideal. Thanks!",
    "Order: {q} x {item} (${p} each). Please deliver on {day}.",
    "Hello! I'd like {q} {items}, listed at ${p} apiece, delivered this {day} if possible.",
    "Please set aside {q} {items} for me at the ${p} price and drop them off on {day}.",
    "Can I order {q} {items}? Your site says ${p} each. {day} delivery, please.",
]

def _sold(r):
    a, b = r.randint(4, 12), r.randint(6, 18)
    c = r.randint(5, min(30, a * b - 1))
    return (f"The shop has {a} seed trays with {b} seedlings in each tray. It sells {c} seedlings on Saturday. "
            f"How many seedlings are left?", a * b - c)


def _cracked(r):
    a, b = r.randint(3, 9), r.randint(6, 12)
    c = r.randint(1, 8)
    return (f"A delivery brings {a} boxes of {b} clay pots. {c} pots arrive cracked and are thrown away. "
            f"How many pots can the shop sell?", a * b - c)


def _compost(r):
    a, b = r.randint(2, 6), r.randint(3, 6)
    c = r.randint(1, a * b - 1)
    return (f"Each raised bed needs {b} bags of compost. A customer is building {a} beds and already has {c} bags. "
            f"How many more bags do they need?", a * b - c)


def _bulbs(r):
    a, b = r.randint(5, 15), r.randint(8, 20)
    c = r.randint(10, min(40, a * b - 1))
    return (f"The shop orders {a} packs of tulip bulbs with {b} bulbs in each pack. Staff plant {c} bulbs in the "
            f"display bed. How many bulbs are left to sell?", a * b - c)


def _baskets(r):
    a, b, c = r.randint(4, 12), r.randint(3, 8), r.randint(2, 15)
    return (f"Each hanging basket holds {b} plants. The shop makes {a} baskets and has {c} plants left over. "
            f"How many plants did it start with?", a * b + c)


ARITH_TEMPLATES = [_sold, _cracked, _compost, _bulbs, _baskets]   # every one needs two steps

SHELVES = {
    "mystery": [
        "A retired gardener finds a stranger's footprints in her locked greenhouse and sets out to learn who has "
        "a key.",
        "When the prize marrow vanishes the night before the village show, the youngest judge starts asking questions.",
        "An anonymous letter arrives at the allotment society, and every member has something to hide.",
        "A detective on holiday is drawn into the case of a missing heirloom ring buried somewhere in a walled garden.",
        "Three guests, one locked library and a will that someone has rewritten in pencil.",
        "A night watchman's alibi falls apart when the frost shows whose boots crossed the lawn after midnight.",
    ],
    "science": [
        "How bees find their way home, explained with field experiments and clear diagrams.",
        "What lives in a handful of soil, from fungi to bacteria, and why plants depend on it.",
        "A plain-language tour of how volcanoes form and what their eruptions do to the land around them.",
        "Why leaves change colour in autumn: the chemistry of pigments, told through a single maple tree.",
        "The tide pool as a laboratory: how anemones, crabs and algae share a few square metres of rock.",
        "How seeds decide when to sprout, with simple experiments readers can repeat on a windowsill.",
    ],
    "cooking": [
        "Sixty weeknight recipes built around whatever the vegetable patch produces in a glut.",
        "A baker's guide to keeping a sourdough starter alive and baking a loaf every weekend.",
        "Jams, chutneys and pickles: how to preserve a summer harvest safely, with timings for each.",
        "Slow-cooked stews and soups for cold evenings, most of them made in a single pot.",
        "Fresh herbs from garden to plate, with a recipe for every herb in a kitchen window box.",
        "Simple noodle dishes from home cooks, with notes on stocking a small pantry.",
    ],
    "travel": [
        "A slow journey by coastal railway, stopping at harbour towns and their markets along the way.",
        "Walking between mountain villages, with routes, maps and where to find a bed for the night.",
        "A guide to the great public gardens worth crossing a country to see, season by season.",
        "Island hopping by ferry, with timetables, tips for travelling light and the best quiet beaches.",
        "Night markets of the world: what to eat, when to go and how to get there by public transport.",
        "Following a river from its source to the sea by bicycle, one riverside town at a time.",
    ],
}

PLANTS = ["alder", "aspen", "basil", "birch", "borage", "chamomile", "clover", "fennel", "foxglove", "hazel",
          "juniper", "lavender", "linden", "marigold", "mint", "poppy", "rosemary", "rowan", "sage", "sorrel",
          "thyme", "willow", "yarrow", "zinnia"]

INSTRUCTIONS = {
    "extract": ("Read the customer's message and return only a JSON object with the keys "
                '"item" (the product, singular), "quantity" (integer), "unit_price" (number) and "delivery_day" '
                "(string). No other text."),
    "arith": "Solve the problem. Reply with only the final answer as a whole number.",
    "classify": ("Which library shelf does this book belong on: mystery, science, cooking or travel? "
                 "Reply with one word."),
    "sort": "Sort these plant names alphabetically. Reply with only the sorted names, separated by commas.",
}


@dataclass(frozen=True)
class Task:
    id: str
    kind: str
    prompt: str
    expected: object
    meta: dict = field(default_factory=dict)


def _extract(rng: random.Random, i: int) -> Task:
    item, items, price, (lo, hi) = rng.choice(CATALOG)
    q, day = rng.randint(lo, hi), rng.choice(DAYS)
    tpl = ORDER_TEMPLATES[i % len(ORDER_TEMPLATES)]       # every phrasing appears, in a fixed rotation
    note = tpl.format(item=item, items=item if q == 1 else items, q=q, p=f"{price:.2f}", day=day)
    return Task(f"extract-{i:03d}", "extract", f"{INSTRUCTIONS['extract']}\n\nMessage: {note}",
                {"item": item, "quantity": q, "unit_price": price, "delivery_day": day})


def _arith(rng: random.Random, i: int) -> Task:
    text, answer = ARITH_TEMPLATES[i % len(ARITH_TEMPLATES)](rng)
    return Task(f"arith-{i:03d}", "arith", f"{INSTRUCTIONS['arith']}\n\n{text}", answer)


def _classify(rng: random.Random, i: int) -> Task:
    shelf = sorted(SHELVES)[i % len(SHELVES)]              # shelves in rotation, so each shelf is equally common
    blurbs = SHELVES[shelf]
    k = i // len(SHELVES)                                   # how many times this shelf came up before
    if k % len(blurbs) == 0:                                # a fresh, seeded order of its blurbs: no repeats until
        _ORDER[shelf] = rng.sample(blurbs, len(blurbs))     # every blurb on the shelf has been used once
    blurb = _ORDER[shelf][k % len(blurbs)]
    return Task(f"classify-{i:03d}", "classify", f"{INSTRUCTIONS['classify']}\n\nBlurb: {blurb}", shelf)


_ORDER: dict[str, list[str]] = {}


def _sort(rng: random.Random, i: int) -> Task:
    names = rng.sample(PLANTS, rng.randint(5, 8))
    return Task(f"sort-{i:03d}", "sort", f"{INSTRUCTIONS['sort']}\n\nPlants: {', '.join(names)}", sorted(names))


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
