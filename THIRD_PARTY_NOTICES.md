# Third-party notices

The MIT License in `LICENSE` applies to original LMU Telemetry Analyzer code only.
Third-party code, native libraries, plugins, fonts and data retain their own licenses,
copyrights, attribution requirements and warranty disclaimers. MIT does not replace them.

## Selected Qt route

Qt Core/Gui/Widgets and SVG, PySide6 Essentials and Shiboken6 are used under the
LGPLv3 option, subject to the complete terms in [LGPL-3.0](licenses/LGPL-3.0.txt)
and its incorporated [GPL-3.0](licenses/GPL-3.0.txt). Copyright notices from upstream
are preserved in `licenses/qt-upstream/`, including source headers and attribution
metadata. The exact corresponding-source archives must accompany each binary release;
see [source and replacement instructions](docs/release/CORRESPONDING_SOURCE.md).
No restriction is imposed on modifying these libraries or reverse engineering for
debugging modifications to them. No warranty is provided by the original authors.

The GPLv3 text is included because LGPLv3 incorporates it; this does not relicense
our application as GPL. GPL-only Qt add-ons are not selected for the binary bundle.
The source archives may contain GPL tools/tests/examples not bundled as executables.
Qt's own third-party components retain their separate licenses.

## Snapshot and binary-specific notices

This checked-in inventory was generated from the Ubuntu development environment.
It is evidence about those installed distributions, **not approval of a Windows binary**.
The Windows workflow regenerates this file and the complete `licenses/third-party/`
tree from its exact installed distributions. It also records per-file hashes,
PyInstaller source provenance, PE imports and a mandatory native/font/asset review.
A package license classifier alone is not a licensing determination.

| Distribution | Version | Scope | License metadata (not a substitute for full text) | Preserved notices |
| --- | --- | --- | --- | --- |
| altgraph | 0.17.5 | Build tool / bootloader | MIT | [1 complete files](licenses/third-party/altgraph-0.17.5) |
| contourpy | 1.4.0 | Runtime or transitive runtime | BSD-3-Clause | [1 complete files](licenses/third-party/contourpy-1.4.0) |
| cycler | 0.12.1 | Runtime or transitive runtime | Copyright (c) 2015, matplotlib project | [1 complete files](licenses/third-party/cycler-0.12.1) |
| duckdb | 2.0.1 | Runtime or transitive runtime | See upstream source notices; review required | [2 complete files](licenses/third-party/duckdb-2.0.1) |
| fonttools | 4.69.1 | Runtime or transitive runtime | MIT | [2 complete files](licenses/third-party/fonttools-4.69.1) |
| kiwisolver | 1.5.1 | Runtime or transitive runtime | ========================= | [1 complete files](licenses/third-party/kiwisolver-1.5.1) |
| matplotlib | 3.11.2 | Runtime or transitive runtime | License agreement for matplotlib versions 1.3.0 and later | [4 complete files](licenses/third-party/matplotlib-3.11.2) |
| numpy | 2.5.5 | Runtime or transitive runtime | BSD-3-Clause AND 0BSD AND MIT AND Zlib AND CC0-1.0 | [20 complete files](licenses/third-party/numpy-2.5.5) |
| packaging | 26.4 | Runtime or transitive runtime | Apache-2.0 OR BSD-2-Clause | [3 complete files](licenses/third-party/packaging-26.4) |
| pandas | 3.1.1 | Runtime or transitive runtime | BSD-3-Clause | [19 complete files](licenses/third-party/pandas-3.1.1) |
| pillow | 13.0.0 | Runtime or transitive runtime | MIT-CMU | [1 complete files](licenses/third-party/pillow-13.0.0) |
| pyinstaller | 6.22.3 | Build tool / bootloader | See complete upstream text and metadata | [1 complete files](licenses/third-party/pyinstaller-6.22.3) |
| pyinstaller-hooks-contrib | 2026.10 | Build tool / bootloader | See upstream source notices; review required | [1 complete files](licenses/third-party/pyinstaller-hooks-contrib-2026.10) |
| pyparsing | 3.3.3 | Runtime or transitive runtime | MIT | [1 complete files](licenses/third-party/pyparsing-3.3.3) |
| PySide6_Essentials | 6.12.0 | Runtime or transitive runtime | LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only | Qt upstream source notices + LGPL/GPL texts; wheel omits license files |
| python-dateutil | 4.0.0 | Runtime or transitive runtime | BSD-3-Clause | [2 complete files](licenses/third-party/python-dateutil-4.0.0) |
| setuptools | 84.2.1 | Build tool / bootloader | MIT | [17 complete files](licenses/third-party/setuptools-84.2.1) |
| shiboken6 | 6.12.0 | Runtime or transitive runtime | LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only | Qt upstream source notices + LGPL/GPL texts; wheel omits license files |
| tzdata | 2026.6 | Runtime or transitive runtime | Apache-2.0 | [2 complete files](licenses/third-party/tzdata-2026.6) |

## Native code, fonts and assets

* Matplotlib includes its license and the DejaVu and STIX font licenses. PDF core
  AFM metrics retain Adobe copyright notices and their unmodified companion readme.
  The main Matplotlib license also includes the complete BaKoMa and Last Resort
  terms. Font/icon file hashes and the actual Windows asset set still require review.
* Pillow's complete license includes notices for bundled codec/native components;
  the actual Windows wheel contents must still be matched to that notice set.
* NumPy/Pandas, ContourPy, Kiwi and DuckDB include vendored code with additional
  licenses. All installed legal files are retained, not just the top-level label.
  Windows OpenBLAS/compiler runtime DLLs must be matched to applicable notices.
* CPython and its bundled libraries, Windows VC runtime redistributables, Qt's
  native third parties and optional graphics DLLs require explicit per-artifact
  provenance and redistribution review. System libraries that are not distributed
  are distinguished from DLLs copied into the application.
* PyInstaller's bootloader exception permits distributing an application under its
  own license while retaining dependency obligations. Its complete COPYING file
  and the hook project's license are included as build provenance.
* No external fonts, game artwork, logos, proprietary circuit layouts or online map
  assets are intentionally added. OS-installed fonts are not copied into the bundle.

**Publication is blocked** while `docs/release/RELEASE_STATUS.md` lists unresolved
mandatory checks. Read `licenses/third-party/dependency-inventory.json` for original
metadata, file paths and SHA-256 hashes; complete license text files remain unmodified.
