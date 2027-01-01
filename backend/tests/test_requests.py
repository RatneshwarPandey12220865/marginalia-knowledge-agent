from datetime import date, timedelta

import pytest

from app import requests
from app.library import add_document
from app.models import Trip
from app.reimbursement import SOURCES, find_sources
from app.requests import NotPossible


@pytest.fixture
def mumbai(db, user):
    return requests.prepare_reimbursement(db, user("meera"), "T-1067")


def test_amounts_follow_the_policy(mumbai):
    cuts = {
        line["description"]: (line["refunded"], line["reason"])
        for line in mumbai.details["lines"]
        if line["reason"]
    }
    assert cuts == {
        "Hotel Seaview, three nights": (22_500, "Limit of INR 7,500 per night in a class A city"),
        # Lunch for 640 on the same day leaves 860 of the 1,500.
        "Dinner": (860, "Limit of INR 1,500 per day for meals"),
        "Two beers at dinner": (0, "Alcohol is not refunded"),
        "Taxi to the customer and back": (0, "Needs a receipt above INR 500"),
    }
    assert mumbai.details["paid"] == 32_090
    assert mumbai.amount == 27_510
    # Small expenses are fine without a receipt.
    assert mumbai.details["lines"][0]["refunded"] == 320


def test_every_rule_is_still_in_the_policy(db):
    assert set(find_sources(db)) == set(SOURCES)


def test_a_changed_policy_sends_the_request_to_finance(db, user):
    text = b"# Travel and expense policy\n\n## Hotels\n\nWe now refund INR 9,000 per night."
    add_document(db, text, "travel.md", ["everyone"], "Sunita Kapoor", "travel-policy")
    request = requests.prepare_reimbursement(db, user("meera"), "T-1067")
    requests.submit(request)
    assert [(a.user_id, a.group) for a in request.approvals] == [
        ("arjun", None),
        (None, "finance"),
    ]
    assert "policy has changed" in request.approvals[1].reason


def test_small_request_needs_the_manager_only(mumbai, user):
    requests.submit(mumbai)
    assert mumbai.status == "waiting"
    assert not requests.may_decide(user("meera"), mumbai)
    assert not requests.may_decide(user("lin"), mumbai)
    requests.decide(mumbai, user("arjun"), approve=True, note=None)
    assert mumbai.status == "approved"
    with pytest.raises(NotPossible):
        requests.decide(mumbai, user("arjun"), approve=False, note="Changed my mind")


def test_large_request_needs_the_manager_and_then_finance(db, user):
    request = requests.prepare_reimbursement(db, user("arjun"), "T-1070")
    assert request.amount > 50_000
    requests.submit(request)
    with pytest.raises(NotPossible):  # it is the manager's turn
        requests.decide(request, user("lin"), approve=True, note=None)
    requests.decide(request, user("ines"), approve=True, note=None)
    assert request.status == "waiting"
    requests.decide(request, user("lin"), approve=True, note=None)
    assert request.status == "approved"


def test_declining_needs_a_reason_and_frees_the_trip(db, user, mumbai):
    requests.submit(mumbai)
    with pytest.raises(NotPossible):
        requests.decide(mumbai, user("arjun"), approve=False, note=None)
    requests.decide(mumbai, user("arjun"), approve=False, note="The taxi receipt is missing")
    assert mumbai.status == "declined"
    assert requests.prepare_reimbursement(db, user("meera"), "T-1067") is not mumbai


def test_a_trip_cannot_be_paid_twice(db, user, mumbai):
    assert requests.prepare_reimbursement(db, user("meera"), "T-1067") is mumbai  # still a draft
    requests.submit(mumbai)
    with pytest.raises(NotPossible, match="already waiting"):
        requests.prepare_reimbursement(db, user("meera"), "T-1067")


def test_late_request_asks_the_manager_for_a_confirmation(db, user):
    request = requests.prepare_reimbursement(db, user("meera"), "T-1041")
    requests.submit(request)
    assert request.approvals[0].reason == "Has to confirm why this is 41 days late"


def test_other_peoples_and_unfinished_trips_are_refused(db, user):
    with pytest.raises(NotPossible):
        requests.prepare_reimbursement(db, user("meera"), "T-1070")
    today = date.today()
    db.add(
        Trip(id="T-2", user_id="meera", city="Pune", purpose="visit", starts_on=today,
             ends_on=today + timedelta(days=2))
    )  # fmt: skip
    db.commit()
    with pytest.raises(NotPossible, match="not ended"):
        requests.prepare_reimbursement(db, user("meera"), "T-2")


def test_tickets(db, user):
    plain = requests.prepare_ticket(db, user("meera"), "it", "Slow laptop", "It takes minutes")
    requests.submit(plain)
    assert (plain.status, plain.approvals) == ("open", [])

    access = requests.prepare_ticket(db, user("meera"), "access", "Drawings", "For a repair")
    requests.submit(access)
    assert [(a.user_id, a.group) for a in access.approvals] == [("arjun", None), (None, "it")]
    requests.decide(access, user("arjun"), approve=True, note=None)
    requests.decide(access, user("tomas"), approve=True, note="Until March")
    assert access.status == "open"

    with pytest.raises(NotPossible):
        requests.prepare_ticket(db, user("meera"), "payroll", "More money", "Please")


def test_the_person_at_the_top_is_checked_by_finance(db, user):
    request = requests.prepare_ticket(db, user("ines"), "access", "Payroll", "Yearly review")
    requests.submit(request)
    assert [a.group for a in request.approvals] == ["finance", "it"]


def test_withdraw(mumbai):
    requests.submit(mumbai)
    requests.withdraw(mumbai)
    assert mumbai.status == "withdrawn"
    with pytest.raises(NotPossible):
        requests.withdraw(mumbai)
