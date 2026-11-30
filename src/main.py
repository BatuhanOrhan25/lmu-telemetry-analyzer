"""Browse all recorded laps in a separate Matplotlib desktop window."""

import argparse
from pathlib import Path

from data_extract import DEFAULT_DATABASE, extract_data, get_laps


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('database', nargs='?', type=Path, default=DEFAULT_DATABASE)
    parser.add_argument('--output-dir', type=Path)
    parser.add_argument('--lap', type=int, help='Initially selected lap (default: best lap)')
    parser.add_argument('--no-show', action='store_true', help='Save a PNG without opening a window')
    args = parser.parse_args()

    import matplotlib
    if args.no_show:
        matplotlib.use('Agg')
    from data_plot import browse_laps, lap_label, plot_inputs

    data = extract_data(args.database)
    laps = get_laps(data)
    if not laps:
        parser.error('No laps found in the recording')
    for lap in laps:
        print(lap_label(lap))
    selected = args.lap
    if selected is None:
        selected = next((lap['number'] for lap in laps if lap['best']), laps[0]['number'])
    if selected not in [lap['number'] for lap in laps]:
        parser.error(f'Lap {selected} is not in the recording')
    output_dir = args.output_dir or args.database.parent / 'plots'
    plot_path = plot_inputs(data, output_dir / f'{args.database.stem}_lap{selected}_inputs.png', selected)
    print(f'Plot saved to: {plot_path}')
    if not args.no_show:
        if matplotlib.get_backend().lower() == 'agg':
            parser.error('A desktop Matplotlib backend is required for the lap browser. '
                         'Run in a graphical desktop with Tk or Qt installed, or use --no-show to export only.')
        browse_laps(data, selected)


if __name__ == '__main__':
    main()
