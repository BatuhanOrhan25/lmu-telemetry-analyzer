# v0.3.0 release readiness — PUBLICATION BLOCKED

Preparation baseline: 2026-12-19. This status applies to public **binary** distribution.
Original application code is MIT-licensed, with copyright ownership/permission
confirmed by Batuhan Orhan during this release-preparation session. Third-party
copyrights/licenses are separate. The prior v0.2 audit did not approve binary release.

## Implemented preparation

* Standard MIT License, owner attribution and unofficial-application disclaimer.
* Complete installed runtime/build legal files retained verbatim, including fonts,
  codec/native vendor notices, plus LGPLv3 and incorporated GPLv3 texts.
* Official QtBase, QtSvg and pyside-setup 6.12.0 source archives downloaded and
  checked against upstream SHA-256 files; source headers/REUSE/attribution/license
  files preserved. pyside-setup contains Shiboken6 as well as PySide6.
* PySide6 Essentials replaces the meta-package/add-ons dependency. Frozen binding,
  Qt library and plugin allowlists exclude QML, WebEngine, PDF, multimedia, Qt tools
  and unrelated GPL-only module families such as Graphs, HTTP Server, NetworkAuth,
  Quick3D, VirtualKeyboard, MQTT and CoAP. QtPdf is excluded as unnecessary, not
  incorrectly classified as GPL-only. Source archives may contain GPL tools/examples.
* Portable one-directory spec, external LGPL Python/native libraries, complete-directory
  smoke/replacement probe, file provenance, PE imports, font notices, checksums and
  coordinated binary/source ZIP generation, with a fail-closed publication gate.
* Public release packaging remains blocked by unresolved approvals. The separate
  private build workflow may succeed and supply a personal-testing artifact with
  licenses/notices, without granting any public licensing or publication approval.

## Mandatory unresolved publication blockers

1. **Actual Windows build audit:** run the isolated Windows workflow, inventory every
   DLL/plugin/font/asset and review origins and redistribution terms. Linux wheel
   notices are not sufficient. Identify any extra sources/licenses needed by native
   dependencies and preserve their complete notices (including VC runtime terms as
   applicable). Confirm no GPL-only Qt module or unexpected proprietary asset remains.
2. **Exact source correspondence:** independently map each distributed Qt, PySide6 and
   Shiboken6 binary to upstream commits, patches, configuration and build inputs.
   Archives and equal versions are available, but vendor-wheel provenance is not yet
   fully established. Rebuild and document if the wheel publisher's evidence is insufficient.
3. **Native replacement validation:** execute the implemented changed-byte/native-path
   probe on Windows and validate a genuinely rebuilt ABI-compatible LGPL library set.
   Record a non-administrator portable/offline run as well; hosted CI may use an admin
   account. No native Windows executable was built or run on this Ubuntu machine.
4. **Final distribution/source availability:** inspect the exact final inventory and
   approve its SHA-256 in `packaging/release/approval.json` with named reviewer and
   review evidence. Stage both ZIPs and checksum file on the same permanent release
   download page when manually publishing; do not rely on expiring CI artifact links.

The approval file deliberately leaves these reviews unset. A successful application
build/test run, publishing application source, or one-directory packaging **alone**
does not clear LGPL obligations. Do not set approval fields to true without the
required evidence. Source archives (about 69 MB compressed in the preparation cache)
are excluded from Git and are provided by the build-time pinned fetcher and the
source ZIP, not by adding large archives to the application repository.

## Evidence and sources consulted

* Qt LGPL/GPL obligations: https://www.qt.io/development/open-source-lgpl-obligations
* Qt 6.12 module license routes: https://doc.qt.io/qt-6.12/licensing.html
* Qt third-party attribution: https://doc.qt.io/qt-6.12/licenses-used-in-qt.html
* Qt for Python package layout: https://doc.qt.io/qtforpython-6/package_details.html
* PyInstaller license/bootloader exception: https://pyinstaller.org/en/stable/license.html
* Complete local package notices: `licenses/third-party/dependency-inventory.json`.
* Upstream source pins: `packaging/release/source-manifest.json`.

The final Windows evidence lives in `build/release-evidence/` during preparation and
in the delivered source ZIP after approval. The workflow does not commit, push,
create tags, create a release or publish the repository.

## Local validation completed

* Full application/regression suite: **53 tests passed** on Ubuntu with offscreen Qt.
  This includes five release-policy tests. Those five were rerun successfully after
  final packaging/audit-export refinements.
* One-directory PyInstaller diagnostic build completed on Linux (not a Windows EXE).
  Verified that PySide6/Shiboken6 Python modules are external and absent from PYZ.
* A disposable copied frozen application exported PNG from synthetic telemetry,
  started the offscreen Qt GUI, and executed edited external PySide6 and Shiboken6
  initializers without repacking. This is explicitly not native Windows validation.
* A first diagnostic revealed optional-plugin dependencies retaining VirtualKeyboard;
  filtering optional plugins **before** dependency analysis removed it. The final
  inspected Linux native Qt set was Core, Gui, Widgets, Svg and DBus only. No QML,
  VirtualKeyboard or WebEngine libraries remained in that diagnostic bundle.
* All three cached upstream archives passed their pinned SHA-256 verification.
  Complete local legal collection contains 79 installed-distribution notice files
  across 19 runtime/build distributions, plus Qt source legal/REUSE/attribution and
  copyright records and the standalone GNU texts. Windows regenerates its own set.
* Embedded font copyright/license metadata extraction was exercised using DejaVu.
  Personal recording/credential directories are not tracked and are not distribution
  inputs. Policy tests reject telemetry/development paths, unapproved Qt components,
  changed payloads, wrong/missing source hashes and unreviewed release approvals.
  Audit export also withholds credential-bearing resolver URLs and unrelated files.
* Python compilation and `git diff --check` passed. GUI and mathematical modules
  were not edited; the only application source edit is the release version string.

Native Windows PE inventory generation, Windows smoke/replacement execution,
actual rebuilt-library compatibility, non-administrator behavior and final public
source-hosting checks remain **unverified and publication-blocking**.

## Private testing is separate from public approval

Follow [WINDOWS_VALIDATION.md](WINDOWS_VALIDATION.md) for the short testing procedure
and outstanding licensing checklist. The **Windows private build and test** workflow
runs regression tests, builds the portable app, runs its normal smoke tests and stages
licenses/notices and inventory. A successful run provides the private
`LMU-v0.3.0-windows-x64-private-test` artifact for personal gaming-PC testing, plus
separate audit evidence. Repository privacy checks remain in place.

Public approval checks are not part of private CI success. The existing `check` and
`package` commands still enforce them when public distribution is prepared separately.
No approval is inferred from a green private build, and no review fields are changed.
All four public publication blockers above remain open until their evidence is reviewed.
