# Local save and storage policy

The managed server has one active Neon Goon City campaign channel. Each
configured campaign channel has one active save and at most one **full
rolling recovery snapshot**. Existing independently saved legacy channels
remain isolated; no active campaign is automatically deleted or merged.

- A successful chapter transition atomically replaces the previous recovery
  snapshot with the prior state. The new live save and backup commit together.
- An explicitly confirmed reset or completed-campaign rollover replaces that
  recovery snapshot with the previous complete saved sheet. It does not
  create a growing series of full campaign archives.
- Only the latest reset identifier and latest completed ranking per channel
  survive as compact metadata when their full save is superseded. The
  latest ranking can be retried if the Hall was unavailable; older rankings
  are kept by Discord, not by a local collection of campaign saves.
- On the first campaign database connection after upgrading, old
  checkpoint/archive history is reduced to the above retention policy.
  The active save, earned collectible gifts, existing relationship profiles,
  Discord channel history and roles are not deleted. Older redundant full
  recovery snapshots will no longer be available. No automatic restore or
  cross-campaign item restoration is attempted.
- Campaign journals retain 24 short entries. Owner cheat audit records
  retain the most recent 100 per campaign channel. Hall delivery queues
  admit up to 1,000 pending records per server, reserving eight places for
  finale pages; recent delivered receipts retain 250 ordinary records
  plus the latest two final rankings. Confirmed message bodies are erased
  locally. Ordinary posts are skipped if the pending queue fills.
- Server setup permission backups keep the latest pre-change snapshot per
  server on the next confirmed setup. Existing rotating logs keep up to
  four 1 MiB files per log stream. Old nonpending collectible trade receipts
  are pruned after a week when new offers are made; earned items are preserved.

## Check storage

Run from the repository directory:

```powershell
python install.py --storage
```

This read-only report shows aggregate config/log size, active save count,
full recovery snapshot count, campaign SQLite integrity and reusable
database space. It neither connects to Discord nor writes, backs up,
restores or deletes data. The usual `--doctor` command continues to check
dependencies and configuration. Neither prints tokens.

SQLite reuses freed database pages, so deleting obsolete rows does not
immediately shrink an existing file on disk. There is no repeated full
database copy or automatic expensive vacuum. The size can still legitimately
grow as members earn collectibles or join, or as additional servers use
the installation. Existing user-created/timestamped external backup
folders and local media remain untouched. Do not delete any external
backup until you have verified that you no longer need it.

## Optional installation-level recovery

The installer can also verify and replace a single private
`config/recovery-backup.zip` for local runtime recovery. It is a separate
optional bounded bundle, not an extra campaign history. No keys, media,
logs or API budget/watchdog state are saved. Run `--backup`,
`--restore-preview`, or `--update --backup-before-update` while following
the detailed [local recovery and update review](recovery.md). Restore is
explicit, rechecked and cannot rewind Discord-side changes.
