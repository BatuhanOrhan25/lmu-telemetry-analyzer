"""Lap progression rendering; statistical calculations stay in session_analysis."""
from matplotlib.figure import Figure
from matplotlib.ticker import FuncFormatter, MaxNLocator
from theme import BACKGROUND, COLORS, SECONDARY, TEXT, GRID, FASTER, style_axis


def format_lap_time(value, _position=None):
    minutes, seconds = divmod(round(max(0, value), 1), 60)
    return f'{int(minutes)}:{seconds:04.1f}'


def create_progression_figure():
    figure = Figure(figsize=(10, 3.6), facecolor=BACKGROUND)
    axis = figure.add_subplot(111)
    style_axis(axis)
    axis.text(.5, .5, 'Open a recording for lap progression', color=SECONDARY,
              ha='center', va='center', transform=axis.transAxes)
    figure.subplots_adjust(left=.09, right=.98, bottom=.16, top=.87)
    return figure


def draw_progression(figure, overview, consistency):
    axis = figure.axes[0]
    axis.clear()
    style_axis(axis)
    axis.set_xlabel('Lap number')
    axis.set_ylabel('Lap time')
    axis.yaxis.set_major_formatter(FuncFormatter(format_lap_time))
    axis.xaxis.set_major_locator(MaxNLocator(integer=True, min_n_ticks=1))
    axis.grid(color=GRID, alpha=.35)
    selected = set(consistency.included_laps)
    laps = overview.laps
    # NaNs break the line at excluded and untimed laps, rather than bridging them.
    axis.plot([lap.number for lap in laps],
              [lap.total if lap.number in selected else float('nan') for lap in laps],
              color=COLORS['Ground Speed'], linewidth=1.8, alpha=.85)
    included = [lap for lap in laps if lap.number in selected]
    excluded = [lap for lap in laps if lap.total is not None and lap.number not in selected]
    if included:
        axis.scatter([lap.number for lap in included], [lap.total for lap in included],
                     color=COLORS['Ground Speed'], s=28, label='Included', zorder=3)
    if excluded:
        axis.scatter([lap.number for lap in excluded], [lap.total for lap in excluded],
                     color=SECONDARY, marker='x', s=35, label='Excluded', zorder=4)
    reference = overview.reference
    if reference:
        # A green ring still identifies the fastest when its grey cross is excluded.
        axis.scatter([reference.number], [reference.total], facecolors='none',
                     edgecolors=FASTER, linewidths=2, s=100, zorder=5,
                     label=f'Fastest valid · lap {reference.number}')
    if consistency.mean is not None:
        axis.axhline(consistency.mean, color=COLORS['Engine RPM'], linestyle='--', linewidth=1.4,
                     label='Mean')
    if not included and not excluded:
        axis.text(.5, .5, 'No recorded lap times', color=SECONDARY, ha='center',
                  va='center', transform=axis.transAxes)
    if laps:
        axis.set_xlim(min(lap.number for lap in laps)-.5, max(lap.number for lap in laps)+.5)
    if included or excluded:
        axis.legend(loc='lower left', bbox_to_anchor=(0, 1.02), ncol=4, fontsize=8,
                    labelcolor=TEXT, facecolor=BACKGROUND, edgecolor='none', borderaxespad=0)
    figure.canvas.draw_idle()
