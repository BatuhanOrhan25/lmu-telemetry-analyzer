"""Launch the LMU Telemetry Analyzer GUI, or export a lap without Qt."""

import argparse
import sys
from pathlib import Path
from version import VERSION


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--version', action='version', version=f'%(prog)s {VERSION}')
    parser.add_argument('database', nargs='?', type=Path, help='Recording to open on startup')
    parser.add_argument('--output-dir', type=Path)
    parser.add_argument('--lap', type=int, help='Initially selected lap (default: best lap)')
    parser.add_argument('--no-show', action='store_true', help='Save a PNG without opening a window')
    args = parser.parse_args()
    if args.no_show and args.database is None and getattr(sys, 'frozen', False):
        parser.error('Specify a DuckDB telemetry file when exporting from the standalone executable')

    if args.no_show:
        from data_extract import DEFAULT_DATABASE, extract_data
        from data_process import get_laps, lap_label
        from data_plot import plot_inputs

        database = args.database or DEFAULT_DATABASE
        try:
            data = extract_data(database)
            laps = get_laps(data)
            if not laps:
                parser.error('No laps found in the recording')
            for lap in laps:
                print(lap_label(lap))
            selected = args.lap
            if selected is None:
                selected = next((lap['number'] for lap in laps if lap['best']), laps[0]['number'])
            output_dir = args.output_dir or database.parent / 'plots'
            path = plot_inputs(data, output_dir / f'{database.stem}_lap{selected}_inputs.png', selected)
        except Exception as error:
            parser.error(str(error))
        print(f'Plot saved to: {path}')
        return 0

    from PySide6.QtWidgets import QApplication
    from gui import TelemetryWindow

    app = QApplication([])
    app.setApplicationName('LMU Telemetry Analyzer')
    window = TelemetryWindow(args.output_dir)
    window.show()
    if args.database is not None:
        window.load_database(args.database, args.lap)
    return app.exec()


if __name__ == '__main__':
    raise SystemExit(main())
