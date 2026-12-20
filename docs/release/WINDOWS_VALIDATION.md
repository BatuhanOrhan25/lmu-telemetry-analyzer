# Private Windows validation — v0.3.0

This procedure resolves the four blockers in [RELEASE_STATUS.md](RELEASE_STATUS.md).
It does not authorize publication. Keep the repository **private**, the three
review flags unset and the final inventory approval unset while gathering evidence.
No command below commits, pushes, tags or publishes a release. Build-time package/
source downloads require connectivity; application operation must work offline.

## What can be automated, and what remains a human decision?

| Blocker | Actions can produce | Required human completion / acceptance |
| --- | --- | --- |
| 1. Windows native/assets audit | Actual frozen file hashes, PE imports/version/copyright strings, origin-file provenance, dependency/wheel versions and hashes, embedded font notices, exact Windows legal texts, Qt allowlist findings | Resolve each native/font/plugin/asset to its license, full notices and any applicable source/redistribution requirements. Review compiler/VC runtime, OpenBLAS, codecs, CPython and Qt native third parties. No unattributed file or GPL-only Qt component may remain unresolved. |
| 2. Source correspondence | Pinned archive hashes and verification results; Qt runtime/build string, PySide build date and module list, exact wheel URLs/hashes | Match each distributed library to upstream commit/tag, all patches, build configuration and toolchain. Matching versions/hashes alone do not prove which source built a wheel. Obtain publisher build evidence or use a documented, source-complete build of the distributed libraries. |
| 3. Replacement and portability | Frozen export/GUI load; bundled Python/Qt DLL paths; changed-byte PE-overlay/external-Python replacement probe; elevation status | On your PC test a genuine ABI-compatible rebuilt library set, unchanged application EXE, real interactions/exports, ordinary non-elevated use and offline operation. Use a clean standard-user Windows environment to confirm no preinstalled Python/native runtime masks a missing dependency. The CI probe is not the genuine rebuild test. |
| 4. Final inventory/source delivery | Final inventory SHA-256, strict approval/source/smoke checks, paired ZIP/checksum generation only after approval | Review the exact proposed payload, name the reviewer and evidence, and approve only that inventory. Plan durable equivalent source access with the binary, then verify actual download access at a separately authorized publication. Private CI artifacts are not public source hosting. |

Qt's obligations require more than one-directory packaging or an application source
repository: [Qt LGPL obligations](https://www.qt.io/development/open-source-lgpl-obligations).
An engineering test does not replace the license/source review.

## 1. Put the validation changes on the private branch yourself

1. Check the repository's **Private** badge and Settings visibility. Do not change
   visibility or add outside collaborators to obtain build access. Access to a
   private repository's artifacts is available to signed-in readers of that repo.
2. Review the working tree and manually commit/push the intended validation files
   to private `v0.3.0-dev`. Do not add local recordings, credentials or build output.
   This agent has not committed, pushed or dispatched the workflow for you.
3. Verify `packaging/release/approval.json` still has `ownership_confirmed: true`,
   the three review flags `null`, and no invented reviewer or inventory approval.
4. GitHub requires the workflow file with `workflow_dispatch` on the **default
   branch** to register manual dispatch. If the existing file is already there,
   select `v0.3.0-dev` in the Run workflow branch selector. If it is absent, register
   the workflow on the private default branch yourself first; this does not require
   making the repo public or merging the whole application branch.
5. Ensure Actions and the checkout/setup-python/upload-artifact actions are allowed
   by your repository/organization policy and that Windows runner usage is available.

References: [manual dispatch and branch selection](https://docs.github.com/en/actions/how-tos/manage-workflow-runs/manually-run-a-workflow),
[artifact access and expiry](https://docs.github.com/en/actions/how-tos/manage-workflow-runs/download-workflow-artifacts).

## 2. Run the Windows evidence build

GitHub → **Actions** → **Windows portable release preparation** → **Run workflow** →
choose **v0.3.0-dev** → Run. Record the commit SHA, run ID and run attempt.

Alternatively, from your authenticated GitHub CLI (substitute your private repo):

```sh
gh workflow run windows-build.yml --ref v0.3.0-dev --repo OWNER/REPO
gh run list --workflow windows-build.yml --branch v0.3.0-dev --repo OWNER/REPO
```

The job skips public repositories and rechecks live repository privacy before any
artifact upload. It does not alter visibility. Keep the repository private for the
whole validation period, including while retaining artifacts.

The workflow now preserves diagnostics before strict staging and can run the second
smoke test and strict staging even if another diagnostic failed. **Failures remain
failures**: no `continue-on-error`, cleared approval or weakened packaging gate is
used. An early failed build may have only partial evidence; that is not a passed
Windows validation. Fix failures at their actual step and rerun.

With today's unset approvals, a correctly built/tested application should still
finish **red at “Report publication blockers without creating release archives”**.
That expected failure must list unresolved approvals/final inventory review. Earlier
regression, native-load, inventory, notice, source or smoke failures are **not**
expected publication-only failures. The ZIP-generation/upload steps remain skipped.
The separate audit artifact is uploaded on failure if privacy is confirmed.

## 3. Download and inspect the evidence artifact

From that exact run's summary download **LMU-v0.3.0-release-audit-evidence**. No
application binary is present. Keep the artifact and logs in a private review folder.
You can also download the complete GitHub job log; the curated logs below survive
cleanup of the smoke test's temporary application directories.

```sh
gh run download RUN_ID --name LMU-v0.3.0-release-audit-evidence --dir windows-audit --repo OWNER/REPO
```

Expected evidence (some files are absent if their producing step failed):

| Files | What to inspect |
| --- | --- |
| `run-context.json` | Correct private repository, commit, ref, run ID/attempt, runner image and Python version. Never mix evidence from different builds. |
| `python-environment.json`, `dependency-versions.txt`, `python-version.txt`, `pip-install-report.json`, `wheel-SHA256SUMS.txt` | Exact interpreter/distributions, actual install URLs/hashes and downloaded wheel hashes. Match the installed wheel hashes to the download ledger; do not infer identity from version alone. |
| `source-manifest.json`, `source-inventory.json`, `source-verification.json`, `source-fetch.log` | All three archives present and matched to pinned SHA-256. `wheel_source_correspondence_approved` remains false deliberately: this is an integrity report, not a source-origin approval. |
| `build-info.json`, `pyinstaller-provenance.json` | Qt/PySide/Shiboken build identity and origin of every collected file. Resolve unknown/native/system origins; check the exact wheel and source lineage. |
| `prestage-bundle-inventory.json`, `prestage-bundle-policy.json` | Raw frozen inventory and violations even if strict staging later rejects the bundle. These do not approve distribution. |
| `windows-notices.zip`, `windows-THIRD_PARTY_NOTICES.md` | Complete legal files copied from the actual Windows build environment, GNU texts and available interpreter license. Qt upstream source notices are also in the checked-in `licenses/qt-upstream/` tree. This ZIP contains notices, not executables. |
| `portable-smoke.json`, `replacement-smoke.json` and their `.log` files | Headless/GUI success, bundled DLL paths, external Python execution, changed library files and elevation status. Inspect errors even if a different step completed successfully. |
| `validation-steps.json`, `regression.log`, `pyinstaller-build.log`, `prestage-inspect.log`, `stage.log`, `publication-gate.log` | Exit status, duration and retained output of each executed validation stage. Failed tests cannot be cleared by writing an approval. |
| `bundle-inventory.json`, `bundle-policy.json` | Final staged bytes, including notices. Only this inventory is the final approval target; the pre-staging inventory is not interchangeable. |
| `publication-gate.json` | Every currently detected blocker. `approved` must stay false until the required evidence and exact inventory approval exist. |

No binary, source archive, personal recording or unrelated development file is added
to the audit upload. Resolver evidence with credential-bearing URLs is withheld.
Do not upload personal recordings or PC test logs containing identifying telemetry.
Artifacts/logs expire: save the private evidence needed for review, and remove private
validation artifacts before any later visibility change unless their contents have
been reviewed for public disclosure.

For blocker 1, maintain a review ledger: **inventory path/hash → owner/component and
version → chosen license → full notice location → redistribution/source requirement
→ evidence → reviewer/date → resolved/unresolved**. Include fonts and images, not
just DLLs. Fix missing notices or unwanted modules and repeat the inventory/tests.
Do not mark `windows_native_and_asset_license_review` true while any row is unknown.

For blocker 2, add one source-correspondence row per QtBase/QtSvg, PySide and Shiboken
binary family: **wheel name/hash/URL → library file hashes → source archive/hash and
commit → patches → compiler/SDK/configure flags → publisher build record or own build
log → reviewer conclusion**. Treat an unavailable patch/configuration record as
unresolved. The `coin/` recipes in the pinned source archives are useful evidence,
but do not on their own prove the selected wheel was built with those recipes.

## 4. Build a separately identified test bundle on your Windows gaming PC

The existing safeguard intentionally provides **no unapproved CI binary artifact**,
even from a private repo. Do not weaken it or set approval flags just to download a
candidate. Build locally from the recorded CI commit instead. Testing that local
build does **not** validate the exact CI-built bytes. If testing the CI payload itself
becomes necessary, arrange a separately authorized controlled transfer/review process;
it is not enabled by this workflow.

Use a clean checkout of that commit in a private working directory and the same
Python x64 version shown in CI. Record the PC's Windows version, Python version and
commit. Run these build commands while connected; stop on **any** unexpected nonzero
exit code. The last check is expected to return 1 while publication is blocked.

```powershell
python -m venv .release-venv
$env:LMU_PYTHON = (Resolve-Path '.release-venv/Scripts/python.exe').Path
New-Item -ItemType Directory -Force build/release-evidence, build/wheels | Out-Null
& $env:LMU_PYTHON -m pip install --report build/release-evidence/pip-install-report.json -r requirements-build.txt
& $env:LMU_PYTHON -m pip check
& $env:LMU_PYTHON scripts/run_validation_step.py diagnostics
& $env:LMU_PYTHON -m pip freeze --all | Out-File -Encoding utf8 build/release-evidence/dependency-versions.txt
& $env:LMU_PYTHON -VV | Out-File -Encoding utf8 build/release-evidence/python-version.txt
& $env:LMU_PYTHON -m pip download --only-binary=:all: --dest build/wheels -r requirements-build.txt
Get-ChildItem build/wheels -File | ForEach-Object {
  "$((Get-FileHash $_.FullName -Algorithm SHA256).Hash.ToLower())  $($_.Name)"
} | Out-File -Encoding utf8 build/release-evidence/wheel-SHA256SUMS.txt
& $env:LMU_PYTHON scripts/prepare_release.py context
& $env:LMU_PYTHON scripts/run_validation_step.py source-fetch -- $env:LMU_PYTHON scripts/fetch_release_sources.py
& $env:LMU_PYTHON scripts/prepare_release.py sources
& $env:LMU_PYTHON scripts/run_validation_step.py regression -- $env:LMU_PYTHON -m unittest discover -s tests -v
& $env:LMU_PYTHON scripts/run_validation_step.py pyinstaller-build -- $env:LMU_PYTHON -m PyInstaller --clean --noconfirm packaging/windows.spec
& $env:LMU_PYTHON scripts/run_validation_step.py prestage-inspect -- $env:LMU_PYTHON scripts/prepare_release.py inspect
& $env:LMU_PYTHON scripts/run_validation_step.py portable-smoke -- $env:LMU_PYTHON scripts/smoke_windows_build.py dist/LMU-Telemetry-Analyzer-v0.3.0/LMU-Telemetry-Analyzer-v0.3.0.exe
& $env:LMU_PYTHON scripts/run_validation_step.py replacement-smoke -- $env:LMU_PYTHON scripts/smoke_windows_build.py dist/LMU-Telemetry-Analyzer-v0.3.0/LMU-Telemetry-Analyzer-v0.3.0.exe --replacement
& $env:LMU_PYTHON scripts/run_validation_step.py stage -- $env:LMU_PYTHON scripts/prepare_release.py stage
& $env:LMU_PYTHON scripts/run_validation_step.py publication-gate -- $env:LMU_PYTHON scripts/prepare_release.py check
```

Local `run-context.json` will not contain a GitHub run identity. Record your commit
and machine identity separately; never fill local fields with the CI run's identity.
Compare the actual wheel hashes/interpreter with CI; explain differences instead of
reusing CI approval. Keep `build/release-evidence/` with this particular local build.
No `package` command is needed during validation.

## 5. Perform the manual usability, privilege and offline tests

1. Keep the built directory intact and work on a **copy** in a writable user folder
   whose path includes spaces. Do not modify the final staged candidate while
   experimenting; modifications invalidate its inventory.
2. Use an ordinary non-elevated account; do not choose Run as administrator. Prefer
   a standard-user account. This PowerShell check must return `False`:

   ```powershell
   ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
   ```

3. Disconnect networking, then double-click the EXE directly, without virtualenv
   activation. Open local telemetry yourself. Check Overview cards, lap inclusion
   and reset, sector times/deltas, empty selection, out/invalid/incomplete laps,
   double-click sector/full-lap navigation, Driving/Powertrain reference comparison,
   synchronized zoom/map highlighting, G-G, file reopen and PNG/PDF/SVG export.
   Test a path containing spaces and, if supported on your PC, non-ASCII characters.
4. Confirm that no installer, elevation, activation, network or writable system
   directory is required. Application output must go to your selected user folder.
5. Record PASS/FAIL, Windows build, elevation/account type, offline state, original
   EXE hash, local inventory hash, actions performed and any errors. Keep screenshots
   private if they reveal your telemetry. A gaming PC with Python/VC runtimes already
   installed cannot by itself establish clean-host portability: repeat launch/export
   in a clean Windows environment with a standard user and no Python installation.

## 6. Validate a genuine compatible library rebuild

Follow [CORRESPONDING_SOURCE.md](CORRESPONDING_SOURCE.md) and the pinned version's
upstream build prerequisites. Use a writable source/build path without spaces and
retain commands, MSVC/SDK/CMake/Ninja/LLVM versions, configure flags, patches and
complete build logs. Keep x64, shared/release configuration and compatible Qt,
PySide, Shiboken and CPython ABIs.

1. Build the selected LGPL libraries from the recorded sources. Replacing a wheel
   with another copy of the same wheel, adding a PE overlay, or editing a Python
   initializer is **not** this genuine rebuild test.
2. Copy the portable app into a separate replacement-test directory. Record hashes
   of the unchanged application EXE and original LGPL files.
3. Replace the necessary consistent DLL/binding/plugin/Python-support set at the
   existing `_internal/` relative locations with the rebuilt files. Record their
   hashes and source/build lineage. Do not repack or rebuild the application EXE.
4. Launch the copied EXE and repeat the manual checks above. Inspect the process's
   loaded module paths (for example, PowerShell `Get-Process -Id PID | Select-Object
   -ExpandProperty Modules`) and verify that it loads the intended rebuilt libraries
   from that test directory. Retain a library-path/hash record and test result.
5. Verify the application EXE hash is unchanged. Restore the original test copy and
   confirm it still works. Preserve evidence for both the original and replaced set.

If ABI compatibility fails, investigate the ABI/build choices; do not waive the
replacement test. If you decide to **distribute** your own library builds because
upstream wheel provenance cannot be established, update the actual build inputs,
source/patch delivery and notices accordingly, then rebuild, re-inventory and repeat
all validation. A successful replacement test using your own rebuild does not prove
source correspondence for different vendor libraries you later ship.

## 7. Close the four blockers against one final payload

Leave `approval.json` unchanged during the above work. Assemble the license ledger,
source-correspondence ledger, genuine replacement result and ordinary-user/offline/
clean-host results. Select the final original payload you actually intend to ship;
a PC build and a CI build are separate candidates even at the same commit.

Stage final notices before fixing the approval target. Hash the final inventory:

```powershell
(Get-FileHash build/release-evidence/bundle-inventory.json -Algorithm SHA256).Hash.ToLower()
```

Only after the reviews are genuinely complete should you manually set the matching
review flags, reviewer, review evidence references and this inventory hash. Do not
copy the pre-staging hash, a ZIP hash or a different run's inventory hash. Do not
rebuild or restage after approval and assume it still applies: hashes, recorded
Python/runner data and dependency contents can change between builds. Re-run the
read-only `check` against those same files; any failure leaves publication blocked.
No approval is granted by this document or by these code changes.

For blocker 4, prepare the exact matching binary/source ZIPs and checksums only in a
separately authorized release step **after** approval. Review the source ZIP's
archives, complete licenses, application/build inputs and instructions; verify the
SHA-256 values and plan a durable download location for both ZIPs at no extra charge.
The actual public-access check occurs when publication is separately authorized;
while this repository remains private, do not claim that private artifact access
satisfies public source availability. No tag, release, Pages deployment, upload to a
public host or repository visibility change is part of this validation procedure.


## Diagnosing interpreter mismatches

The workflow bootstraps the venv with setup-python's explicit `python-path`, then
uses the absolute `LMU_PYTHON` path for installation and every subsequent Python
command. The validation wrapper also maps bare `python`/`python.exe` child commands
to `sys.executable`; it never relies on Windows/PATH to reselect Python. Frozen
application EXEs remain separate explicit executables, as required by the smoke test.

After rerunning, verify that **Installing into**, **Python executable**, **Command
executable** and `python-environment.json` all point to
`.../.release-venv/Scripts/python.exe`. The JSON records installed dependency versions
and missing required distributions; every step's JSON/log also identifies its
interpreter. A hosted-toolcache **base_prefix** is normal for a venv; it must not be
confused with the active `sys.executable` or environment `sys.prefix`. The active
prefix should be `.release-venv`, distinct from the base prefix.

If installation succeeded but validation cannot import NumPy/Pandas/DuckDB/PySide6
or find PyInstaller, inspect these interpreter records first. Do not relax pins or
publication checks to make a wrong-interpreter test pass. An interpreter mismatch
or missing required distribution fails the new diagnostics rather than falling
back to system Python. Manually commit/push the fix and start a new Actions run;
rerunning a job from the old commit does not incorporate this change.

## Upstream notice paths versus project development/private paths

Qt source archives legitimately contain licenses and attribution records beneath
`tests`, `data` and `examples`. These words do not make a verified licensing document
personal telemetry or application development material.

The pinned-source fetcher now generates `licenses/qt-upstream/notice-inventory.json`
from the checksum-verified archives. Each record binds a legal/attribution path and
its exact bytes to a source component, version and archive SHA-256. Strict staging
copies that curated inventory and its verified records; it does not copy an arbitrary
upstream directory wholesale. Original repository licensing files are not deleted or
renamed. Legacy example assets accidentally collected because their names contained
“license” remain in the repository, but are not treated as legal documents or staged
as notices. Full upstream archives remain intact for source delivery.

Only files under the exact `licenses/qt-upstream/` destination that match the trusted
repository inventory may use upstream `tests`/`data`/`examples` path contexts. Missing,
changed or unlisted records block validation. Editing the inventory inside a bundle
cannot approve its contents. Sensitive paths such as `.aws`, virtual environments,
Git/IDE metadata, symlinks and forbidden file types still fail independently; project
`data`, `tests` and `examples` directories and other license folders receive no such
exception. A matching upstream-notice inventory proves notice provenance/integrity,
not Windows library source correspondence or release approval.

After applying this correction, manually commit/push the reviewed validation files
and start a **new** workflow run. The normal clean PyInstaller build and verified
source-fetch step regenerate notice provenance and staging. Do not delete licensing
files to fix an old staged payload, and do not clear pending publication approvals.
