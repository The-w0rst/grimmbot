"""One-for-one, consent-based campaign equipment exchanges.

The caller must invoke mutations under CampaignStore.apply's existing SQLite
write transaction. State is scoped to one guild/channel, and these helpers never
receive global inventory data. Trade codes are single-use and expire in 24 hours.
"""
import secrets
import time

from src.campaign_progression import GEAR, charge_remaining

TTL = 24 * 60 * 60
MAX_OPEN = 24
MAX_OUTGOING = 3


def _clock(now):
    return time.time() if now is None else float(now)


def _records(state):
    # Read-only access does not upgrade or mutate an old save.
    return state.get("equipment_trades", {})


def _parties(state, sender, recipient):
    if sender == recipient:
        raise ValueError("Choose another campaign member to trade with.")
    if state.get("encounter"):
        raise ValueError("Equipment trades can only be made or accepted outside combat.")
    players = state.get("players", {})
    first, second = players.get(sender), players.get(recipient)
    if not first or not second or not first.get("active") or not second.get("active"):
        raise ValueError("Both players must be active in this campaign.")
    if first.get("paused") or second.get("paused"):
        raise ValueError("Both players must be unpaused to trade equipment.")
    return first, second


def _item_for(source, target, item):
    gear = GEAR.get(item)
    if gear is None:
        raise ValueError("Trades can exchange campaign equipment only, not consumables or collectibles.")
    if getattr(gear, "bonded", False):
        raise ValueError("Bonded equipment cannot be traded.")
    if source.get("inventory", {}).get(item, 0) != 1:
        raise ValueError("The current owner must have exactly one copy of the equipment.")
    if item in source.get("equipment", {}).values():
        raise ValueError("Unequip both items before making or accepting a trade.")
    if target.get("inventory", {}).get(item, 0):
        raise ValueError("A recipient cannot already own the equipment they would receive.")
    allowed = getattr(gear, "allowed_class", None)
    if allowed and target.get("class", "").casefold() != allowed.casefold():
        raise ValueError(f"{gear.label} can only be received by the {allowed.title()} class.")
    return charge_remaining(source, item) if gear.capacity else None


def _validate(state, sender, recipient, offered, requested):
    if offered == requested:
        raise ValueError("Exchange two different equipment items.")
    first, second = _parties(state, sender, recipient)
    return (first, second, _item_for(first, second, offered), _item_for(second, first, requested))


def _label(item, charge):
    gear = GEAR[item]
    return gear.label + (f" ({charge}/{gear.capacity} charge)" if charge is not None else "")


def offer_equipment_trade(state, sender, recipient, offered, requested, now=None):
    """Create a pending offer, returning a human-readable acceptance code.

    No equipment is transferred or locked. Current charge levels are recorded so
    acceptance cannot silently exchange gear on different terms.
    """
    sender, recipient = str(sender), str(recipient)
    offered, requested = str(offered).casefold(), str(requested).casefold()
    _, _, offered_charge, requested_charge = _validate(state, sender, recipient, offered, requested)
    now = _clock(now)
    pending = {code: record for code, record in _records(state).items() if record["expires"] > now}
    outgoing = [record for record in pending.values() if record["sender"] == sender]
    if len(pending) >= MAX_OPEN or len(outgoing) >= MAX_OUTGOING:
        raise ValueError("Too many pending equipment trades; cancel one or wait for expiry.")
    if any(record["offered"] == offered for record in outgoing):
        raise ValueError("You already offered that item in a pending trade.")
    code = secrets.token_hex(8)
    while code in pending:
        code = secrets.token_hex(8)
    pending[code] = {"sender": sender, "recipient": recipient, "offered": offered, "requested": requested,
                     "offered_charge": offered_charge, "requested_charge": requested_charge, "expires": now + TTL}
    state["equipment_trades"] = pending
    return (f"Equipment trade offered: {_label(offered, offered_charge)} for {_label(requested, requested_charge)}. "
            f"Only the recipient may accept code {code}. Expires in 24 hours. Nothing transferred yet.")


def _move(source, target, item, charge):
    del source["inventory"][item]
    source.setdefault("charges", {}).pop(item, None)
    target["inventory"][item] = 1
    target.setdefault("charges", {}).pop(item, None)
    if charge is not None:
        target["charges"][item] = charge


def resolve_equipment_trade(state, actor, token, action, now=None):
    """Accept, decline or cancel by the authorized participant.

    A returned success has mutated only this state. The caller must commit it in
    one transaction. Invalid/stale/replayed offers raise ValueError without
    transferring either item. Cancel/decline remain available during combat or
    after pausing/leaving so a participant can always revoke an outstanding offer.
    """
    actor, token, action = str(actor), str(token).casefold(), str(action).casefold()
    record = _records(state).get(token)
    if action not in {"accept", "decline", "cancel"}:
        raise ValueError("Choose accept, decline, or cancel.")
    if not record or actor != record["sender" if action == "cancel" else "recipient"]:
        raise ValueError("That trade code is unavailable for this action.")
    if record["expires"] <= _clock(now):
        raise ValueError("That equipment trade expired. Ask for a new offer.")
    if action == "accept":
        first, second, offered_charge, requested_charge = _validate(
            state, record["sender"], record["recipient"], record["offered"], record["requested"]
        )
        if (offered_charge, requested_charge) != (record["offered_charge"], record["requested_charge"]):
            raise ValueError("Equipment charge changed since this offer. Cancel it and create a new offer.")
        # Validate both sides before any mutation, then apply within the caller's transaction.
        offered_label = _label(record["offered"], offered_charge)
        requested_label = _label(record["requested"], requested_charge)
        _move(first, second, record["offered"], offered_charge)
        _move(second, first, record["requested"], requested_charge)
        result = f"Equipment trade accepted: {offered_label} exchanged for {requested_label}."
    else:
        result = "Equipment trade declined; nothing transferred." if action == "decline" else (
            "Equipment trade cancelled; nothing transferred."
        )
    del state["equipment_trades"][token]
    return result


def list_equipment_trades(state, actor, now=None):
    """Read-only view of current incoming/outgoing offers for this member only."""
    actor, now = str(actor), _clock(now)
    lines = []
    for code, record in _records(state).items():
        if record["expires"] <= now or actor not in {record["sender"], record["recipient"]}:
            continue
        direction = "Outgoing" if actor == record["sender"] else "Incoming"
        other = record["recipient"] if direction == "Outgoing" else record["sender"]
        lines.append(f"{direction} with <@{other}>: {_label(record['offered'], record['offered_charge'])} for "
                     f"{_label(record['requested'], record['requested_charge'])}; code {code}; "
                     f"expires <t:{int(record['expires'])}:R>.")
    return "\n".join(lines) or "No pending equipment trades for you in this campaign."
