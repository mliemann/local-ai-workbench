import json

import pytest

from workbench.backends import Mock, _right, _wrong
from workbench.scoring import score, score_arith, score_classify, score_extract, score_sort
from workbench.tasks import KINDS, generate, suite_fingerprint


def test_same_seed_same_suite():
    assert suite_fingerprint(generate(7)) == suite_fingerprint(generate(7))
    assert [t.prompt for t in generate(7)] == [t.prompt for t in generate(7)]


def test_different_seed_different_suite():
    assert suite_fingerprint(generate(7)) != suite_fingerprint(generate(8))


def test_fixed_seed_is_pinned():
    # If this changes, every published result for seed 7 is no longer comparable: bump the version and say so.
    assert suite_fingerprint(generate(7, 10)) == PINNED_SEED_7


def test_suite_shape():
    tasks = generate(3, per_kind=4)
    assert len(tasks) == 4 * len(KINDS)
    assert len({t.id for t in tasks}) == len(tasks)
    assert {t.kind for t in tasks} == set(KINDS)


def test_unknown_kind_rejected():
    with pytest.raises(ValueError):
        generate(1, 1, ("poetry",))


@pytest.mark.parametrize("task", generate(11, per_kind=5), ids=lambda t: t.id)
def test_right_answer_scores_one_and_wrong_scores_less(task):
    assert score(task, _right(task)) == 1.0
    assert score(task, _wrong(task)) < 1.0


def test_extract_partial_credit_and_wrapping():
    want = {"item": "trowel", "quantity": 3, "unit_price": 4.75, "delivery_day": "Friday"}
    assert score_extract('Sure!\n```json\n{"item":"Trowel","quantity":"3","unit_price":"$4.75",'
                         '"delivery_day":"friday"}\n```', want) == 1.0
    assert score_extract(json.dumps({**want, "quantity": 4}), want) == 0.75
    assert score_extract("no json here", want) == 0.0
    assert score_extract("[1, 2]", want) == 0.0


def test_arith_takes_last_number():
    assert score_arith("12 trays minus 5 is 1,200", 1200) == 1.0
    assert score_arith("The answer is 41.", 42) == 0.0
    assert score_arith("I don't know", 42) == 0.0


def test_classify_needs_exactly_one_shelf():
    assert score_classify("Mystery.", "mystery") == 1.0
    assert score_classify("mystery or travel", "mystery") == 0.0


def test_sort_ignores_case_and_spacing():
    assert score_sort("Alder,  birch, cedar.", ["alder", "birch", "cedar"]) == 1.0
    assert score_sort("birch, alder, cedar", ["alder", "birch", "cedar"]) == 0.0
    assert score_sort("", ["alder"]) == 0.0


def test_reasoning_block_is_ignored():
    task = next(t for t in generate(7) if t.kind == "arith")
    assert score(task, f"<think>maybe 3, maybe 99</think>{task.expected}") == 1.0


def test_mock_is_deterministic():
    tasks = generate(7, 3)
    a = [Mock().complete("mock-mid", t).text for t in tasks]
    b = [Mock().complete("mock-mid", t).text for t in tasks]
    assert a == b


PINNED_SEED_7 = "3e1637a08e30"


def test_suite_reads_naturally():
    tasks = generate(7, 24)
    blurbs = [t.prompt for t in tasks if t.kind == "classify"]
    assert len(blurbs) == len(set(blurbs))                     # no blurb repeats while unused ones remain
    shelves = [t.expected for t in tasks if t.kind == "classify"]
    assert {shelves.count(s) for s in set(shelves)} == {6}     # every shelf equally common
    assert all(t.expected > 0 for t in tasks if t.kind == "arith")
    for t in (t for t in tasks if t.kind == "extract"):
        q = t.expected["quantity"]
        assert (f" {q} x " in t.prompt) or (f" {q} " in t.prompt)


def test_plural_item_name_counts_as_the_item():
    want = {"item": "bag of compost", "quantity": 3, "unit_price": 6.5, "delivery_day": "Monday"}
    got = '{"item": "bags of compost", "quantity": 3, "unit_price": 6.50, "delivery_day": "Monday"}'
    assert score_extract(got, want) == 1.0


def test_product_name_without_its_unit_counts():
    want = {"item": "pair of pruning shears", "quantity": 1, "unit_price": 19.95, "delivery_day": "Tuesday"}
    for name in ("pruning shears", "pairs of pruning shears", "pair of pruning shears"):
        got = json.dumps({**want, "item": name})
        assert score_extract(got, want) == 1.0
    assert score_extract(json.dumps({**want, "item": "shears"}), want) == 0.75
