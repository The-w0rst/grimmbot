#!/usr/bin/env python3
"""Independent, opt-in OpenAI organization usage watchdog.

Run in a separate process. Never store its Admin API key in bot setup.env.
Only reads the official OpenAI usage/cost endpoints and optionally DMs the
explicitly configured Discord account owner.
"""
from __future__ import annotations

import argparse
from decimal import Decimal
from getpass import getpass, GetPassWarning
import hashlib
import json
import os
from pathlib import Path
import statistics
import tempfile
import time
import warnings

import requests

ROOT = Path(__file__).resolve().parent
STATE = ROOT / "config" / "account_monitor_state.json"
API = "https://api.openai.com/v1/organization"
DISCORD = "https://discord.com/api/v10"


def http_session():
    session = requests.Session()
    session.trust_env = False
    return session


def checked_json(response):
    if not 200 <= response.status_code < 300:
        raise RuntimeError(f"API returned HTTP {response.status_code}")
    return response.json()


def fetch_buckets(session, key, endpoint, start, end, width, groups=()):
    params = [
        ("start_time", int(start)), ("end_time", int(end)),
        ("bucket_width", width), ("limit", 168 if width == "1h" else 30),
    ] + [("group_by", group) for group in groups]
    buckets = []
    seen = set()
    cursor = None
    for _ in range(20):
        query = params + ([("page", cursor)] if cursor else [])
        response = session.get(
            API + endpoint, params=query, headers={"Authorization": f"Bearer {key}"},
            timeout=20, allow_redirects=False,
        )
        page = checked_json(response)
        buckets.extend(page.get("data", []))
        if not page.get("has_more"):
            return buckets
        cursor = page.get("next_page")
        if not cursor or cursor in seen:
            raise RuntimeError("Usage pagination was incomplete")
        seen.add(cursor)
    raise RuntimeError("Too many usage pages; no partial data will be reported")


def usage_total(bucket):
    return sum(int(row.get("input_tokens") or 0) + int(row.get("output_tokens") or 0)
               for row in bucket.get("results", []))


def cost_total(bucket):
    return sum((Decimal(str(row["amount"]["value"])) for row in bucket.get("results", [])
                if row.get("amount", {}).get("currency", "").lower() == "usd"), Decimal(0))


def anomalies(usage, costs, now, hourly_floor=10000, daily_usd=Decimal("5"), ratio=3):
    """Compare hourly text-token reports and all reported USD organization costs."""
    alerts = []
    hourly = int(now // 3600) * 3600
    today = int(now // 86400) * 86400
    usage_by_hour = {int(bucket["start_time"]): bucket for bucket in usage}
    costs_by_day = {int(bucket["start_time"]): bucket for bucket in costs}
    for hour in (hourly - 3600, hourly):
        if hour not in usage_by_hour:
            continue
        bucket = usage_by_hour[hour]
        count = usage_total(bucket)
        history = [usage_total(usage_by_hour[hour - i * 86400]) for i in range(1, 8)
                   if hour - i * 86400 in usage_by_hour]
        threshold = max(hourly_floor, ratio * statistics.median(history)) if len(history) >= 3 else hourly_floor
        if count >= threshold:
            grouped = sorted(bucket.get("results", []),
                             key=lambda row: int(row.get("input_tokens") or 0) + int(row.get("output_tokens") or 0),
                             reverse=True)
            top = grouped[0] if grouped else {}
            details = f"Highest reported group: project {top.get('project_id') or 'unknown'}, API key ID {top.get('api_key_id') or 'unknown'}."
            alerts.append((f"tokens-{hour}", f"Organization text usage: {count:,} tokens in an hourly bucket. {details}"))
    if today in costs_by_day:
        amount = cost_total(costs_by_day[today])
        previous = [cost_total(costs_by_day[today - i * 86400]) for i in range(1, 8)
                    if today - i * 86400 in costs_by_day]
        threshold = max(daily_usd, ratio * statistics.median(previous)) if len(previous) >= 3 else daily_usd
        if amount >= threshold:
            alerts.append((f"cost-{today}", f"Organization reported cost today (UTC): ${amount:.2f}, above the alert threshold."))
    return alerts


def read_seen():
    if not STATE.exists():
        return []
    return json.loads(STATE.read_text()).get("attempted", [])


def claim_alert(alert_id):
    """Persist before sending so an uncertain DM is not sent repeatedly."""
    seen = read_seen()
    if alert_id in seen:
        return False
    STATE.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode="w", dir=STATE.parent, delete=False) as f:
        json.dump({"attempted": (seen + [alert_id])[-500:]}, f)
        tmp = Path(f.name)
    os.replace(tmp, STATE)
    return True


def dm_owner(session, token, owner_id, message, alert_id):
    headers = {"Authorization": f"Bot {token}"}
    channel = checked_json(session.post(
        DISCORD + "/users/@me/channels", headers=headers,
        json={"recipient_id": owner_id}, timeout=15, allow_redirects=False,
    ))
    checked_json(session.post(
        DISCORD + f"/channels/{channel['id']}/messages", headers=headers,
        json={
            "content": "Goon Squad account watchdog: " + message
            + "\nUnusual reported usage is not proof of key theft. Review your OpenAI usage dashboard and rotate any compromised key.",
            "allowed_mentions": {"parse": []},
            "nonce": hashlib.sha256(alert_id.encode()).hexdigest()[:24],
            "enforce_nonce": True,
        },
        timeout=15, allow_redirects=False,
    ))


def check(session, key, hourly_floor, daily_usd, now=None):
    now = time.time() if now is None else now
    hour = int(now // 3600) * 3600
    day = int(now // 86400) * 86400
    usage = fetch_buckets(session, key, "/usage/completions", hour - 8 * 86400, int(now), "1h", ("project_id", "api_key_id"))
    costs = fetch_buckets(session, key, "/costs", day - 8 * 86400, int(now), "1d")
    return anomalies(usage, costs, now, hourly_floor, daily_usd)


def secret_prompt(label):
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", GetPassWarning)
            return getpass(label)
    except GetPassWarning:
        raise SystemExit("Secure hidden input is unavailable. Run in an interactive terminal.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--watch", action="store_true", help="Check every 15 minutes or more, until stopped.")
    parser.add_argument("--dry-run", action="store_true", help="Read reports, print findings, never send DMs.")
    parser.add_argument("--interval", type=int, default=900)
    parser.add_argument("--hourly-tokens", type=int, default=int(os.getenv("MONITOR_HOURLY_TOKENS", "10000")))
    parser.add_argument("--daily-usd", type=Decimal, default=Decimal(os.getenv("MONITOR_DAILY_USD", "5")))
    parser.add_argument("--pause-on-alert", action="store_true", help="Optionally pause new local AI calls on an anomaly.")
    args = parser.parse_args()
    if args.interval < 900 or args.hourly_tokens <= 0 or not args.daily_usd.is_finite() or args.daily_usd <= 0:
        parser.error("Use positive thresholds and an interval of at least 900 seconds.")
    key = os.getenv("OPENAI_MONITOR_ADMIN_KEY") or secret_prompt("OpenAI organization Admin key (not saved): ")
    if not key:
        parser.error("An organization Admin key is needed for API usage reporting.")
    owner = ""
    token = ""
    if not args.dry_run:
        owner = os.getenv("DISCORD_MONITOR_OWNER_ID") or input("Account owner's Discord user ID: ").strip()
        token = os.getenv("DISCORD_MONITOR_TOKEN") or secret_prompt("Discord alert bot token (not saved): ")
        if not owner.isdigit() or not token:
            parser.error("A valid recipient ID and Discord token are required for private alerts.")
    print("Watchdog reads OpenAI Platform organization reports, not ChatGPT subscription usage.")
    print("Reporting can lag. It detects anomalies, not proven key theft.")
    with http_session() as session:
        while True:
            try:
                alerts = check(session, key, args.hourly_tokens, args.daily_usd)
                if not alerts:
                    print("Usage check complete: no threshold exceeded.")
                for alert_id, message in alerts:
                    print(message)
                    if args.dry_run:
                        continue
                    if args.pause_on_alert:
                        from src.ai_budget import set_paused
                        set_paused(True)
                    if claim_alert(alert_id):
                        dm_owner(session, token, owner, message, alert_id)
            except (requests.RequestException, RuntimeError, OSError, ValueError, KeyError) as exc:
                # Never log request headers, response bodies, prompts, or keys.
                print(f"Account usage check or delivery failed ({type(exc).__name__}). Check access and connectivity.")
            if not args.watch:
                break
            time.sleep(args.interval)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\nAccount watchdog stopped.")
