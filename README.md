# LMU Telemetry Analyzer v0.3.0

A PySide6 desktop interface for DuckDB telemetry recordings, with reusable Matplotlib plots and a headless export mode.

**Unofficial, independent community application** for analyzing locally recorded
Le Mans Ultimate telemetry. It is not affiliated with or endorsed by the game's
developers or publishers. Game names identify compatibility; no game artwork,
logos, proprietary circuit layouts or game assets are distributed.

Original application code is **MIT-licensed**: see [LICENSE](LICENSE), copyright
(c) 2026 Batuhan Orhan. MIT does not replace the licenses of Python, Qt, PySide6,
Shiboken6 or other dependencies. Complete third-party texts and copyright notices
are in [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) and [licenses/](licenses/).

**Public binary release is currently blocked** pending the mandatory Windows and
LGPL reviews listed in [release status](docs/release/RELEASE_STATUS.md). Private Windows test builds may be downloaded from the private Actions workflow;
a successful private build is not approval for public distribution.

## Installation and offline use

For a cleared portable Windows release, download and extract the entire binary ZIP
into a writable folder, then launch `LMU-Telemetry-Analyzer-v0.3.0.exe`. Keep its
`_internal` directory beside it. There is no installer, Python installation,
administrator step, activation, telemetry upload or internet requirement. Select
your own local DuckDB recording using **Open telemetry**. Export to a writable
folder of your choice. Download the matching corresponding-source ZIP from the
same release page; see [source availability](docs/release/CORRESPONDING_SOURCE.md).

All analysis, visualization and export run completely offline. Installing Python
packages or preparing a release may require build-time downloads; running the
application does not. Ubuntu users can run from source as follows.

Install Python 3.12 or later, create a virtual environment, and install the dependencies:

```sh
python -m venv .venv
python -m pip install -r requirements.txt
```

Run these commands using that virtual environment (activate `.venv/bin/activate` on Ubuntu, or `.venv\Scripts\Activate.ps1` in Windows PowerShell):

```sh
python src/main.py
python src/main.py "path/to/recording.duckdb" --lap 2
python src/main.py "path/to/recording.duckdb" --no-show --lap 2 --output-dir plots
```

In the GUI, use **Open telemetry** to select a recording. The workspace has four analysis tabs:

- **Overview:** session timings, selectable lap consistency statistics and lap progression.
- **Driving:** continuous time delta at the top (shorter), ground speed, separate brake and throttle plots, and steering.
- **Powertrain:** separate engine RPM, gear and ground speed plots.
- **G-G Diagram:** timestamp-aligned lateral versus longitudinal acceleration.

Each telemetry tab has channel visibility checkboxes. Hiding a channel reclaims its row; only the bottom visible plot shows horizontal tick labels. Use **Time / Distance** to change the synchronized horizontal axis. Telemetry samples and the throttle filter are preserved. The selected lap uses vibrant solid traces; the reference uses light grey dashed traces, identified once above each plot group and in exported figures.

The sidebar has independent **Selected** and **Reference** lap controls. Selecting a lap in the session list also changes the selected control. The fastest completed timed lap is the default reference and remains marked **BEST**, with a persistent indication above the lap list. Choose any session lap as reference, including an incomplete lap, or disable **Compare laps** entirely. Both lap times and the selected-minus-reference total difference appear prominently. For incomplete laps or invalid recorded times, the total difference is unavailable; continuous delta still uses reliable common distance coverage. When comparison is disabled, reference overlays and continuous delta are disabled together.

**Session details** expands or collapses circuit, vehicle, class, session and driver metadata. Drag the main divider to resize the sidebar, or its vertical divider to allocate space between controls and the circuit map. On shorter screens the upper controls scroll while the map and cursor readout remain accessible.
Use the mouse wheel to zoom around the pointer and left/middle drag to pan horizontally. Click **Full lap** to restore the complete lap view on all telemetry plots, including after toolbar zoom. The Matplotlib toolbar also provides rectangle zoom, pan, Home reset and navigation history. Horizontal limits remain shared across telemetry plots in Time and Distance modes. The circuit map highlights the visible range in cyan, using the selected lap’s time-to-distance relation in Time mode. **Export displayed plots** saves the active tab as PNG, PDF or SVG, retaining the current zoom. Opening a new recording happens in a background thread; a failed load keeps the previous recording available.

Changing reference laps preserves the current telemetry zoom and cursor where the range still overlaps the new domain. Switching analysis tabs preserves zoom; Driving and Powertrain share horizontal limits in both directions. Full-lap reset restores both telemetry groups. G-G navigation remains independent, and changing the reference retains its current limits for the same selected lap. Changing the horizontal coordinate mode or selected lap restores the full view. Channel visibility changes preserve zoom.
The sidebar circuit map is reconstructed offline from GPS Latitude, GPS Longitude and Lap Dist on the fastest completed timed lap. It shows a fixed fastest-lap GPS trajectory with equal metre scaling, not circuit boundaries; changing the comparison reference does not rebuild this trajectory. Hover any telemetry plot to move the synchronized cursor and vehicle marker. Click near the trajectory to navigate the selected lap; the zoom moves if needed to reveal that position. In time mode the marker uses the selected lap's distance at that time. The S/F square marks the first valid GPS sample near the lap start, rather than an extrapolated crossing. Missing GPS or distance leaves gaps; recordings without a usable completed reference lap retain all telemetry controls with an unavailable-map message.

The **G-G diagram** analysis tab plots timestamp-aligned **G Force Lat** against **G Force Long**, in g, with equal axis scaling, zero lines and half-g grid lines. Selected-lap samples are cyan; **Compare laps** adds the chosen reference in translucent light grey. Use wheel zoom, left/middle drag pan, or its Matplotlib toolbar. **Reset G-G zoom** restores the full diagram. Exports use the active tab. Missing acceleration channels, unknown units or an empty lap leave an explanatory message and keep telemetry available.

Acceleration units come from database metadata, not channel names or sample magnitudes: declared `G` is retained and `m/s²` is divided by 9.80665. Both channels are configured at 10 Hz in the supplied JSON and recordings. Values retain their recorded signs. The footer reports direction checks against speed-derived forward acceleration and GPS-derived leftward acceleration. Newer Le Mans sessions verify positive longitudinal = acceleration and positive lateral = left. Older Spa/Imola sessions have weak alignment evidence and show **unverified**; no guessed sign changes, time shifts or outlier removal are applied. See `docs/beta-navigation-gg.txt` for validation and timestamp assumptions.

Sampled channels with explicit timestamps use them. Value-only channels assume a shared recording start and use the recorded GPS Time clock at their sampling frequency. Individual sensor phase/latency cannot be recovered from this format. No extrapolation, external layouts, map services or network access is used.

Throttle plots remove short gear-correlated dips and spikes. The throttle derivative threshold is fixed at 100 percentage points per second in the application, calculated from consecutive raw samples. There is no GUI editing control. A candidate must occur within 100 ms of an actual gear change and recover to within 2 percentage points of the preceding value (or cross it) within 300 ms. The preceding throttle value is held through the excursion; sustained changes and changes away from shifts remain. Raw database/extraction data is unchanged. GUI and headless plots use the same processing. Python callers can pass `throttle_derivative_threshold` to the plotting functions; `clean_throttle_blips` in `data_process.py` also exposes the timing and recovery parameters.

The legacy headless export retains its combined all-channel layout and fastest-lap delta reference. With `--no-show`, no Qt modules are imported and no window opens. Omitting the database in this mode uses the original default recording in `data/`. Omitting `--lap` selects the fastest completed timed lap, falling back to the first recorded lap.

## Session Overview

Opening a recording now defaults to **Overview**, before Driving, Powertrain and
G-G Diagram. It lists every recorded lap, official split-derived sector times,
recorded total and difference to the fastest valid completed lap. Toggle sector
values to individual differences; purple marks session best valid sectors, green
faster, red slower, and grey equal or unavailable. The best valid lap is highlighted.
Four summary cards show the fastest valid lap and lap number, theoretical best and
its difference to fastest, average/median lap time, and population standard deviation
with the selected-lap count. Statistical selection does not change the reference.

Use the **Include** checkbox on each eligible lap to control the mean, median and
population standard deviation. Valid completed timed laps are selected by default;
**Reset selection** restores that default. Selection changes affect statistics only,
leaving the fastest-lap reference, sector bests and theoretical best unchanged.
The progression graph shows included laps in cyan, excluded recorded times as grey
crosses, the fastest valid lap with a green ring and the selected mean as a dashed
amber line. Untimed laps have no graph point. Drag the divider between the table
and graph to adjust their sizes.

Double-click a sector cell (in either display mode) to compare that lap with the
fastest valid completed lap in **Driving**, in distance mode, zoomed to the recorded
sector. Driving and Powertrain share the zoom; the map highlights the sector in
purple. Double-click **Lap Time** to open the full-lap comparison instead.
Sector navigation requires reliable recorded sector crossings and native distance
coverage; unavailable navigation is explained in the cell tooltip. A missing sector
time does not prevent navigation when its actual recorded crossings are reliable.

Unavailable timings appear as `—`. The initial lap and incomplete or untimed laps
are excluded from session bests. Validity is inferred from positive recorded timing
and full lap boundaries because the recordings have no explicit validity flag.
Plot export remains available in the three plot tabs. See
[recording validation and assumptions](docs/session-overview-validation.md).

## Modules

- `src/main.py`: command-line arguments, application initialization and headless entry point.
- `src/data_extract.py`: read-only DuckDB extraction and the existing report/text export CLI. Re-exports the original lap helpers for compatibility.
- `src/data_process.py`: lap boundaries, lap times, per-channel time slicing and discrete gear preparation. Native channel samples and existing throttle filtering are preserved.
- `src/distance_process.py`: recorded-clock timestamp lookup and gap-aware lap-distance interpolation.
- `src/track_map.py`: GUI-independent local Cartesian reconstruction and reference trajectory lookup.
- `src/map_widget.py`: circuit panel, plot cursor, hover synchronization and map-click navigation.
- `src/gg_process.py`: acceleration unit conversion, timestamp pairing and physical sign diagnostics.
- `src/gg_plot.py`: Qt-independent G-G scatter figure, reference overlay and diagnostic footer.
- `src/version.py`: application version.
- `src/theme.py`: shared Qt/Matplotlib dark palette.
- `src/analysis_plot.py`: Qt-independent Driving/Powertrain rendering and compact channel layouts; consumes the existing processing functions.
- `src/lap_delta.py`: first forward crossing time interpolation and continuous spatial delta, including incomplete reference coverage.
- `src/plot_navigation.py`: wheel zoom, drag pan and full-view restoration.
- `src/data_plot.py`: creates Matplotlib Figure objects, updates supplied axes and exports figures. Imports neither Qt nor the GUI module.
- `src/gui.py`: file dialogs, background loading, metadata, lap selection and embedded `FigureCanvasQTAgg`/navigation toolbar. The former desktop `browse_laps` helper now lives here.

Modules exchange in-memory data through arguments and return values. No intermediate telemetry files are needed.

## Validation

```sh
python -m unittest discover -s tests -v
```

Qt tests use the offscreen platform. Tests cover sample boundaries, reported lap times, best-lap status, gear carry-forward, repeated plot updates, exports, background loading and failed loads. Additional tests exercise GPS projection, gaps, reference-lap selection, real Matplotlib mouse events in both axis modes, and all locally available recordings. See `docs/circuit-dashboard.txt` for reconstruction assumptions and `docs/interface-redesign.md` for the redesigned workspace validation.

Ubuntu needs the Qt platform's system libraries to display a native desktop window. Windows uses the same Python entry point and PySide6 backend.

## Portable Windows build and release preparation

Use Windows x64 and Python 3.12 in a clean virtual environment. Ubuntu source
operation remains supported; Windows binaries must be built/tested on Windows.
The manual **Windows private build and test** Actions workflow uses the isolated
virtualenv, runs regression tests, builds the one-directory app, runs normal frozen
smoke tests and includes licenses/notices and an inventory. If those checks pass,
it succeeds and supplies **LMU-v0.3.0-windows-x64-private-test** for personal testing.
Extract the entire artifact and launch its executable beside `_internal/`.

This workflow runs only in a private repository and rechecks privacy before artifact
upload. It does not evaluate public approval flags, create a GitHub Release or generate
public release ZIPs. Failed tests, packaging or required-notice checks still fail.
Private artifacts expire after 30 days; audit evidence is retained separately.
See the [short Windows testing guide and public licensing checklist](docs/release/WINDOWS_VALIDATION.md).

Local Windows build commands remain available:

```powershell
python -m venv .release-venv
.\.release-venv\Scripts\Activate.ps1
python -m pip install -r requirements-build.txt
python -m pip check
python scripts/fetch_release_sources.py
python -m unittest discover -s tests -v
python -m PyInstaller --clean --noconfirm packaging/windows.spec
python scripts/smoke_windows_build.py dist/LMU-Telemetry-Analyzer-v0.3.0/LMU-Telemetry-Analyzer-v0.3.0.exe
python scripts/prepare_release.py stage
```

Public distribution is a **separate** step. After the outstanding licensing/source
and replacement reviews are genuinely complete, the existing `check` and `package` commands in `scripts/prepare_release.py` enforce the final approvals and
inventory hash. They still refuse public ZIP generation while requirements are
unresolved. Do not change approval flags merely to obtain a private test build.
A cleared public package produces the binary ZIP, matching corresponding-source ZIP
and `SHA256SUMS.txt`; make all three durably available together only after approval.
See [release status](docs/release/RELEASE_STATUS.md) and
[source/replacement instructions](docs/release/CORRESPONDING_SOURCE.md).

The source archive deliberately includes source/build/test instructions; the binary
ZIP contains only the frozen runtime, required data/fonts, legal notices and release
evidence. No personal recordings, `data/config.json`, credentials, game assets,
virtual environment, IDE files or Git checkout are included. Tests generate only
disposable synthetic telemetry outside the bundle. Native libraries and plugins are
allowlisted, and new/unapproved Qt modules stop release preparation.

Users launch the entire extracted directory without Python or network access:

```powershell
& ".\LMU-Telemetry-Analyzer-v0.3.0.exe" "C:\Telemetry\recording.duckdb" --no-show --lap 2 --output-dir "C:\Telemetry\plots"
```

A frozen headless run requires an explicit external database path. Replacing
compatible LGPL-covered DLLs, bindings and Python support files does not require
repacking the executable. See the supplied instructions, ABI requirements and
validation limitations; one-directory packaging alone is not a compliance claim.

## Known limitations

* Lap validity is inferred when no explicit validity flag is recorded. Initial,
  incomplete and untimed laps and unavailable sectors retain their status.
* Sector navigation needs actual recorded crossings and reliable native distance
  coverage. Missing GPS/distance creates gaps; no circuit sections are invented.
* Clock phase/latency cannot be recovered from value-only channels. Acceleration
  direction checks may remain unverified on some recordings.
* The Linux preparation environment cannot validate the actual Windows native
  bundle, non-administrator use or a rebuilt-library replacement. These remain
  mandatory publication checks, not waived limitations.
* Qt needs the platform's desktop libraries on Ubuntu. The Windows release must
  carry its approved native dependencies; keep the full extracted directory intact.

The Driving tab includes a switchable **time delta to the chosen reference
lap** panel (the fastest completed lap by default). Red means behind, green means ahead; the horizontal line is zero.
Hover any telemetry plot or click the circuit map to inspect instantaneous delta
in seconds. Zoom and pan apply to the shared distance or selected-lap time axis.

Delta uses original `Lap Dist` samples and their timestamps, with elapsed time
referenced to each lap event. It interpolates time against distance on a common
1 metre grid, without resampling the distance signal in time. Chronological
first forward crossings retain stationary delays and reversal recovery; missing
measurements and clock gaps remain unavailable. A nearby forward departure can
connect the measured lap-start event (0 m, 0 s) to the first native sample.
Out laps do not receive that start anchor. Incomplete laps show only common
covered positions. Original telemetry remains unchanged.

The status bar reports the last covered delta, recorded lap-time difference,
its numerical discrepancy, and how far the covered endpoint precedes each
finish crossing in seconds. The last covered metre may precede the finish;
no track length or finish time is invented, extrapolated or corrected to match
the recorded lap time. At unavailable positions the cursor reports delta as
unavailable. All calculations run locally and require no network access.
