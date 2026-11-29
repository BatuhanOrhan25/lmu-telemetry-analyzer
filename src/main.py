"""Load selected telemetry tables and pass them to the plotting module."""

import argparse
from pathlib import Path

from data_extract import DEFAULT_DATABASE, extract_data, get_lap_bounds
from data_plot import plot_inputs


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("database", nargs="?", type=Path, default=DEFAULT_DATABASE)
    parser.add_argument("--output-dir", type=Path)
    parser.add_argument("--lap", type=int, default=2)
    args = parser.parse_args()

    data = extract_data(args.database)
    output_dir = args.output_dir or args.database.parent / "plots"
    start, end = get_lap_bounds(data, args.lap)
    plot_path = plot_inputs(
        data, output_dir / f"{args.database.stem}_lap{args.lap}_inputs.png", args.lap
    )
    print(f"Loaded {len(data['channels'])} channels and {len(data['events'])} events.")
    print(f"Plot saved to: {plot_path}")
    print(f"Lap {args.lap}: {start:.4f}–{end:.4f} s (duration: {end - start:.2f} s)")


if __name__ == "__main__":
    main()
