import copy
import itertools
import random

import pytest

from merge import InvalidOp, apply_op, validate_op, visible


def op(id, clock, author, fields=None, deleted=None):
    o = {"id": id, "clock": clock, "author": author, "fields": fields or {}}
    if deleted is not None:
        o["deleted"] = deleted
    return o


def run(ops):
    s = {}
    for o in ops:
        apply_op(s, validate_op(o))
    return s


def test_later_clock_wins():
    s = run([op("a", 1, "u1", {"x": 10}), op("a", 2, "u2", {"x": 20})])
    assert visible(s)["a"]["x"] == 20


def test_older_op_arriving_late_is_ignored():
    s = run([op("a", 5, "u1", {"x": 50}), op("a", 2, "u2", {"x": 20})])
    assert visible(s)["a"]["x"] == 50


def test_tie_broken_by_author_id():
    s1 = run([op("a", 3, "alice", {"x": 1}), op("a", 3, "bob", {"x": 2})])
    s2 = run([op("a", 3, "bob", {"x": 2}), op("a", 3, "alice", {"x": 1})])
    assert s1 == s2
    assert visible(s1)["a"]["x"] == 2


def test_concurrent_edits_to_different_fields_both_survive():
    s = run([op("a", 1, "u1", {"x": 5}), op("a", 1, "u2", {"color": "#fff"})])
    assert visible(s)["a"] == {"x": 5, "color": "#fff"}


def test_apply_is_idempotent():
    o = validate_op(op("a", 1, "u1", {"x": 5}))
    s = {}
    assert apply_op(s, o) is True
    assert apply_op(s, o) is False


def test_delete_hides_and_later_edit_can_revive_by_undelete():
    s = run([op("a", 1, "u1", {"x": 1}), op("a", 2, "u1", deleted=True)])
    assert "a" not in visible(s)
    apply_op(s, validate_op(op("a", 3, "u2", deleted=False)))
    assert "a" in visible(s)


def test_delete_older_than_edit_does_not_hide():
    s = run([op("a", 5, "u1", {"x": 1}), op("a", 2, "u2", deleted=True)])
    assert "a" in visible(s)


def random_ops(rng, n):
    ids = ["a", "b", "c"]
    authors = ["u1", "u2", "u3"]
    ops = []
    for _ in range(n):
        fields = {k: rng.randint(0, 100) for k in rng.sample(["x", "y", "w", "h"], rng.randint(0, 3))}
        deleted = rng.choice([None, None, True, False])
        ops.append(op(rng.choice(ids), rng.randint(0, 12), rng.choice(authors), fields, deleted))
    return ops


@pytest.mark.parametrize("seed", range(40))
def test_replicas_converge_for_any_delivery_order(seed):
    rng = random.Random(seed)
    ops = random_ops(rng, 30)
    reference = run(ops)
    for _ in range(5):
        shuffled = ops[:]
        rng.shuffle(shuffled)
        # also deliver some ops twice (network retries)
        shuffled += rng.sample(ops, 5)
        assert run(shuffled) == reference


def test_merge_of_two_replica_histories_equals_single_history():
    rng = random.Random(7)
    ops = random_ops(rng, 40)
    left, right = ops[:20], ops[20:]
    a, b = run(left), run(right)
    # replica A receives B's ops, replica B receives A's ops
    for o in right:
        apply_op(a, validate_op(copy.deepcopy(o)))
    for o in left:
        apply_op(b, validate_op(copy.deepcopy(o)))
    assert a == b == run(ops)


@pytest.mark.parametrize("bad", [
    None, [], {"id": "", "clock": 1, "author": "u"},
    {"id": "a", "clock": -1, "author": "u"},
    {"id": "a", "clock": True, "author": "u"},
    {"id": "a", "clock": 1, "author": "u", "fields": {"evil": 1}},
    {"id": "a", "clock": 1, "author": "u", "fields": {"x": "NaN"}},
    {"id": "a", "clock": 1, "author": "u", "fields": {"x": 10**9}},
    {"id": "a", "clock": 1, "author": "u", "fields": {"kind": "script"}},
    {"id": "a", "clock": 1, "author": "u", "fields": {"text": "x" * 501}},
    {"id": "a", "clock": 1, "author": "u", "fields": {"points": [[1]]}},
    {"id": "a", "clock": 1, "author": "u", "fields": {"points": [[0, 0]] * 2001}},
    {"id": "a", "clock": 1, "author": "u", "deleted": "yes"},
])
def test_invalid_ops_rejected(bad):
    with pytest.raises(InvalidOp):
        validate_op(bad)
