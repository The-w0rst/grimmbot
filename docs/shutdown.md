# Visible bot startup and safe shutdown

Run the selected character or Goon from the installer or a visible terminal.
Use Goon alone for the full squad; do not launch a second copy of the individual
characters. Goon starts its owned characters only after Goon's Discord login
and startup hook succeed. Each character's gateway and local resource status
are observed separately, so a missing connection does not read as healthy.

Press **Ctrl+C once** in the visible terminal to stop the running selection.
The launcher and Goon each close the private control pipes they gave their
owned children. On Windows and Linux, this independently requests shutdown
even if an individual process did not receive the console interrupt. The bot
cancels its login/gateway operation, and the Discord client closes connections,
unloads cogs, disconnects voice and cancels remaining asynchronous tasks.
Transactional SQLite operations close/commit or roll back as appropriate.

Allow a few seconds. Goon gives all three owned children a shared 12-second
grace period, followed by bounded termination and kill fallback only for
surviving children. The installer allows a longer grace period for Goon to
finish this work. Do not force-close the console while graceful shutdown is
underway; an operating-system crash or forced termination cannot guarantee
that every final cleanup hook runs. This still normally releases OS-backed
locks and allows SQLite's transactional recovery.

The supervisor never discovers or stops a process by a PID from disk and
never stops unrelated processes. A bot already running independently is not
adopted. Pending local restore transactions block bot startup instead of
triggering repeated crash retries. An interrupted launch, failed login or
missing/stale gateway observation is shown explicitly rather than as ready.

No background Windows service, separate hidden bot process, audio recording,
or additional backup files are created by this feature.
