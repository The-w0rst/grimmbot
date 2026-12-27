"""Persisted, strictly scoped and consent-based equipment swaps."""
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
import json

import pytest

from src.campaign import CampaignStore
from src.campaign_progression import GEAR
from src.campaign_trade import (
    TTL, list_equipment_trades, offer_equipment_trade, resolve_equipment_trade,
)


def player(kind, *items):
    return {"class": kind, "inventory": dict.fromkeys(items, 1), "equipment": {},
            "charges": {}, "active": True, "paused": False}


def party():
    return {"players": {"101": player("Solo", "pulse_shield", "arc_baton"),
                        "102": player("Ghost", "ghost_key"),
                        "103": player("Tech", "coil_glove")},
            "encounter": None}


def offer(state, offered="pulse_shield", requested="ghost_key", recipient="102", now=100):
    note = offer_equipment_trade(state, "101", recipient, offered, requested, now=now)
    token = next(reversed(state["equipment_trades"]))
    assert token in note and "Nothing transferred" in note
    return token


def test_explicit_acceptance_and_charge_preserved_after_serialized_restart():
    state = party()
    state["players"]["101"]["charges"]["pulse_shield"] = 1
    saved = deepcopy(state["players"])
    token = offer(state)
    assert state["players"] == saved
    state = json.loads(json.dumps(state))
    assert token in list_equipment_trades(state, "101", now=101)
    assert "Incoming" in list_equipment_trades(state, "102", now=101)
    assert "1/3 charge" in list_equipment_trades(state, "102", now=101)
    assert token not in list_equipment_trades(state, "103", now=101)
    for actor in ("101", "103"):
        with pytest.raises(ValueError, match="unavailable"):
            resolve_equipment_trade(state, actor, token, "accept", now=101)
    assert state["players"] == saved
    result = resolve_equipment_trade(state, "102", token, "accept", now=101)
    assert "accepted" in result and "1/3 charge" in result
    first, second = state["players"]["101"], state["players"]["102"]
    assert first["inventory"] == {"arc_baton": 1, "ghost_key": 1}
    assert second["inventory"] == {"pulse_shield": 1}
    assert first["charges"] == {} and second["charges"] == {"pulse_shield": 1}
    after = deepcopy(state)
    with pytest.raises(ValueError, match="unavailable"):
        resolve_equipment_trade(state, "102", token, "accept", now=102)
    assert state == after


def test_expiry_cancel_decline_and_cross_campaign():
    state = party()
    token = offer(state)
    assert token not in list_equipment_trades(state, "102", now=100 + TTL)
    with pytest.raises(ValueError, match="expired"):
        resolve_equipment_trade(state, "102", token, "accept", now=100 + TTL)
    with pytest.raises(ValueError, match="unavailable"):
        resolve_equipment_trade(party(), "102", token, "accept", now=101)
    new_code = offer(state, now=100 + TTL)
    assert token not in state["equipment_trades"]
    with pytest.raises(ValueError, match="unavailable"):
        resolve_equipment_trade(state, "102", new_code, "cancel", now=101 + TTL)
    state["encounter"] = {"hp": 1}
    assert "cancelled" in resolve_equipment_trade(state, "101", new_code, "cancel", now=101 + TTL)
    state["encounter"] = None
    new_code = offer(state)
    state["players"]["102"]["paused"] = True
    assert "declined" in resolve_equipment_trade(state, "102", new_code, "decline", now=101)


@pytest.mark.parametrize("change,match", [
    (lambda state: state.update(encounter={"hp": 1}), "outside combat"),
    (lambda state: state["players"]["102"].update(paused=True), "unpaused"),
    (lambda state: state["players"]["102"].update(active=False), "active"),
    (lambda state: state["players"]["101"]["equipment"].update(armor="pulse_shield"), "Unequip"),
    (lambda state: state["players"]["102"]["inventory"].update(pulse_shield=1), "already own"),
    (lambda state: state["players"]["101"]["inventory"].update(pulse_shield=2), "exactly one"),
])
def test_validation_at_offer_and_accept(change, match):
    state = party()
    token = offer(state)
    change(state)
    original = deepcopy(state)
    with pytest.raises(ValueError, match=match):
        resolve_equipment_trade(state, "102", token, "accept", now=101)
    assert state == original
    with pytest.raises(ValueError, match=match):
        offer(state)
    assert state == original


def test_charges_changed_since_offer_fail_closed():
    state = party()
    assert state["players"]["101"]["charges"] == {}
    token = offer(state)  # Legacy missing charge entry means full charge.
    state["players"]["101"]["charges"]["pulse_shield"] = 0
    before = deepcopy(state)
    with pytest.raises(ValueError, match="charge changed"):
        resolve_equipment_trade(state, "102", token, "accept", now=101)
    assert state == before
    resolve_equipment_trade(state, "101", token, "cancel", now=101)
    token = offer(state, now=102)
    resolve_equipment_trade(state, "102", token, "accept", now=103)
    assert state["players"]["102"]["charges"]["pulse_shield"] == 0


def test_bonded_and_class_restrictions(monkeypatch):
    # Runtime progression will gain these fields in the integration branch. Use
    # a compatible frozen-like stand-in here to test the future data contract.
    from types import SimpleNamespace
    state = party()
    old = GEAR["pulse_shield"]
    fields = vars(old).copy()
    fields.update(bonded=True, allowed_class=None)
    monkeypatch.setitem(GEAR, "pulse_shield", SimpleNamespace(**fields))
    with pytest.raises(ValueError, match="Bonded"):
        offer(state)
    fields.update(bonded=False, allowed_class="Solo")
    monkeypatch.setitem(GEAR, "pulse_shield", SimpleNamespace(**fields))
    with pytest.raises(ValueError, match="Solo"):
        offer(state)
    fields["allowed_class"] = "Ghost"
    monkeypatch.setitem(GEAR, "pulse_shield", SimpleNamespace(**fields))
    token = offer(state)
    resolve_equipment_trade(state, "102", token, "accept", now=101)
    assert state["players"]["102"]["inventory"]["pulse_shield"] == 1


def test_no_self_trade_consumables_duplicate_offer_or_unknown_member():
    state = party()
    with pytest.raises(ValueError, match="another"):
        offer_equipment_trade(state, "101", "101", "pulse_shield", "arc_baton", now=100)
    with pytest.raises(ValueError, match="campaign equipment"):
        offer(state, "medkit")
    with pytest.raises(ValueError, match="active"):
        offer(state, recipient="900")
    offer(state)
    with pytest.raises(ValueError, match="already offered"):
        offer(state, requested="coil_glove", recipient="103")


def test_sqlite_transaction_serializes_repeated_accept_and_preserves_scope(tmp_path):
    # Exercise the production store's write transaction without modifying its
    # dispatch; the integration branch owns wiring these same helpers.
    class TradeStore(CampaignStore):
        def _action(self, state, user, action, *args):
            if action == "test_offer":
                return offer_equipment_trade(state, user, *args, now=100)
            if action == "test_accept":
                return resolve_equipment_trade(state, user, *args, now=101)
            return super()._action(state, user, action, *args)

    store = TradeStore(tmp_path / "campaign.sqlite3")
    for guild in (1, 2):
        store.apply(guild, 20, 101, "create", "solo", "")
        store.apply(guild, 20, 102, "create", "ghost", "")
        with store._connect() as conn:
            state = store.load(guild, 20)
            state["players"]["101"]["inventory"]["pulse_shield"] = 1
            state["players"]["102"]["inventory"]["ghost_key"] = 1
            state["players"]["101"]["charges"]["pulse_shield"] = 2
            store._save(conn, guild, 20, state)
    _, state = store.apply(1, 20, 101, "test_offer", 102, "pulse_shield", "ghost_key")
    token = next(iter(state["equipment_trades"]))

    def accept(_):
        try:
            result, _ = TradeStore(store.path).apply(1, 20, 102, "test_accept", token, "accept")
            return result
        except ValueError:
            return "unavailable"

    with ThreadPoolExecutor(max_workers=2) as executor:
        results = list(executor.map(accept, range(2)))
    assert sum("accepted" in result for result in results) == 1
    assert sum(result == "unavailable" for result in results) == 1
    with pytest.raises(ValueError, match="unavailable"):
        store.apply(2, 20, 102, "test_accept", token, "accept")
    first, second = store.load(1, 20), store.load(2, 20)
    assert first["players"]["102"]["charges"]["pulse_shield"] == 2
    assert second["players"]["101"]["charges"]["pulse_shield"] == 2
    assert not first["equipment_trades"] and "equipment_trades" not in second
