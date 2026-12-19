"""Reusable G-G scatter figures and diagnostics; no Qt dependency."""
import numpy as np
from matplotlib.figure import Figure
from matplotlib.ticker import MultipleLocator
from gg_process import gg_for_lap, verify_signs, sign_description
from theme import BACKGROUND, BORDER, TEXT, REFERENCE, ACCENT, GRID, style_axis

CYAN = ACCENT


def create_gg_figure():
    figure = Figure(figsize=(9, 8), facecolor=BACKGROUND)
    figure.add_subplot(111)
    draw_gg(None, figure, None)
    return figure


def draw_gg(data, figure, lap, comparison_lap=None, evidence=None, redraw=True):
    axis = figure.axes[0]
    axis.clear()
    style_axis(axis)
    axis.set_aspect('equal', adjustable='box')
    axis.set_xlabel('Lateral acceleration (g) · recorded sign')
    axis.set_ylabel('Longitudinal acceleration (g) · recorded sign')
    axis.axhline(0, color=TEXT, linewidth=.8, alpha=.7)
    axis.axvline(0, color=TEXT, linewidth=.8, alpha=.7)
    axis.xaxis.set_major_locator(MultipleLocator(1))
    axis.yaxis.set_major_locator(MultipleLocator(1))
    axis.xaxis.set_minor_locator(MultipleLocator(.5))
    axis.yaxis.set_minor_locator(MultipleLocator(.5))
    axis.grid(True, color=GRID, alpha=.8)
    axis.grid(True, which='minor', color=GRID, alpha=.35)
    axis.set_axisbelow(True)
    title = 'G-G diagram'
    note = 'Open telemetry to inspect acceleration'
    values = []
    if data is not None and lap is not None:
        title += f" · Lap {lap['number']}"
        try:
            evidence = verify_signs(data) if evidence is None else evidence
            selected = gg_for_lap(data, lap)
            if comparison_lap is not None and comparison_lap['number'] != lap['number']:
                reference = gg_for_lap(data, comparison_lap)
                axis.scatter(reference.lateral, reference.longitudinal, s=9, color=REFERENCE,
                             alpha=.3, edgecolors='none', label=f"Reference lap {comparison_lap['number']}", rasterized=True)
                values.extend([reference.lateral, reference.longitudinal])
            axis.scatter(selected.lateral, selected.longitudinal, s=10, color=CYAN,
                         alpha=.55, edgecolors='none', label=f"Selected lap {lap['number']}", rasterized=True)
            values.extend([selected.lateral, selected.longitudinal])
            note = sign_description(evidence)
            if not len(selected.times):
                note = 'No synchronized acceleration samples in selected lap\n' + note
            axis.legend(loc='upper right', facecolor=BACKGROUND, edgecolor=BORDER, labelcolor=TEXT)
        except ValueError as error:
            note = f'G-G unavailable: {error}'
    extent = max((float(np.max(np.abs(v))) for v in values if len(v)), default=1.)
    extent = max(1., extent * 1.08)
    axis.set_xlim(-extent, extent)
    axis.set_ylim(-extent, extent)
    figure.suptitle(title, color=TEXT)
    # Reuse a single footer across lap changes.
    footer = getattr(figure, '_gg_footer', None)
    if footer is None:
        footer = figure.text(.5, .03, '', ha='center', color=TEXT, fontsize=9)
        figure._gg_footer = footer
    footer.set_text(note)
    figure.subplots_adjust(left=.12, right=.94, bottom=.15, top=.91)
    if redraw:
        figure.canvas.draw_idle()
