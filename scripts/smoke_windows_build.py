"""Test the frozen Windows app using disposable, synthetic external telemetry."""

import ctypes
from ctypes import wintypes
import os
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
            connection.execute(f'INSERT INTO {identifier(name)} SELECT 100.0 FROM range(400)')
            connection.execute('INSERT INTO channelsList VALUES (?, 50, ?)',
                               [name, '%' if name.endswith('Pos') else ''])
        for name in EVENTS:
            connection.execute(f'CREATE TABLE {identifier(name)} (ts DOUBLE, value DOUBLE)')
            connection.execute('INSERT INTO eventsList VALUES (?, ?)', [name, ''])
        for name, rows in {
            'Lap': [(100, 0), (102, 1), (104, 2), (106, 3)],
            'Lap Time': [(102, 2), (104, 1.9), (106, 1.8)],
            'Gear': [(100, 1), (101, 2), (103, 3), (105, 4)],
        }.items():
            connection.executemany(f'INSERT INTO {identifier(name)} VALUES (?, ?)', rows)


def has_loaded_window(filename):
    """The GUI sets this title only after a successful recording load."""
    user32 = ctypes.WinDLL('user32', use_last_error=True)
    callback_type = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    user32.EnumWindows.argtypes = [callback_type, wintypes.LPARAM]
    user32.EnumWindows.restype = wintypes.BOOL
    user32.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
    user32.GetWindowTextW.restype = ctypes.c_int
    found = False

    @callback_type
    def inspect_window(hwnd, _):
        nonlocal found
        title = ctypes.create_unicode_buffer(2048)
        user32.GetWindowTextW(hwnd, title, len(title))
        if title.value.startswith('LMU Telemetry Analyzer') and filename in title.value:
            found = True
        return True

    user32.EnumWindows(inspect_window, 0)
    return found


def smoke_test(executable):
    if sys.platform != 'win32':
        raise RuntimeError('The frozen executable smoke test must run on Windows')
    with tempfile.TemporaryDirectory(prefix='lmu-alpha-') as folder:
        root = Path(folder)
        app_dir = root / 'Standalone app'
        app_dir.mkdir()
        executable = Path(shutil.copy2(executable, app_dir))
        external = root / 'External telemetry'
        external.mkdir()
        database = external / 'synthetic telemetry.duckdb'
        create_recording(database)
        output = external / 'Exported plots'
        env = dict(os.environ)
        for name in ('PYTHONPATH', 'PYTHONHOME', 'QT_PLUGIN_PATH', 'QT_QPA_PLATFORM', 'MPLBACKEND'):
            env.pop(name, None)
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
                    if has_loaded_window(database.name):
                        print('Frozen Qt window and external recording load passed')
                        break
                    time.sleep(0.25)
                else:
                    raise RuntimeError('Frozen GUI did not display the loaded recording in 90 seconds')
            finally:
                if process.poll() is None:
                    # One-file apps have a bootloader and child process; stop only this tree.
                    subprocess.run(['taskkill', '/PID', str(process.pid), '/T', '/F'],
                                   check=False, capture_output=True)
                process.wait(timeout=15)
                log.flush()
                print((root / 'gui.log').read_text(encoding='utf-8', errors='replace'))


if __name__ == '__main__':
    if len(sys.argv) != 2:
        raise SystemExit('Usage: python scripts/smoke_windows_build.py path/to/application.exe')
    smoke_test(Path(sys.argv[1]).resolve(strict=True))
