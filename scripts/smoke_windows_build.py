"""Test the frozen Windows app using disposable, synthetic external telemetry."""

import ctypes
from ctypes import wintypes
import os
import json
import hashlib
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
from data_extract import CHANNELS, EVENTS, identifier
import duckdb


def create_recording(path):
    """Generate the same table structure extraction expects, with no personal data."""
    with duckdb.connect(str(path)) as connection:
        connection.execute('CREATE TABLE metadata (key VARCHAR, value VARCHAR)')
        connection.executemany('INSERT INTO metadata VALUES (?, ?)', [
            ('TrackName', 'Synthetic test circuit'), ('CarName', 'Synthetic vehicle'),
            ('SessionType', 'Test'),
        ])
        connection.execute('CREATE TABLE channelsList (name VARCHAR, frequency DOUBLE, unit VARCHAR)')
        connection.execute('CREATE TABLE eventsList (name VARCHAR, unit VARCHAR)')
        connection.execute('CREATE TABLE "GPS Time" (value DOUBLE)')
        connection.execute('INSERT INTO "GPS Time" SELECT 100 + range / 100.0 FROM range(800)')
        connection.execute("INSERT INTO channelsList VALUES ('GPS Time', 100, 's')")
        for name in CHANNELS:
            connection.execute(f'CREATE TABLE {identifier(name)} (value DOUBLE)')
            expression = {'Lap Dist': '(range % 100) * 2.0', 'GPS Latitude': '51.0 + 0.001 * sin(range * 2 * pi() / 100)', 'GPS Longitude': '5.0 + 0.001 * cos(range * 2 * pi() / 100)'}.get(name, '100.0')
            connection.execute(f'INSERT INTO {identifier(name)} SELECT {expression} FROM range(400)')
            connection.execute('INSERT INTO channelsList VALUES (?, 50, ?)',
                               [name, '%' if name.endswith('Pos') else ''])
        for name in EVENTS:
            connection.execute(f'CREATE TABLE {identifier(name)} (ts DOUBLE, value DOUBLE)')
            connection.execute('INSERT INTO eventsList VALUES (?, ?)', [name, ''])
        for name, rows in {
            'Lap': [(100, 0), (102, 1), (104, 2), (106, 3)],
            'Lap Time': [(100, 0), (102, 2)],
            'Current Sector': [(start + offset, state) for start in (100, 102, 104, 106) for offset, state in ((0, 1), (.5, 2), (1.25, 0))],
            'Current Sector1': [(100, 0), (102.5, .5), (104.5, .5), (106.5, .5)],
            'Current Sector2': [(100, 0), (103.25, 1.25), (105.25, 1.25), (107.25, 1.25)],
            'Last Sector1': [(100, 0), (104, .5)],
            'Last Sector2': [(100, 0), (104, 1.25)],
            'Gear': [(100, 1), (101, 2), (103, 3), (105, 4)],
        }.items():
            connection.executemany(f'INSERT INTO {identifier(name)} VALUES (?, ?)', rows)


def has_loaded_window(filename, pid):
    """The GUI sets this title only after a successful recording load."""
    user32 = ctypes.WinDLL('user32', use_last_error=True)
    callback_type = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    user32.EnumWindows.argtypes = [callback_type, wintypes.LPARAM]
    user32.EnumWindows.restype = wintypes.BOOL
    user32.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
    user32.GetWindowTextW.restype = ctypes.c_int
    user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
    found = False

    @callback_type
    def inspect_window(hwnd, _):
        nonlocal found
        owner = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(owner))
        if owner.value != pid:
            return True
        title = ctypes.create_unicode_buffer(2048)
        user32.GetWindowTextW(hwnd, title, len(title))
        if title.value.startswith('LMU Telemetry Analyzer') and filename in title.value:
            found = True
        return True

    user32.EnumWindows(inspect_window, 0)
    return found


def loaded_module_paths(pid):
    """Inspect loaded module paths in the tested process, not the build interpreter."""
    import ctypes as api
    kernel = api.WinDLL('kernel32', use_last_error=True)
    psapi = api.WinDLL('psapi', use_last_error=True)
    kernel.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    kernel.OpenProcess.restype = wintypes.HANDLE
    kernel.CloseHandle.argtypes = [wintypes.HANDLE]
    psapi.EnumProcessModulesEx.argtypes = [wintypes.HANDLE, api.POINTER(wintypes.HMODULE), wintypes.DWORD, api.POINTER(wintypes.DWORD), wintypes.DWORD]
    psapi.GetModuleFileNameExW.argtypes = [wintypes.HANDLE, wintypes.HMODULE, wintypes.LPWSTR, wintypes.DWORD]
    handle = kernel.OpenProcess(0x0400 | 0x0010, False, pid)
    if not handle:
        raise api.WinError(api.get_last_error())
    try:
        modules = (wintypes.HMODULE * 2048)()
        needed = wintypes.DWORD()
        if not psapi.EnumProcessModulesEx(handle, modules, api.sizeof(modules), api.byref(needed), 3):
            raise api.WinError(api.get_last_error())
        if needed.value > api.sizeof(modules):
            raise RuntimeError('Loaded module inventory exceeds buffer')
        paths = []
        for module in modules[:needed.value // api.sizeof(wintypes.HMODULE)]:
            text = api.create_unicode_buffer(32768)
            if psapi.GetModuleFileNameExW(handle, module, text, len(text)):
                paths.append(Path(text.value))
        return paths
    finally:
        kernel.CloseHandle(handle)


def smoke_test(executable, replacement=False):
    if sys.platform != 'win32':
        raise RuntimeError('The frozen executable smoke test must run on Windows')
    with tempfile.TemporaryDirectory(prefix='lmu-alpha-') as folder:
        root = Path(folder)
        app_dir = root / 'Standalone app'
        shutil.copytree(executable.parent, app_dir)
        executable = app_dir / executable.name
        if not (app_dir / '_internal').is_dir():
            raise RuntimeError('Portable release must contain the complete one-directory bundle')
        modified = []
        if replacement:
            patterns = ('Qt6Core.dll', 'QtCore.pyd', '*shiboken*.dll', 'Shiboken.pyd', '*pyside6*.dll')
            for pattern in patterns:
                matches = list((app_dir / '_internal').rglob(pattern))
                if not matches:
                    raise RuntimeError(f'Missing replaceable library: {pattern}')
                for library in matches:
                    original = hashlib.sha256(library.read_bytes()).hexdigest()
                    with library.open('ab') as stream:
                        stream.write(b'LMU LGPL replacement probe: harmless PE overlay\n')
                    modified.append((library, original))
            for package in ('PySide6', 'shiboken6'):
                init = app_dir / '_internal' / package / '__init__.py'
                if not init.is_file():
                    raise RuntimeError(f'{package} Python code is not external/replaceable')
                with init.open('a', encoding='utf-8') as stream:
                    stream.write("\nfrom pathlib import Path as _ReplacementPath\n_ReplacementPath(__file__).with_name('.replacement-probe').write_text('loaded')\n")
        external = root / 'External telemetry'
        external.mkdir()
        database = external / 'synthetic telemetry.duckdb'
        create_recording(database)
        output = external / 'Exported plots'
        env = dict(os.environ)
        for name in ('PYTHONPATH', 'PYTHONHOME', 'QT_PLUGIN_PATH', 'QT_QPA_PLATFORM', 'MPLBACKEND'):
            env.pop(name, None)
        env['PYTHONNOUSERSITE'] = '1'
        env['PATH'] = os.path.join(os.environ.get('SystemRoot', 'C:\\Windows'), 'System32')
        result = subprocess.run(
            [str(executable), str(database), '--no-show', '--lap', '2', '--output-dir', str(output)],
            cwd=root, env=env, capture_output=True, text=True, timeout=120,
        )
        if result.returncode:
            raise RuntimeError(f'Frozen export failed:\n{result.stdout}\n{result.stderr}')
        png = output / 'synthetic telemetry_lap2_inputs.png'
        if not png.is_file() or png.read_bytes()[:8] != b'\x89PNG\r\n\x1a\n':
            raise RuntimeError('Frozen export did not produce a PNG')
        print('Frozen headless extraction, processing and PNG export passed')
        with (root / 'gui.log').open('w', encoding='utf-8') as log:
            process = subprocess.Popen([str(executable), str(database), '--lap', '2'],
                                       cwd=root, env=env, stdout=log, stderr=log)
            try:
                deadline = time.monotonic() + 90
                while time.monotonic() < deadline:
                    if process.poll() is not None:
                        raise RuntimeError('Frozen GUI exited before loading telemetry')
                    if has_loaded_window(database.name, process.pid):
                        paths = loaded_module_paths(process.pid)
                        bundled = [path for path in paths if path.is_relative_to(app_dir)]
                        for name in (f'python{sys.version_info.major}{sys.version_info.minor}.dll', 'Qt6Core.dll'):
                            if not any(path.name.lower() == name.lower() for path in bundled):
                                raise RuntimeError(f'Portable runtime did not load {name} from its own directory')
                        if replacement:
                            loaded = {str(path.resolve()).lower() for path in paths}
                            for library, original_hash in modified:
                                if str(library.resolve()).lower() not in loaded:
                                    raise RuntimeError(f'Replacement was not loaded from the bundle: {library.name}')
                                if hashlib.sha256(library.read_bytes()).hexdigest() == original_hash:
                                    raise RuntimeError('Replacement probe did not change the DLL bytes')
                            for package in ('PySide6', 'shiboken6'):
                                if not (app_dir / '_internal' / package / '.replacement-probe').is_file():
                                    raise RuntimeError(f'{package} replacement Python code was not executed')
                        evidence = {
                            'platform': sys.platform, 'directory_copy': True,
                            'headless_export': True, 'gui_load': True,
                            'replacement_probe': replacement,
                            'account_is_administrator': bool(ctypes.WinDLL('shell32').IsUserAnAdmin()),
                            'modified_libraries_loaded': [p.name for p, _ in modified],
                            'loaded_bundled_modules': sorted(str(p.relative_to(app_dir)).replace('\\', '/') for p in paths if p.is_relative_to(app_dir)),
                            'limitation': 'PE overlays and external Python edits verify replaceability without repacking. ABI-compatible rebuilt Qt/library substitution still requires maintainer validation; CI user may have administrator privileges.'
                        }
                        report = Path('build/release-evidence') / ('replacement-smoke.json' if replacement else 'portable-smoke.json')
                        report.parent.mkdir(parents=True, exist_ok=True)
                        report.write_text(json.dumps(evidence, indent=2) + '\n', encoding='utf-8')
                        print('Frozen Qt window and external recording load passed')
                        break
                    time.sleep(0.25)
                else:
                    raise RuntimeError('Frozen GUI did not display the loaded recording in 90 seconds')
            finally:
                if process.poll() is None:
                    # Stop only the disposable test process tree.
                    subprocess.run(['taskkill', '/PID', str(process.pid), '/T', '/F'],
                                   check=False, capture_output=True)
                process.wait(timeout=15)
                log.flush()
                print((root / 'gui.log').read_text(encoding='utf-8', errors='replace'))


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('executable', type=Path)
    parser.add_argument('--replacement', action='store_true')
    args = parser.parse_args()
    smoke_test(args.executable.resolve(strict=True), args.replacement)
