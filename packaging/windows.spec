# Build from the repository root: python -m PyInstaller --clean --noconfirm packaging/windows.spec
from pathlib import Path

from PyInstaller.utils.hooks import collect_dynamic_libs

project = Path(SPECPATH).resolve().parent

analysis = Analysis(
    [str(project / 'src' / 'main.py')],
    pathex=[str(project / 'src')],
    binaries=collect_dynamic_libs('duckdb'),
    # No application data/config files are required. Never collect the data directory.
    datas=[],
    hiddenimports=[
        '_duckdb',
        'matplotlib.backends.backend_qtagg',
        'matplotlib.backends.backend_agg',
        'matplotlib.backends.backend_pdf',
        'matplotlib.backends.backend_svg',
    ],
    hookspath=[],
    hooksconfig={'matplotlib': {'backends': ['Agg', 'QtAgg']}},
    runtime_hooks=[],
    excludes=['PyQt5', 'PyQt6', 'PySide2', 'tkinter'],
    noarchive=False,
)
python_modules = PYZ(analysis.pure)
executable = EXE(
    python_modules,
    analysis.scripts,
    analysis.binaries,
    analysis.datas,
    [],
    name='LMU-Telemetry-Analyzer-v0.1.0-alpha',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=True,
    disable_windowed_traceback=False,
)
