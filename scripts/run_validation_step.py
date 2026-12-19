"""Capture release-validation output without hiding a failed command's exit status."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import subprocess
import sys
import time

STEPS = {'source-fetch', 'regression', 'pyinstaller-build', 'portable-smoke',
         'replacement-smoke', 'prestage-inspect', 'stage', 'publication-gate'}


def run_step(name, command, evidence):
    if name not in STEPS or not command:
        raise ValueError('Unknown validation step or empty command')
    evidence.mkdir(parents=True, exist_ok=True)
    started = datetime.now(timezone.utc).isoformat()
    clock = time.monotonic()
    log_file = evidence / f'{name}.log'
    code = 127
    with log_file.open('w', encoding='utf-8') as log:
        try:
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
                    'exit_code': code, 'passed': code == 0, 'log': log_file.name}
    report_file.write_text(json.dumps(report, indent=2, sort_keys=True) + '\n', encoding='utf-8')
    return code


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('name', choices=sorted(STEPS))
    parser.add_argument('--evidence', type=Path, default=Path('build/release-evidence'))
    parser.add_argument('command', nargs=argparse.REMAINDER)
    args = parser.parse_args()
    command = args.command[1:] if args.command[:1] == ['--'] else args.command
    raise SystemExit(run_step(args.name, command, args.evidence))
