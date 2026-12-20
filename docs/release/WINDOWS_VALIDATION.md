# Windows builds: private testing first, public approval separately

A successful private build means the application built and passed its tests. It does
**not** grant licensing approval or publish a release. Leave `approval.json` unchanged
while testing. The application, MIT license and third-party license obligations are
unchanged.

## Get a private Windows build

1. Review and manually commit/push the intended changes to your private `v0.3.0-dev`
   branch. Do not add recordings, credentials or build output. The workflow must be
   registered on the default branch for GitHub's manual dispatch button to appear.
2. Open **Actions → Windows private build and test → Run workflow**, select
   **v0.3.0-dev**, and start a new run. All Python commands use the isolated virtualenv.
3. Expect a **green build** when dependencies, regression tests, PyInstaller packaging,
   normal frozen smoke tests and license/inventory staging pass. Unresolved public
   approval fields are not evaluated by this workflow and do not fail the build.
4. Download **LMU-v0.3.0-windows-x64-private-test** from that run. Extract the entire
   artifact into a writable folder and launch `LMU-Telemetry-Analyzer-v0.3.0.exe`.
   Keep `_internal/`, licenses, notices and the other supplied files beside it.
   The artifact includes `PRIVATE_TESTING.txt` and is for your personal testing,
   not an approved public release.
5. On your gaming PC, launch normally (not Run as administrator), disconnect the
   network, open your own local recording, and test Overview selection/reset/deltas,
   sector and full-lap navigation, Driving/Powertrain comparison and zoom, the map,
   G-G and PNG/PDF/SVG export. Keep personal recordings/screenshots private.

Only private repositories can run this job, and live privacy is checked again before
artifact upload. Private test artifacts expire after 30 days; restrict repository read
access and do not change its visibility while retaining unreviewed artifacts. There
is no GitHub Release, tag, public upload or automatic commit. Artifact downloads are
available to signed-in repository readers:
[GitHub artifact access](https://docs.github.com/en/actions/how-tos/manage-workflow-runs/download-workflow-artifacts).

## If a build fails

Real installation, test, packaging, smoke, missing-license or bundle-policy failures
still fail the build. No `continue-on-error` hides them. Download the separate
**LMU-v0.3.0-release-audit-evidence** artifact for logs, dependency versions, inventories
and source-hash records. No need to obtain licensing approval just to debug a build.

Check `python-environment.json` and validation logs: the active executable and child
Python executable must be `.release-venv/Scripts/python.exe`. A hosted-toolcache
`base_prefix` is normal; active `sys.prefix` must identify the venv. Rerun from the
new commit after a fix, rather than rerunning a job from the old commit.

Upstream Qt notices beneath `tests`, `data` and `examples` are accepted only when
listed in the source-verified `licenses/qt-upstream/notice-inventory.json` and matching
its hashes. Personal/development files, sensitive paths, missing/changed notices,
unapproved Qt modules and symlinks remain rejected. Do not delete licensing files
to make staging pass. Nothing in private testing overrides third-party license terms.

## Short checklist before public distribution

- [ ] Review the **actual Windows payload**: native libraries, plugins, fonts/assets,
  chosen licenses, complete notices and any redistribution/source requirements.
- [ ] Establish **matching Qt/PySide6/Shiboken6 source and build provenance**. Pinned
  archives and equal version numbers alone are not enough; include needed patches
  and build information. See [CORRESPONDING_SOURCE.md](CORRESPONDING_SOURCE.md).
- [ ] Complete the existing **compatible-library replacement and portable/offline
  tests**. The scripted `--replacement` smoke probe remains available separately;
  retain the genuine rebuilt-library test and ordinary-user results. A development
  gaming PC cannot establish absence of hidden Python/native runtime dependencies;
  check a clean Windows environment before claiming clean-host portability.
- [ ] Review one **final inventory** and its hash, record real approvals, and arrange
  durable matching binary/source downloads with complete notices and checksums.

Public approval remains an explicit maintainer step. The existing commands still
fail closed until all required evidence and approvals match the exact payload:

```powershell
& .\.release-venv\Scripts\python.exe scripts/prepare_release.py check
# Only after the reviews are complete, in a separately authorized release step:
& .\.release-venv\Scripts\python.exe scripts/prepare_release.py package
```

The private build workflow calls neither command and never generates the public
release ZIPs. Do not set approval flags just because a private build is green.
Before approving a public payload, stage its final notices/evidence and re-inventory;
changes to the files, build or notice set invalidate an earlier inventory approval.
