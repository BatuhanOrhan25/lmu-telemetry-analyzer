# LMU Telemetry Analyzer

A PySide6 desktop interface for DuckDB telemetry recordings, with reusable Matplotlib plots and a headless export mode.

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

In the GUI, use **Open telemetry** to select a recording. Circuit, vehicle, class, session and driver information appear when present. Select a lap in the left panel; the fastest completed timed lap is highlighted and selected initially. Out laps and incomplete laps remain available. The plots show brake, throttle, steering, and combined RPM/gear against lap-relative time.

The Matplotlib toolbar provides zoom, pan, home and navigation history. **Export displayed plots** saves PNG, PDF or SVG, retaining the current zoom. Opening a new recording happens in a background thread; a failed load keeps the previous recording available.

Toggle **Compare with best lap** to overlay the fastest completed timed lap on every telemetry plot, including gear. The selected lap uses colored solid lines; the best lap uses black dashed lines. Both start at elapsed time zero, with no distance interpolation. The comparison follows lap selection and is included in exports. Selecting the best lap shows only one set of traces; the button is disabled when no best lap is available.

Throttle plots remove short gear-correlated dips and spikes. The **Throttle derivative threshold** control defaults to 500 percentage points per second, calculated from consecutive raw samples. A candidate must occur within 100 ms of an actual gear change and recover to within 2 percentage points of the preceding value (or cross it) within 300 ms. The preceding throttle value is held through the excursion; sustained changes and changes away from shifts remain. Raw database/extraction data is unchanged. GUI and headless plots use the same processing. Python callers can pass `throttle_derivative_threshold` to the plotting functions; `clean_throttle_blips` in `data_process.py` also exposes the timing and recovery parameters.

With `--no-show`, no Qt modules are imported and no window opens. Omitting the database in this mode uses the original default recording in `data/`. Omitting `--lap` selects the fastest completed timed lap, falling back to the first recorded lap.

## Modules

- `src/main.py`: command-line arguments, application initialization and headless entry point.
- `src/data_extract.py`: read-only DuckDB extraction and the existing report/text export CLI. Re-exports the original lap helpers for compatibility.
- `src/data_process.py`: lap boundaries, lap times, per-channel time slicing and discrete gear preparation. Sampling-frequency timestamps and existing lap calculations are preserved; no distance interpolation is performed.
- `src/data_plot.py`: creates Matplotlib Figure objects, updates supplied axes and exports figures. Imports neither Qt nor the GUI module.
- `src/gui.py`: file dialogs, background loading, metadata, lap selection and embedded `FigureCanvasQTAgg`/navigation toolbar. The former desktop `browse_laps` helper now lives here.

Modules exchange in-memory data through arguments and return values. No intermediate telemetry files are needed.

## Validation

```sh
python -m unittest discover -s tests -v
```

Qt tests use the offscreen platform. Tests cover sample boundaries, reported lap times, best-lap status, gear carry-forward, repeated plot updates, exports, background loading and failed loads.

Ubuntu needs the Qt platform's system libraries to display a native desktop window. Windows uses the same Python entry point and PySide6 backend. This layout supports future PyInstaller packaging, but executable packaging and validation on Windows are not included yet.
