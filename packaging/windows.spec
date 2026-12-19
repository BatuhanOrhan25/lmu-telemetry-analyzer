# From repository root: python -m PyInstaller --clean --noconfirm packaging/windows.spec
from pathlib import Path
import importlib.util
import sys

from PyInstaller.utils.hooks import collect_dynamic_libs

project = Path(SPECPATH).resolve().parent
sys.path.insert(0, str(project / 'scripts'))
from release_support import APP_NAME, QT_BINDINGS, filter_qt_entries, record_analysis

pyside_location = Path(next(iter(importlib.util.find_spec('PySide6').submodule_search_locations)))
unused_qt = {file.name.split('.')[0] for file in pyside_location.glob('Qt*.*')}
unused_qt -= QT_BINDINGS

analysis = Analysis(
    [str(project / 'src' / 'main.py')],
    pathex=[str(project / 'src')],
    binaries=collect_dynamic_libs('duckdb'),
    datas=[],  # Application recordings/configuration are never bundled.
    hiddenimports=['_duckdb', 'matplotlib.backends.backend_qtagg',
                   'matplotlib.backends.backend_agg', 'matplotlib.backends.backend_pdf',
                   'matplotlib.backends.backend_svg'],
    hookspath=[str(project / 'packaging/hooks')],
    hooksconfig={'matplotlib': {'backends': ['Agg', 'QtAgg']}},
    runtime_hooks=[],
    excludes=['PyQt5', 'PyQt6', 'PySide2', 'tkinter', 'pytest', 'IPython',
              *['PySide6.' + name for name in sorted(unused_qt)]],
    # LGPL Python portions must also be replaceable, not embedded in PYZ.
    module_collection_mode={'PySide6': 'py', 'shiboken6': 'py'},
    noarchive=False,
)
analysis.binaries = filter_qt_entries(analysis.binaries)
analysis.datas = filter_qt_entries(analysis.datas)
analysis.datas = [entry for entry in analysis.datas
                 if '/sample_data/' not in entry[0].replace('\\', '/')]
# Preserve the Adobe companion license next to its AFM files even if a hook changes.
import matplotlib
mpl_data = Path(matplotlib.get_data_path())
readme = mpl_data / 'fonts/pdfcorefonts/readme.txt'
analysis.datas.append(('matplotlib/mpl-data/fonts/pdfcorefonts/readme.txt', str(readme), 'DATA'))
record_analysis(analysis, project / 'build/release-evidence/pyinstaller-provenance.json')

python_modules = PYZ(analysis.pure)
executable = EXE(
    python_modules, analysis.scripts, [], exclude_binaries=True,
    name=APP_NAME, debug=False, bootloader_ignore_signals=False,
    strip=False, upx=False, console=True, disable_windowed_traceback=False,
    uac_admin=False, uac_uiaccess=False,
    contents_directory='_internal',
)
portable = COLLECT(executable, analysis.binaries, analysis.datas,
                   strip=False, upx=False, name=APP_NAME)
