"""Transient exact-ID receipts for avoiding duplicate cleanup event logs."""
from collections import OrderedDict
import time

TTL = 120
MAX_RECEIPTS = 2000


def _receipts(bot, now):
    records = getattr(bot, "_cleanup_receipts", None)
    if records is None:
        records = OrderedDict()
        bot._cleanup_receipts = records
    while records and next(iter(records.values())) <= now:
        records.popitem(last=False)
    return records


def mark(bot, guild_id, channel_id, message_ids, *, now=None):
    """Mark only messages immediately before an approved delete request."""
    now = time.monotonic() if now is None else now
    records = _receipts(bot, now)
    for message_id in message_ids:
        key = (guild_id, channel_id, message_id)
        records[key] = now + TTL
        records.move_to_end(key)
    while len(records) > MAX_RECEIPTS:
        records.popitem(last=False)


def clear(bot, guild_id, channel_id, message_ids):
    records = getattr(bot, "_cleanup_receipts", {})
    for message_id in message_ids:
        records.pop((guild_id, channel_id, message_id), None)


def consume(bot, guild_id, channel_id, message_id, *, now=None):
    now = time.monotonic() if now is None else now
    return _receipts(bot, now).pop((guild_id, channel_id, message_id), None) is not None
