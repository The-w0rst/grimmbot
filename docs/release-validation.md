# Safe release validation checklist

Automated tests are not a promise that a live server has the right permissions,
intent grants, voice dependencies, or member cache. These checks separate the
offline release gate from an operator-authorized Discord smoke test.

## Offline release gate (no credentials or Discord login)

From the checkout's verified virtual environment:

```powershell
python -m pip install -r requirements.txt -r requirements/extra-dev.txt
python -m pip check
python install.py --repair --skip-deps --no-color
python install.py --preview --no-color
python install.py --storage
python tools/generate_command_reference.py --check
python -m flake8
python -m pytest
```

CI verifies Linux Python 3.10/3.11 and Windows x64 Python 3.11, including
actual isolated startup hooks for all four profiles with fake credentials and
network blocked. Regression tests cover permissions, exact cleanup previews,
SQLite migration and persistence, recovery of an interrupted local restore,
voice package imports and safe local decoding, supervised process shutdown,
and stale/cross-member control rejection. Bundled visual assets are verified by
SHA-256 and tested for static PNG validity, Discord upload sizing, permissions,
boost tiers, stale preview rejection and local override behavior. Real Discord authentication,
Gateway intent grants, delivery and encrypted voice must still be confirmed
in a permitted test server.

## Visible Windows rollout (only when ready)

1. Stop Goon and any independently running character with Ctrl+C; wait for
   the owned processes to exit. Keep the terminal visible. Never start two
   squad supervisors.
2. Review the incoming GitHub commit and CI. Use the existing updater from the
   project drive; run `python install.py --repair` explicitly on the new
   checkout when upgrading from an earlier installer. Once on v2.4,
   `--update-preview` reviews incoming changes and `--backup-before-update`
   can replace the verified local recovery bundle when running an update.
3. Review `python install.py --doctor` and `--storage`. Optional
   `--doctor --online` performs read-only Discord token and intent checks
   without displaying credentials. Do not enable AI or new intents merely for
   testing.
4. Start Goon once in your existing visible terminal. Check the startup logs
   and `~health` / `~intents` / `~permissions` in private Bot Logs. Compare
   installed command lists with `!help`, `*help`, `?help`, and `~help`.
5. In Bot Playground, check quick persona interactions, `!trivia categories`,
   one curated trivia round, a consenting member's bond scene menu, and the
   squad's event/help menus. Existing consent, gifts and badges must remain.
6. In Neon Goon City, inspect `?cyberstatus`, `?cyberquest`,
   `?cybertactics`, `?cyberevent catalog` and the pinned welcome. A player
   can open **My inventory** privately. Check typed and eligible menu actions
   in an agreed test turn; do not start over or delete a save just to test it.
   Owner cheat commands and private story actions go only in the appropriate DMs.
7. In private Bot Logs, check the read-only `~serverwarnings` summary, no
   moderation actions against friends, and an existing-server layout preview.
   Confirm any changes separately. Run the optional visual setup preview,
   check actual expression names and permission/boost limits, and apply only
   approved changes. Keep custom local artwork if desired.
8. If authorized local audio is available and the operator joins a test voice
   channel, test Bloom's encrypted voice connection and a short local track.
   Check that DJ Like/Dislike, Skip and Stop respect same-room and Manage
   Server checks. Do not stream external audio or record voice. Exit or stop
   cleanly and verify no duplicate processes.
9. Use backup preview and storage status to check recovery readiness. Never
   restore actual runtime files just to verify a test; exercise restore in
   a disposable offline fixture instead. Cleanup/reset always requires the
   owner's separate exact preview and confirmation. For an approved test-server
   hard reset after playtesting, use `~cleanupserver preview hard-reset`: verify
   New Here is protected, Hall/Playground/Bot Logs and regular chat are eligible,
   then apply the exact owner-confirmed code. Check elapsed seconds, deleted
   counts, remaining history and the sole fresh report in Bot Logs (unrelated
   new or protected posts remain). Test over 250 Bot Logs messages to verify
   one confirmed hard reset completes every internal batch. Incomplete previews
   must issue no code.

See [local recovery](recovery.md), [shutdown](shutdown.md),
[intent diagnostics](intent-diagnostics.md), [music setup](music_setup.md)
and the [actual command catalog](../command.txt).
