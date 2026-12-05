"""Reusable Matplotlib figures and exports, independent of Qt and window controls."""

from pathlib import Path

import numpy as np
from distance_process import distance_at_times, sample_timestamps

from matplotlib.figure import Figure
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.ticker import MaxNLocator

from data_process import DEFAULT_THROTTLE_DERIVATIVE_THRESHOLD, channel_for_lap, gears_for_lap, get_laps, lap_label


def draw_lap(data, figure, axes, lap, gear_axis,
             throttle_derivative_threshold=DEFAULT_THROTTLE_DERIVATIVE_THRESHOLD,
             comparison_lap=None, horizontal_axis="Time"):
    """Draw a selected lap and optionally overlay a lap on the selected horizontal axis."""
    if comparison_lap is not None and comparison_lap['number'] == lap['number']:
        comparison_lap = None
    if horizontal_axis not in ("Time", "Distance"):
        raise ValueError("Horizontal axis must be Time or Distance")
    def coordinates(times, current_lap):
        return distance_at_times(data, current_lap, times) if horizontal_axis == "Distance" else times

    def gear_coordinates(current_lap):
        times, values = gears_for_lap(data, current_lap)
        if horizontal_axis == 'Distance' and len(times) and 'Lap Dist' in data['channels']:
            knots = sample_timestamps(data, 'Lap Dist') - current_lap['start']
            knots = knots[(knots >= 0) & (knots < current_lap['end'] - current_lap['start'])]
            expanded = np.unique(np.r_[times, knots])
            values = values[np.clip(np.searchsorted(times, expanded, side='right') - 1, 0, len(values)-1)]
            times = expanded
        return coordinates(times, current_lap), values

    start, end = lap['start'], lap['end']
    names = ['Brake Pos', 'Throttle Pos', 'Steering Pos', 'Engine RPM']
    for axis in axes:
        axis.clear()
    gear_axis.clear()
    for axis, name, color in zip(axes, names, ['tab:red', 'tab:green', 'tab:blue', 'tab:orange']):
        info = data['channel_info'][name]
        timestamps, values = channel_for_lap(data, name, lap, throttle_derivative_threshold)
        axis.plot(coordinates(timestamps, lap), values, color=color, linewidth=0.8)
        unit = info['unit']
        axis.set_ylabel(f'{name}\n({unit})' if unit else name)
        if comparison_lap is not None:
            timestamps, values = channel_for_lap(
                data, name, comparison_lap, throttle_derivative_threshold)
            axis.lines[0].set_label(f"Selected lap {lap['number']}")
            axis.plot(coordinates(timestamps, comparison_lap), values, color='black', linestyle='--', linewidth=1,
                      alpha=0.75, label=f"Best lap {comparison_lap['number']}")
            axis.legend(loc='upper right', fontsize=8)
    axes[-1].yaxis.label.set_color('tab:orange')
    axes[-1].tick_params(axis='y', colors='tab:orange')
    timestamps, values = gear_coordinates(lap)
    gear_axis.step(timestamps, values, where='post', color='tab:purple', linewidth=0.9)
    if comparison_lap is not None:
        timestamps, values = gear_coordinates(comparison_lap)
        gear_axis.step(timestamps, values, where='post', color='black',
                       linestyle='--', linewidth=1, alpha=0.75)
    gear_axis.set_ylabel('Gear', color='tab:purple')
    gear_axis.yaxis.set_label_position('right')
    gear_axis.yaxis.tick_right()
    gear_axis.tick_params(axis='y', colors='tab:purple')
    gear_axis.yaxis.set_major_locator(MaxNLocator(integer=True))
    extent = end - start
    if comparison_lap is not None:
        extent = max(extent, comparison_lap['end'] - comparison_lap['start'])
    if horizontal_axis == 'Distance':
        finite = [line.get_xdata()[np.isfinite(line.get_xdata())]
                  for axis in axes for line in axis.lines]
        extent = max((float(x.max()) for x in finite if len(x)), default=1)
    for axis in axes:
        axis.grid(True, alpha=0.3)
        axis.set_xlim(0, max(extent, 0.001))
    axes[-1].set_xlabel('Lap distance (m)' if horizontal_axis == 'Distance'
                        else 'Time since lap start (s)')
    metadata = data['metadata']
    title = f"{metadata.get('TrackName', '')} — {metadata.get('SessionType', '')}\n{lap_label(lap)}"
    if comparison_lap is not None:
        title += f" | Best lap {comparison_lap['number']} (dashed)"
    figure.suptitle(title)
    figure.canvas.draw_idle()


def create_lap_figure(data=None, lap=None,
                      throttle_derivative_threshold=DEFAULT_THROTTLE_DERIVATIVE_THRESHOLD,
                      horizontal_axis="Time"):
    """Return a Figure usable by either a Qt canvas or a headless renderer."""
    figure = Figure(figsize=(14, 10))
    axes = figure.subplots(4, 1, sharex=True)
    gear_axis = axes[-1].twinx()
    if data is not None and lap is not None:
        draw_lap(data, figure, axes, lap, gear_axis, throttle_derivative_threshold,
                 horizontal_axis=horizontal_axis)
    else:
        figure.suptitle('Open a DuckDB telemetry file to begin')
    figure.tight_layout(rect=(0, 0, 1, 0.94))
    return figure


def export_figure(figure, output_path):
    """Export the supplied figure, including its current zoom and axis limits."""
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    figure.savefig(output_path, dpi=160)
    return output_path


def plot_inputs(data, output_path, lap_number=2,
                throttle_derivative_threshold=DEFAULT_THROTTLE_DERIVATIVE_THRESHOLD):
    """Save all five telemetry traces for one lap without importing Qt."""
    lap = next((lap for lap in get_laps(data) if lap['number'] == lap_number), None)
    if lap is None:
        raise ValueError(f'Lap {lap_number} is not in the recording')
    figure = create_lap_figure(data, lap, throttle_derivative_threshold)
    FigureCanvasAgg(figure)
    return export_figure(figure, output_path)
