# Inkbound Tools maintenance

## KOReader contrib

Both plugins are already listed: [Notebook submission](https://github.com/koreader/contrib/pull/194),
[Notebook 1.11.4 update](https://github.com/koreader/contrib/pull/231), and
[Library Sync submission](https://github.com/koreader/contrib/pull/232).
Contrib pins Git commits. New upstream releases do **not** advance these pins.

`python3 tools/sync-contrib.py` previews changes; add `--apply` to push the dedicated
`sync-inkbound-stable-releases` branch in the authenticated user's contrib fork and
open or update one PR against `koreader/contrib:main`. It never merges a PR.
The script requires Python 3, Git, authenticated `gh`, an existing contrib fork,
and the workspace's `github-pierspad` SSH host. It checks stable release ZIPs,
CI success and forward-only updates. Version-only semantic-release commits are
accepted only when parent CI and the release job both succeeded. Any failure
stops the run and is recorded in the systemd journal.

Unit templates are in `tools/systemd/`. To install elsewhere, adjust the service's
`WorkingDirectory` to this checkout, copy both units to `~/.config/systemd/user/`,
run `systemctl --user daemon-reload` and
`systemctl --user enable --now inkbound-contrib-sync.timer`.

On the current workstation, `inkbound-contrib-sync.timer` runs daily at 18:00 local
time, with catch-up after downtime. It uses this checkout's script and existing
GitHub login; it only runs while the user systemd manager is active. This is local
automation, not a GitHub-hosted service. No copied credentials or additional token
are needed. Inspect or disable it with:

```sh
systemctl --user status inkbound-contrib-sync.timer
journalctl --user -u inkbound-contrib-sync.service
systemctl --user disable --now inkbound-contrib-sync.timer
```

Temporary clones are removed after each run. `KOREADER/notebook-contrib-submission`
and `KOREADER/contrib` are not inputs to this automation. They may be removed
**after** checking for uncommitted changes, local-only branches and useful work in
initialized submodules. They have deliberately not been deleted by this setup.
No network writes run inside commit or push hooks: a failed contrib request should
not block ordinary development, and contrib should follow published stable
releases rather than every source commit.

## Notebook organization migration: deferred

Keep the canonical repository at `pierspad/notebook.koplugin` for now.
Version 1.11.4 (published December 15, 2026) queries the immutable repository ID
1346525145 and accepts release ZIP URLs under both `pierspad` and `inkbound-tools`.
Version 1.11.3 only accepts the old owner in `browser_download_url`; GitHub's
transfer redirects do not fix that application-level validation. Time elapsed
and release download totals cannot establish that all installed copies migrated.

Do **not** create a duplicate repository at the old name after transfer: doing so
removes GitHub's redirects. A normal transfer preserves releases, issues and Git
history, but old Notebook installations would need to install 1.11.4 or newer
manually. Reference: [GitHub transfer documentation](https://docs.github.com/en/repositories/creating-and-managing-repositories/transferring-a-repository).

Before a later transfer:

1. Announce the minimum bridge version and manual ZIP upgrade path for older installs.
2. Explicitly accept the remaining legacy auto-update break, or keep the current owner.
   There is no reliable zero-break transfer for the already shipped strict updater.
3. Transfer the existing repository, retaining its ID; do not make a new copy.
4. Change `.releaserc.json`, README links and `utils/download-release.sh` to the
   new owner (including its asset URL assertion). Keep both updater URL roots.
5. Update `PLUGINS` in `tools/sync-contrib.py`; the next contrib PR also changes
   the submodule URL. Update local Git remotes, then check release publishing,
   API-by-ID, old URL redirects and a real update from 1.11.4.

The runtime updater already supports the destination; switching named-owner
release tooling before the actual transfer would point it at a missing repository.
