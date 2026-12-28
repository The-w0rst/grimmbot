# Local recovery and update review

Recovery is optional, local, and deliberately separate from Discord server setup
and campaign resets. Stop the visible supervisor with Ctrl+C, let its character
processes exit, and stop any independently launched character bot before working
on the save. The installer holds the same four OS process locks used by the bots
during backup, restore, and update; it refuses to proceed if a bot lock is active.

## Review and update

From the repository directory, use your usual Python interpreter:

```powershell
python install.py --update-preview
python install.py --update --backup-before-update
```

The first command reviews the actual configured Git upstream without changing
the installation's checkout, Git refs, dependencies, or bot processes. It checks
for uncommitted files, fetches a bounded commit history into a disposable
temporary Git repository, shows incoming commit summaries and known dependency
manifest/pin changes, and warns when it cannot verify a fast-forward (e.g. an
unavailable upstream or a divergent or old checkout). It never installs
anything. No credentials or raw remote URL errors are printed. The temporary
review data is removed, and no permanent review clone is created. A preview is
not a promise that the remote will remain unchanged; the real update still
requires a clean checkout and a successful Git fast-forward.

The second command explicitly replaces the one rolling recovery bundle before
pulling, then runs the newly downloaded installer in dependency-repair mode. If
the backup fails, the pull does not start. If dependency repair fails, the
source may already have advanced, but the bots are **not** launched. Rerun
`python install.py --repair` and verify with `--doctor` before starting. No auto
reset of Git, Discord settings changes, or background restart is performed.
Plain `python install.py --update` retains its existing clean fast-forward
behavior without creating a backup; use the backup flag when needed.

To identify a known-good previous revision, the backup manifest records the
current Git commit before the pull. Run `--restore-preview` to see that commit.
After reviewing that exact revision, if a code rollback is truly needed, keep
all bots stopped, resolve any interrupted restore first, and ensure Git is
clean. You can explicitly run `git switch --detach <reviewed-commit>` to open
that revision (replace the placeholder with its recorded hash). Repair using
that revision's installer before launch. The recovery snapshot can be previewed
and restored separately if the newer code has migrated local data. Do not
assume an old source version understands a newer save schema; review both before
launch. Return to the named tracking branch with `git switch <branch>` when
ready for normal fast-forward updates. No destructive automatic Git reset
is used.

## Single verified local bundle

```powershell
python install.py --backup
python install.py --restore-preview
python install.py --restore
```

`--backup` asks before replacing `config/recovery-backup.zip`. Backups include
an explicit allowlist of gameplay databases (campaign, Hall and welcome,
whispers, gifts/trades, bonds, XP/tags, nickname effects, local challenges,
moderation and related private runtime records) and layout, access recovery,
DJ preferences, local personality/custom command overrides, and supported
legacy runtime metadata. SQLite snapshots include committed write-ahead-log
pages via SQLite's backup API and are checked for integrity; JSON is parsed and
the actual bundle is independently verified before replacing the older archive.
Checksums detect corruption, not maliciously rewritten local files.

The bundle does **not** include `setup.env`, Discord/API credentials,
virtual environments, media or lyrics, artwork, logs, process locks, cached
command-help catalogs, or watchdog/AI budget state (rewinding usage could
weaken an active spending limit). It is private local runtime data, not
encrypted, and ignored by Git. Runtime text or overrides may contain private
user-entered material; this is not a content-sanitizing export. Keep it in
your own private installation directory. Fresh installations with no supported runtime state cannot replace
an older backup with an empty bundle.

There is one archive, no dated backup directories. The uncompressed state
limit is 256 MiB total and 128 MiB per file (16 MiB for JSON); oversized or
invalid data fails safely and leaves the previous verified bundle in place.
A bounded temporary workspace is needed for SQLite copies and archive
verification. It is removed on success or handled failure. An interrupted
build can leave only one fixed workspace, which is reviewed/cleared on the
next backup. Normal campaign retention inside the database is unchanged:
one rolling pre-transition recovery snapshot per campaign channel, not a
growing history of campaign archives.

## Restoring

Preview validates the archive's allowlist, sizes, checksums, SQLite integrity
and JSON before showing the snapshot source commit, time and affected
filenames. It does not change installed files. `--restore` runs the same
preview and requires you to type **RESTORE**. Stop all bots, review the exact
affected files, and confirm only if you want the local state rolled back.
The restore revalidates the bundle and file plan under the bot locks.
The preview also captures local file identity, size, and modification metadata,
including SQLite sidecars and bot activation markers. A changed file, newly
created file, or intervening bot launch invalidates the preview. Keep bots
stopped between preview and restore.

A coherent restore replaces the known files present in the snapshot and
removes known runtime files absent in it (plus obsolete SQLite journal
sidecars and the old layout-map sidecar). It never touches unlisted files,
credentials, media, or the Git checkout. Newer local progress in the
listed files is lost. The local snapshot cannot rewind Discord messages,
channel permissions or roles, delivered rewards, external actions, or
already incurred API usage. Replaying a previously completed campaign can
affect reward recognition; check the restored state before continuing.

Files are staged on the same filesystem and the original files are moved
into a fixed private rollback workspace before replacement. A normal
failure restores the pre-restore files and cleans staging; a process
interruption that leaves `config/.recovery-txn/` blocks bot startup.
Run `python install.py --restore-recover` (with the bots stopped) to explicitly
recover the original state or finish clearing a committed restore's staging.
Do not delete an incomplete transaction directory manually; it may contain
the only original files. If rollback cannot complete, the installer retains
the staging and refuses bot startup until recovery. Resume only after
verifying success. This is local recovery, not a power-loss-proof filesystem
transaction or an exact rewind of Discord.
