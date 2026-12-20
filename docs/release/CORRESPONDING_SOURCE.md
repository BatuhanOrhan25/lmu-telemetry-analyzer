# Corresponding source and library replacement

The application uses the LGPLv3 option for the selected Qt, PySide6 and Shiboken6
components. Their license is separate from the application's MIT License. Complete
LGPLv3 and GPLv3 texts and upstream notices accompany the binary. Users may modify
these libraries and reverse engineer the application for debugging modifications
to them; no application term prohibits those activities.

## Download and retain both release files

A cleared release must provide, together on the same release/download page:

* `LMU-Telemetry-Analyzer-v0.3.0-windows-x64.zip` — complete portable application;
* `LMU-Telemetry-Analyzer-v0.3.0-corresponding-source.zip` — exact upstream source
  archives, application source/build scripts, notices and build/provenance evidence;
* `SHA256SUMS.txt` — hashes of both ZIPs.

Download the corresponding-source ZIP from **the same release as your binary**.
It is not a link to an upstream home page or a promise to locate source later.
Provide equivalent access at no additional charge under GPLv3 section 6(d), as
incorporated by LGPLv3. Host and retain the source artifact wherever the object
code is offered; GitHub Actions' temporary artifact retention is not a permanent
public-source delivery solution. Do not publish a binary whose companion source
artifact is missing, expired, inaccessible or for a different build. This project
does not rely on a written offer as an alternative delivery mechanism.

There is **no approved public v0.3.0 binary download yet**. No fictitious release URL
is supplied. The maintainer must put the two cleared ZIPs and checksum file on the
same actual release page when publishing manually, after the publication gate is
cleared. The workflow never creates tags or GitHub Releases.

Private CI builds are a separate personal-testing path. They include the application
licenses/notices but do not grant public release approval. The private workflow does
not call the public `check` or `package` commands; the source-delivery and replacement
requirements in this document remain applicable when preparing public distribution.

## Exact sources and provenance

The checked-in `packaging/release/source-manifest.json` pins official QtBase,
QtSvg and pyside-setup 6.12.0 archive URLs and SHA-256 values checked against Qt's
published `.sha256` files. The pyside-setup archive includes both PySide6 and
Shiboken6, their headers, binding generator and build scripts. QtBase includes
Core, Gui, Widgets, native platform/image plugins and their vendored source;
QtSvg covers SVG image/icon support. Complete source archives are kept intact,
including their original notices and build configuration files.

Run `python scripts/fetch_release_sources.py` at build time to obtain and verify
these archives. `--discover` is a maintainer-only pinning operation that compares
against upstream sidecars; a release build never learns or silently changes pins.
The application itself never runs this downloader and remains completely offline.

**Equal version numbers alone are not proof of correspondence.** Before approval,
match the actual Windows wheel hashes, Qt runtime/build identification and upstream
build recipe/commit/patch set to these archives. Review pyside-setup `coin/` and Qt
source `coin/` build instructions and the wheel publisher's build records. Any
vendor patch or external third-party source absent from the archives must be added,
with complete notices, build scripts and an updated manifest. If exact provenance
cannot be established, build the relevant libraries from the supplied sources,
retain that build's configuration/toolchain/patch logs and rerun every release test.
Do not mark an unknown wheel build as unmodified merely because we did not patch it.

Windows-specific native third parties (including any OpenBLAS/compiler runtime,
Qt graphics helpers and interpreter native dependencies) must be attributed and
licensed from the actual bundle, not inferred from the Linux environment. Obtain
additional corresponding source where its applicable copyleft license requires it.
The native/asset review is a mandatory publication blocker until this is complete.

## Build information supplied with the release

`build-info/` in the source ZIP records the exact Python version/build, installed
package versions, resolver archive hashes, wheel hashes, Qt runtime build string,
PySide build date and built modules, PyInstaller origin-file inventory, PE imports,
file-by-file bundle SHA-256 hashes and smoke/replacement-test results. No compiler
flags for upstream wheels are invented. Missing upstream build/configuration
information remains an unresolved correspondence review item.

For the application, install Python 3.12 x64 on Windows, create a virtual environment,
install `requirements-build.txt`, then follow the README's build/test commands.
Application-source ZIP paths are under `application/`; extract that directory as
one tree. It contains no recordings, credentials or game assets. The corresponding
source is intentionally buildable source, including tests and packaging scripts;
it is not extra runtime/development clutter in the binary ZIP.

To rebuild the LGPL libraries, extract the source archives from `upstream/` and
use a matching x64 MSVC toolchain/Windows SDK, CMake, Ninja and the supported LLVM/
libclang for Shiboken's generator. Qt's `configure`/CMake scripts and pyside-setup's
`setup.py` are supplied inside those archives. The relevant upstream guides are:

* https://doc.qt.io/qt-6.12/windows-building.html
* https://doc.qt.io/qtforpython-6/building_from_source/index.html
* https://doc.qt.io/qtforpython-6/shiboken6/gettingstarted.html

Configure a **shared**, ABI-compatible Qt 6.12 build (at minimum Core/Gui/Widgets,
plus QtSvg), install QtBase and build QtSvg using the installed Qt configuration.
For example, in an x64 developer shell, `qtbase/configure -shared -release -prefix
C:/Qt-LMU` followed by `cmake --build . --parallel` and `cmake --install .` builds
a shared base; use the installed `qt-configure-module` for QtSvg. Confirm options
against the supplied version's configure help. Build PySide/Shiboken with that
installation, e.g. `python setup.py bdist_wheel --qtpaths=C:/Qt-LMU/bin/qtpaths.exe
--module-subset=Core,Gui,Widgets,Svg`, using the source tree's documented prerequisites.
These are starting points, not a claim to reproduce an unidentified vendor recipe.
The final approved build record must state all actual flags, patches and tool
versions needed for the distributed library build.

## Replacing compatible libraries without rebuilding the application

1. Make a backup of the entire extracted portable directory and close the app.
2. Keep the executable and `_internal/` together. Qt DLLs, plugins, PySide `.pyd`/
   DLLs, Shiboken `.pyd`/DLLs and the packages' Python files are external files under
   `_internal/`. PySide/Shiboken Python modules must not be embedded in PYZ; the
   staging script checks this.
3. Replace the compatible library files in their **existing relative locations**.
   Replace a consistent set of DLLs, bindings, plugins and Python support files as
   required by your change. Match x64 architecture, CPython ABI, Qt/PySide/Shiboken
   ABI and compiler runtime. A different major/minor or debug ABI may not work.
   No application signature/checksum whitelist prevents substitution, and no
   installer, administrator access or network connection is required in a writable
   extracted directory. Changing files naturally invalidates the release checksums.
4. Launch normally and test opening a local recording, Overview/Driving/Powertrain/
   G-G interactions, map navigation and PNG/PDF/SVG export. Restore the backup if
   your replacement is incompatible. Rebuilding the application from its MIT
   sources is also permitted; source/build tooling is supplied.

The Windows replacement smoke test copies the full directory into a temporary
path, alters QtCore/PySide/Shiboken native files with harmless PE overlays and edits
external Python initializers. It launches the unchanged executable with unrelated
Python/Qt paths removed and verifies actual loaded module paths and initializer
markers. This tests changed library bytes and external Python loading without
repacking. It **does not** prove every arbitrary future replacement is compatible,
or substitute for testing a genuinely rebuilt ABI-compatible library set. That
final maintainer validation and a normal non-administrator Windows check remain
explicit release-review requirements. No such Windows test was executed on this
Ubuntu preparation machine.
