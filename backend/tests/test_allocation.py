import pytest

from backend.services.allocation import proportional_shares

PEOPLE = ["priya", "you", "bobby"]


def test_discount_on_named_expenses():
    portions = [(50000, ["you"]), (70000, ["bobby"]), (80000, ["priya"])]
    assert proportional_shares(170000, PEOPLE, portions, total_units=200000) == {
        "you": 42500,
        "bobby": 59500,
        "priya": 68000,
    }


def test_percentage_rounds_largest_remainder_first():
    portions = [(5000, ["you"]), (3000, ["bobby"]), (2000, ["priya"])]
    assert proportional_shares(103, PEOPLE, portions, total_units=10000) == {
        "you": 51,
        "bobby": 31,
        "priya": 21,
    }


def test_shared_items_round_only_after_combining_lines():
    portions = [(1, PEOPLE), (1, PEOPLE), (1, ["priya"])]
    assert proportional_shares(3, PEOPLE, portions, total_units=3) == {
        "you": 1,
        "bobby": 1,
        "priya": 1,
    }


def test_remainder_is_explicit_and_excludes_assigned_people():
    portions = [(40, ["priya"])]
    with pytest.raises(ValueError):
        proportional_shares(99, PEOPLE, portions, total_units=100)
    assert proportional_shares(
        99, PEOPLE, portions, total_units=100, split_remaining=True
    ) == {"you": 30, "bobby": 30, "priya": 39}


@pytest.mark.parametrize("net", [0, 1, 2, 100, 2147483647])
def test_exact_total_and_room_order_ties(net):
    shares = proportional_shares(net, PEOPLE, [(100, PEOPLE)], total_units=100)
    assert sum(shares.values()) == net
    assert shares["you"] >= shares["bobby"] >= shares["priya"]


@pytest.mark.parametrize(
    "portions",
    [
        [(100, [])],
        [(100, ["arjun"])],
        [(100, PEOPLE + ["you"])],
        [(100, ["you"])],
        [(99, PEOPLE)],
        [(101, PEOPLE)],
        [(-1, PEOPLE), (101, PEOPLE)],
        [(100.0, PEOPLE)],
    ],
)
def test_rejects_invalid_or_incomplete_assignments(portions):
    with pytest.raises(ValueError):
        proportional_shares(80, PEOPLE, portions, total_units=100)
