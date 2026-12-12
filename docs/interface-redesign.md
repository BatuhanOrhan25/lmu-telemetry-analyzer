# Analysis workspace redesign — v0.2.0-beta

## Interface

The desktop workspace now separates Driving (delta, speed, brake, throttle,
steering), Powertrain (RPM, gear, speed), and G-G Diagram. Brake and throttle
remain separate. Delta is the first Driving row at 62% of a normal row's height.
Each telemetry group has visibility checkboxes, a Full lap button, one compact
selected/reference legend with lap times, and horizontal labels only below the
last visible channel. Hidden rows are reclaimed. Selected traces are solid in
the existing channel colors at 1.2 pt; reference traces are light grey dashed.

The sidebar offers independent selected/reference selectors and a synchronized
selected-lap list. Reference defaults to the fastest completed timed lap, whose
BEST label remains in the list, selectors and persistent session-lap heading.
Lap times and signed selected-minus-reference total difference remain visible
when comparison is enabled. Turning comparison off removes every reference
trace and makes continuous delta unavailable. An incomplete lap can occupy
either role; common covered delta remains available but total delta is marked
unavailable. Zero/invalid recorded lap times also produce an unavailable total.

Metadata collapses. Horizontal and vertical splitters resize the sidebar and
map allocation. Upper controls scroll on shorter windows, keeping the map and
cursor position/elapsed time/instantaneous delta readout accessible below.
The GPS trajectory remains the existing fixed fastest-lap reconstruction; its
label and tooltip distinguish it from the selectable comparison reference.

## Processing and navigation

`analysis_plot.py` contains Qt-independent grouped renderers and channel layout;
`gui.py` owns controls, canvases and synchronization. Existing native telemetry,
throttle filtering, gear preparation, distance interpolation, GPS reconstruction
and G-G calculations are retained. The continuous delta calculation is reused
with the chosen reference; its former completed-reference guard now allows
incomplete-reference coverage. No interpolation formula or source sample is
changed, and recorded finish-time discrepancies are still reported.

Axes and canvases stay alive across recording/lap changes, retaining toolbar
connections. Driving and Powertrain share horizontal limits in both directions.
Switching tabs preserves zoom and cursors. Reference changes and comparison
toggles preserve zoom/cursor when the selected lap and coordinate mode are
unchanged and the horizontal range still overlaps the new domain. Full lap
restores the current complete domain and original vertical limits in both
groups. Changing selected lap, coordinate mode or recording restores full view.
G-G zoom stays independent and is preserved on reference changes for the same
selected lap. Hidden tabs defer canvas rendering until shown.

Exports use the active tab and preserve visibility/zoom, with lap labels and
times in the telemetry legend. PNG, PDF and SVG remain supported. The existing
headless combined export and its fastest-lap reference remain available.
No dependencies, online services or telemetry mutations were introduced.

## Validation

Ubuntu, Python 3.12, PySide6/Matplotlib with Qt's offscreen platform:

- All 33 tests pass, run in groups (22 core/GUI/map, 10 workspace/navigation/G-G,
  and the all-recording integration test).
- The integration test opens all 13 local DuckDB recordings and exercises every
  lap's plotted native inputs, comparison and horizontal modes.
- New Spa workspace tests compare lap 2 against lap 1 (neither is the fastest),
  verify reference values in both telemetry groups and G-G, compare the displayed
  delta directly to the existing calculation, and check total difference.
- Tests cover independent selectors/list synchronization, persistent BEST status,
  incomplete selected/reference laps, comparison disabled, stationary/source
  preservation regressions, channel visibility/reclaimed rows, bottom-only axis
  labels and delta's shorter height.
- Real Matplotlib wheel, drag, toolbar zoom/pan, reset, cursor hover and circuit
  map clicks remain tested. Reference changes and switching tabs preserve zoom;
  Powertrain hover moves cursors on all eight axes and updates the map/delta.
- Active-tab PNG/PDF/SVG exports pass. Driving/Powertrain screenshots were visually
  inspected at 1600×1050, plus the Driving workspace at 1280×800; expanding
  metadata at the smaller size does not force the window to grow.
- `git diff --check` passes. Existing uncommitted changes were preserved; no commit
  was created.

Windows runtime/frozen-executable validation was not available in this Ubuntu
session. The implementation continues to use the existing cross-platform
PySide6/Matplotlib/NumPy stack. Visibility choices and splitter positions are
session-local, and the map remains a fixed fastest-lap trajectory. Changing the
selected lap or horizontal mode intentionally resets zoom rather than converting
coordinates between different laps or axis units.
