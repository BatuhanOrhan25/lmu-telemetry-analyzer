"""Capture release-validation output without hiding a failed command's exit status."""
import argparse
from datetime import datetime, timezone
import json
import importlib.metadata as metadata
import os
from pathlib import Path
import subprocess
import sys
import time

STEPS = {'source-fetch', 'regression', 'pyinstaller-build', 'portable-smoke',
         'replacement-smoke', 'prestage-inspect', 'stage', 'publication-gate'}
PYTHON_COMMANDS = {'python', 'python.exe', 'python3', 'python3.exe'}


def resolve_command(command):
    """Do not ask Windows/PATH to select a Python interpreter a second time."""
    command = [os.fspath(argument) for argument in command]
    if command and command[0].lower() in PYTHON_COMMANDS:
        command[0] = sys.executable
    return command


def interpreter_matches():
    expected = os.environ.get('LMU_PYTHON')
    # Do not resolve symlinks: that can turn a POSIX virtualenv path into base Python.
    return not expected or (os.path.normcase(os.path.abspath(expected)) ==
                            os.path.normcase(os.path.abspath(sys.executable))
                            and sys.prefix != sys.base_prefix)


def write_python_diagnostics(evidence):
    """Record the interpreter and package versions using only the standard library."""
    packages = {dist.metadata['Name']: dist.version for dist in metadata.distributions()}
    required = ('numpy', 'pandas', 'duckdb', 'PySide6-Essentials', 'shiboken6', 'PyInstaller')
    normalize = lambda name: name.lower().replace('_', '-')
    available = {normalize(name) for name in packages}
    missing = [name for name in required if normalize(name) not in available]
    report = {'executable': sys.executable, 'prefix': sys.prefix, 'base_prefix': sys.base_prefix,
              'expected_executable': os.environ.get('LMU_PYTHON'),
              'interpreter_matches': interpreter_matches(), 'missing_dependencies': missing,
              'packages': dict(sorted(packages.items(), key=lambda item: item[0].lower()))}
    evidence.mkdir(parents=True, exist_ok=True)
    (evidence / 'python-environment.json').write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
    print(f'Python executable: {sys.executable}', flush=True)
    print(f'Environment prefix: {sys.prefix}', flush=True)
    print(f'Base Python prefix: {sys.base_prefix}', flush=True)
    print(f'Expected executable: {report["expected_executable"]}', flush=True)
    for name, version in report['packages'].items():
        print(f'  {name}=={version}', flush=True)
    if not report['interpreter_matches'] or missing:
        print(f'Python environment validation failed; missing dependencies: {missing}', file=sys.stderr)
        return 1
    return 0


def run_step(name, command, evidence):
    if name not in STEPS or not command:
        raise ValueError('Unknown validation step or empty command')
    command = resolve_command(command)
    evidence.mkdir(parents=True, exist_ok=True)
    started = datetime.now(timezone.utc).isoformat()
    clock = time.monotonic()
    log_file = evidence / f'{name}.log'
    code = 127
    with log_file.open('w', encoding='utf-8') as log:
        header = (f'Python executable: {sys.executable}\nEnvironment prefix: {sys.prefix}\n'
                  f'Base Python prefix: {sys.base_prefix}\nCommand executable: {command[0]}\n')
        log.write(header)
        print(header, end='', flush=True)
        try:
            if not interpreter_matches():
                raise OSError('Validation wrapper is not running under the expected LMU_PYTHON virtual environment')
            with subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                  text=True, encoding='utf-8', errors='replace') as process:
                for line in process.stdout:
                    log.write(line)
                    log.flush()
                    print(line, end='', flush=True)
                code = process.wait()
        except OSError as error:
            log.write(f'Unable to execute validation command: {error}\n')
            print(f'Unable to execute validation command: {error}', file=sys.stderr)
    report_file = evidence / 'validation-steps.json'
    report = json.loads(report_file.read_text(encoding='utf-8')) if report_file.exists() else {}
    report[name] = {'started_utc': started, 'duration_seconds': round(time.monotonic()-clock, 3),
                    'exit_code': code, 'passed': code == 0, 'log': log_file.name,
                    'python_executable': sys.executable, 'python_prefix': sys.prefix,
                    'command_executable': command[0]}
    report_file.write_text(json.dumps(report, indent=2, sort_keys=True) + '\n', encoding='utf-8')
    return code


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('name', choices=sorted(STEPS | {'diagnostics'}))
    parser.add_argument('--evidence', type=Path, default=Path('build/release-evidence'))
    parser.add_argument('command', nargs=argparse.REMAINDER)
    args = parser.parse_args()
    if args.name == 'diagnostics':
        raise SystemExit(write_python_diagnostics(args.evidence))
    command = args.command[1:] if args.command[:1] == ['--'] else args.command
    raise SystemExit(run_step(args.name, command, args.evidence))
