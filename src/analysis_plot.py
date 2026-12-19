"""Compact analysis groups built from native telemetry; independent of Qt.

All signal processing remains in data_process, distance_process and lap_delta.
Axes stay alive across redraws so toolbar and cursor connections remain stable.
"""
import numpy as np
from matplotlib.figure import Figure
from matplotlib.ticker import MaxNLocator
from matplotlib.lines import Line2D
from data_process import channel_for_lap, gears_for_lap
from distance_process import distance_at_times, sample_timestamps
from lap_delta import calculate_lap_delta, LapDelta
from theme import BACKGROUND, TEXT, REFERENCE, COLORS, GRID, FASTER, SLOWER, style_axis

GROUPS = {
    'Driving': ('Delta', 'Ground Speed', 'Brake Pos', 'Throttle Pos', 'Steering Pos'),
    'Powertrain': ('Engine RPM', 'Gear', 'Ground Speed'),
}
LABELS = {'Delta': 'Time delta\n(s)', 'Ground Speed': 'Speed', 'Brake Pos': 'Brake',
          'Throttle Pos': 'Throttle', 'Steering Pos': 'Steering', 'Engine RPM': 'Engine RPM', 'Gear': 'Gear'}


def create_analysis_figure(group):
    figure = Figure(figsize=(12, 9), facecolor=BACKGROUND)
    figure.analysis_group = group
    figure.channel_axes = {}
    for name in GROUPS[group]:
        axis = figure.add_subplot(len(GROUPS[group]), 1, len(figure.axes)+1,
                                  sharex=figure.axes[0] if figure.axes else None)
        figure.channel_axes[name] = axis
        style_axis(axis)
    figure.delta_axis = figure.channel_axes.get('Delta')
    figure.delta_result = None
    layout_channels(figure, set(GROUPS[group]), 'Distance')
    return figure


def layout_channels(figure, visible, horizontal_axis):
    """Reclaim hidden rows and show horizontal labels only on the bottom row."""
    names = [name for name in figure.channel_axes if name in visible]
    layout = figure.add_gridspec(max(1, len(names)), 1,
                                height_ratios=[.62 if name == 'Delta' else 1 for name in names] or [1])
    for name, axis in figure.channel_axes.items():
        axis.set_visible(name in visible)
        axis.set_xlabel('')
        axis.tick_params(axis='x', labelbottom=False)
    for i, name in enumerate(names):
        figure.channel_axes[name].set_subplotspec(layout[i])
    if names:
        bottom = figure.channel_axes[names[-1]]
        bottom.tick_params(axis='x', labelbottom=True)
        bottom.set_xlabel('Lap distance (m)' if horizontal_axis == 'Distance' else 'Time since lap start (s)')
    message = getattr(figure, '_empty_message', None)
    if message is None:
        message = figure.text(.5, .5, 'Enable a channel above to inspect telemetry',
                              color=TEXT, ha='center')
        figure._empty_message = message
    message.set_visible(not names)
    figure.subplots_adjust(left=.095, right=.98, bottom=.075, top=.945, hspace=.12)


def gear_samples(data, lap, horizontal_axis):
    """Keep the existing step trace's native distance knots at gear changes."""
    times, values = gears_for_lap(data, lap)
    if horizontal_axis == 'Distance' and len(times) and 'Lap Dist' in data['channels']:
        knots = sample_timestamps(data, 'Lap Dist') - lap['start']
        knots = knots[(knots >= 0) & (knots < lap['end'] - lap['start'])]
        expanded = np.unique(np.r_[times, knots])
        values = values[np.clip(np.searchsorted(times, expanded, side='right') - 1, 0, len(values)-1)]
        times = expanded
    return times, values


def draw_analysis(data, figure, selected, reference=None, horizontal_axis='Distance', visible=None, redraw=True):
    """Draw selected solid/reference dashed without changing the source arrays."""
    if horizontal_axis not in ('Time', 'Distance'):
        raise ValueError('Horizontal axis must be Time or Distance')
    empty = np.array([], dtype=float)
    if figure.delta_axis is not None:
        figure.delta_result = (calculate_lap_delta(data, selected, reference) if reference is not None
                               else LapDelta(empty, empty, empty, empty, 'Lap comparison disabled'))
    extent = selected['end'] - selected['start']
    if reference is not None:
        extent = max(extent, reference['end'] - reference['start'])
    distance_extent = 1.
    for name, axis in figure.channel_axes.items():
        axis.clear()
        style_axis(axis)
        axis.grid(True, color=GRID, alpha=.55)
        axis.set_axisbelow(True)
        if name == 'Delta':
            result = figure.delta_result
            x = result.distance if horizontal_axis == 'Distance' else result.selected_time
            x = np.where(np.isfinite(result.delta), x, np.nan)
            axis.axhline(0, color=TEXT, linewidth=1.25, zorder=3)
            axis.plot(x, result.delta, color=TEXT, linewidth=1.)
            for mask, color in [(result.delta <= 0, FASTER), (result.delta >= 0, SLOWER)]:
                axis.fill_between(x, result.delta, 0, where=mask, interpolate=True, color=color, alpha=.8)
            axis.set_ylabel(LABELS[name])
            if not np.isfinite(result.delta).any():
                axis.text(.5, .5, result.diagnostic, color=TEXT, ha='center', va='center',
                          transform=axis.transAxes, fontsize=9, zorder=5,
                          bbox=dict(facecolor=BACKGROUND, edgecolor='none', alpha=.9))
            continue
        if name != 'Gear' and name not in data['channels']:
            axis.set_ylabel(LABELS[name])
            axis.text(.5, .5, f'{name} unavailable', color=TEXT, ha='center', transform=axis.transAxes)
            continue
        for lap, color, linestyle, label in [(selected, COLORS[name], '-', 'Selected'),
                                             (reference, REFERENCE, '--', 'Reference')]:
            if lap is None or (label == 'Reference' and lap['number'] == selected['number']):
                continue
            times, values = (gear_samples(data, lap, horizontal_axis) if name == 'Gear'
                             else channel_for_lap(data, name, lap))
            x = distance_at_times(data, lap, times) if horizontal_axis == 'Distance' else times
            finite = x[np.isfinite(x)]
            if len(finite):
                distance_extent = max(distance_extent, float(finite.max()))
            kwargs = dict(color=color, linestyle=linestyle, linewidth=1.2 if label == 'Selected' else 1.05,
                          alpha=1. if label == 'Selected' else .8, label=f'{label} lap {lap["number"]}')
            if name == 'Gear':
                axis.step(x, values, where='post', **kwargs)
            else:
                axis.plot(x, values, **kwargs)
        unit = data['channel_info'].get(name, {}).get('unit', '')
        axis.set_ylabel(LABELS[name] + (f'\n({unit})' if unit else ''))
        axis.yaxis.label.set_color(COLORS[name])
        if name == 'Gear':
            axis.yaxis.set_major_locator(MaxNLocator(integer=True))
    for legend in list(figure.legends):
        legend.remove()
    handles = []
    for lap, color, style, role in [(selected, TEXT, '-', 'Selected'), (reference, REFERENCE, '--', 'Reference')]:
        if lap is None:
            continue
        minutes, seconds = divmod(lap['duration'], 60)
        status = ' · incomplete' if not lap['complete'] else ''
        handles.append(Line2D([], [], color=color, linestyle=style, linewidth=1.3,
                              label=f'{role} lap {lap["number"]} · {int(minutes)}:{seconds:06.3f}{status}'))
    figure.legend(handles=handles, loc='upper center', ncol=2, frameon=False, labelcolor=TEXT, fontsize=9)
    figure.axes[0].set_xlim(0, max(.001, distance_extent if horizontal_axis == 'Distance' else extent))
    layout_channels(figure, set(figure.channel_axes) if visible is None else visible, horizontal_axis)
    if redraw:
        figure.canvas.draw_idle()
