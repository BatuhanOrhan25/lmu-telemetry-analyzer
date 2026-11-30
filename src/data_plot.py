"""Interactive Matplotlib lap browser and telemetry export."""

from pathlib import Path

import matplotlib.pyplot as plt
from matplotlib.ticker import MaxNLocator
from matplotlib.widgets import RadioButtons
import numpy as np

from data_extract import get_laps


def lap_label(lap):
    minutes, seconds = divmod(lap['duration'], 60)
    status = ' — BEST' if lap['best'] else ''
    if lap['out_lap']:
        status += ' — out lap'
    if not lap['complete']:
        status += ' — incomplete'
    return f"Lap {lap['number']}: {int(minutes)}:{seconds:06.3f}{status}"


def draw_lap(data, figure, axes, lap, gear_axis):
    start, end = lap['start'], lap['end']
    names = ['Brake Pos', 'Throttle Pos', 'Steering Pos', 'Engine RPM']
    for axis in axes:
        axis.clear()
    gear_axis.clear()
    for axis, name, color in zip(axes, names, ['tab:red', 'tab:green', 'tab:blue', 'tab:orange']):
        samples = data['channels'][name]
        info = data['channel_info'][name]
        frequency = info['frequency']
        if frequency is None or frequency <= 0:
            raise ValueError(f'Invalid sampling frequency for {name}: {frequency}')
        timestamps = data['recording_start'] + np.arange(len(samples)) / frequency
        mask = (timestamps >= start) & (timestamps < end)
        axis.plot(timestamps[mask] - start, samples.loc[mask, 'value'], color=color, linewidth=0.8)
        unit = info['unit']
        axis.set_ylabel(f'{name}\n({unit})' if unit else name)
    axes[-1].yaxis.label.set_color('tab:orange')
    axes[-1].tick_params(axis='y', colors='tab:orange')
    # Gear is an event stream: carry the last known gear into the lap and
    # extend it to the end instead of interpolating discrete shifts.
    gears = data['events']['Gear'].sort_values('ts')
    previous = gears.loc[gears['ts'] <= start].tail(1).copy()
    previous.loc[:, 'ts'] = start
    changes = gears.loc[(gears['ts'] > start) & (gears['ts'] < end)]
    import pandas as pd
    gears = pd.concat([previous, changes])
    if len(gears):
        gear_axis.step(np.r_[gears['ts'].to_numpy() - start, end - start],
                      np.r_[gears['value'].to_numpy(), gears['value'].iloc[-1]],
                      where='post', color='tab:purple', linewidth=0.9)
    gear_axis.set_ylabel('Gear', color='tab:purple')
    gear_axis.tick_params(axis='y', colors='tab:purple')
    gear_axis.yaxis.set_major_locator(MaxNLocator(integer=True))
    for axis in axes:
        axis.grid(True, alpha=0.3)
        axis.set_xlim(0, max(end - start, 0.001))
    axes[-1].set_xlabel('Time since lap start (s, inferred from sampling frequency)')
    metadata = data['metadata']
    figure.suptitle(f"{metadata.get('TrackName', '')} — {metadata.get('SessionType', '')}\n{lap_label(lap)}")
    figure.canvas.draw_idle()


def plot_inputs(data, output_path, lap_number=2):
    """Save all five telemetry traces for one lap without opening a window."""
    lap = next((lap for lap in get_laps(data) if lap['number'] == lap_number), None)
    if lap is None:
        raise ValueError(f'Lap {lap_number} is not in the recording')
    figure, axes = plt.subplots(4, 1, figsize=(14, 11), sharex=True)
    gear_axis = axes[-1].twinx()
    try:
        draw_lap(data, figure, axes, lap, gear_axis)
        figure.tight_layout(rect=(0, 0, 1, 0.94))
        output_path = Path(output_path)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        figure.savefig(output_path, dpi=160)
    finally:
        plt.close(figure)
    return output_path


def browse_laps(data, lap_number=None):
    """Open a separate desktop window with a clickable list of all laps."""
    laps = get_laps(data)
    if not laps:
        raise ValueError('No laps found in the recording')
    selected = next((i for i, lap in enumerate(laps) if lap['number'] == lap_number), None)
    if lap_number is not None and selected is None:
        raise ValueError(f'Lap {lap_number} is not in the recording')
    if selected is None:
        selected = next((i for i, lap in enumerate(laps) if lap['best']), 0)
    figure, axes = plt.subplots(4, 1, figsize=(16, 10), sharex=True)
    gear_axis = axes[-1].twinx()
    figure.subplots_adjust(left=0.35, right=0.94, bottom=0.08, top=0.9, hspace=0.15)
    figure.canvas.manager.set_window_title('Telemetry lap browser')
    selector_axis = figure.add_axes((0.01, 0.12, 0.27, 0.76))
    selector_axis.set_title('Select a lap\nBEST = fastest completed timed lap', fontsize=10)
    labels = [lap_label(lap) for lap in laps]
    selector = RadioButtons(selector_axis, labels, active=selected)
    selector.on_clicked(lambda label: draw_lap(data, figure, axes, laps[labels.index(label)], gear_axis))
    # Keep widget callbacks alive for the lifetime of the figure.
    figure._lap_selector = selector
    draw_lap(data, figure, axes, laps[selected], gear_axis)
    plt.show()
    return figure
