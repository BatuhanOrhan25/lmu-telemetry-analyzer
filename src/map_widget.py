"""Qt/Matplotlib circuit panel and synchronized telemetry interaction."""
import numpy as np
from PySide6.QtWidgets import QWidget, QVBoxLayout, QLabel
from matplotlib.figure import Figure
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg
from matplotlib.collections import LineCollection
from theme import BACKGROUND, TEXT, SECONDARY, COLORS, style_axis
from track_map import reconstruct_track, interpolate_segments
from distance_process import sample_timestamps, distance_at_times


class CircuitPanel(QWidget):
    def __init__(self, window):
        super().__init__()
        self.window = window
        self.track = None
        self.cursor_artists = []
        self.times = self.distances = np.array([])
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self.title = QLabel('CIRCUIT · REFERENCE TRAJECTORY')
        layout.addWidget(self.title)
        self.figure = Figure(figsize=(3.5, 2.6), facecolor=BACKGROUND)
        self.canvas = FigureCanvasQTAgg(self.figure)
        self.canvas.setMinimumHeight(200)
        self.canvas.setToolTip('Driven reference trajectory, not circuit boundaries. S/F marks the first valid sample near lap start.')
        self.axis = self.figure.add_subplot(111)
        self.figure.subplots_adjust(left=.04, right=.96, bottom=.04, top=.96)
        layout.addWidget(self.canvas, 1)
        self.readout = QLabel('Hover telemetry to inspect circuit position')
        self.readout.setWordWrap(True)
        layout.addWidget(self.readout)
        self.canvas.mpl_connect('button_press_event', self.on_click)
        self.draw_track()

    def set_recording(self, data):
        self.track = reconstruct_track(data)
        self.draw_track()

    def draw_track(self):
        self.axis.clear()
        style_axis(self.axis)
        self.axis.set_aspect('equal', adjustable='box')
        self.axis.set_axis_off()
        self.title.setText('CIRCUIT · REFERENCE TRAJECTORY')
        if self.track is None:
            self.axis.text(.5, .5, 'Reference trajectory unavailable\nNeeds a completed timed lap and GPS',
                           ha='center', va='center', color=SECONDARY,
                           transform=self.axis.transAxes, fontsize=9)
        else:
            track = self.track
            self.axis.plot(track.x, track.y, color=SECONDARY, linewidth=1.6)
            first = np.flatnonzero(np.isfinite(track.x) & np.isfinite(track.y))[0]
            self.axis.plot(track.x[first], track.y[first], marker='s', color=TEXT,
                           markersize=5, linestyle='none')
            self.axis.annotate('S/F*', (track.x[first], track.y[first]), xytext=(6, 6),
                               textcoords='offset points', color=TEXT, fontsize=8)
            self.axis.margins(.12)
            self.title.setText(f'CIRCUIT · REFERENCE LAP {track.lap_number}')
        self.marker, = self.axis.plot([], [], marker='o', color=COLORS['Ground Speed'],
                                      markeredgecolor=TEXT, markersize=7, linestyle='none', zorder=5)
        self.canvas.draw_idle()

    def reset_cursor(self):
        self.cursor_artists = []
        window = self.window
        lap = window.laps[window.lap_list.currentRow()]
        # Cache the selected lap's time/distance relation; hover does no full-lap processing.
        if 'Lap Dist' in window.data['channels']:
            times = sample_timestamps(window.data, 'Lap Dist')
            times = times[(times >= lap['start']) & (times < lap['end'])]
            self.times = times - lap['start']
            self.distances = distance_at_times(window.data, lap, self.times)
            # Preserve clock gaps even when hovering between valid distance endpoints.
            breaks = np.flatnonzero(np.diff(self.times) >
                                   1.5 / window.data['channel_info']['Lap Dist']['frequency']) + 1
            self.distances[breaks] = np.nan
        else:
            self.times = self.distances = np.array([])
        for axis in window.figure.axes[:5]:
            cursor = LineCollection([], colors=TEXT, linewidths=.8, alpha=.7,
                                    transform=axis.get_xaxis_transform(), zorder=10)
            axis.add_collection(cursor)
            self.cursor_artists.append(cursor)
        self.marker.set_data([], [])
        self.readout.setText('S/F* = first recorded reference position near lap start.\nHover plots · click trajectory to navigate')
        valid = np.flatnonzero(np.isfinite(self.distances))
        if len(valid):
            first = valid[0]
            coordinate = self.times[first] if window.horizontal_axis.currentText() == 'Time' else self.distances[first]
            self.navigate(coordinate)
        else:
            self.canvas.draw_idle()

    def on_motion(self, event):
        window = self.window
        if (window.data is None or event.inaxes not in window.figure.axes or
                event.xdata is None or window.navigation.mode):
            return
        self.navigate(event.xdata)

    def navigate(self, coordinate):
        window = self.window
        if not np.isfinite(coordinate):
            return
        if window.horizontal_axis.currentText() == 'Time':
            distance = interpolate_segments([coordinate], self.times, self.distances)[0]
            elapsed = coordinate
        else:
            distance = coordinate
            elapsed = interpolate_segments([distance], self.distances, self.times)[0]
        for artist in self.cursor_artists:
            artist.set_segments([[(coordinate, 0), (coordinate, 1)]])
        if self.track is not None and np.isfinite(distance) and np.isfinite(elapsed):
            x, y = self.track.position(distance)
            self.marker.set_data(x, y)
            available = np.isfinite(x[0]) and np.isfinite(y[0])
        else:
            self.marker.set_data([], [])
            available = False
        position = f'{distance:.1f} m' if np.isfinite(distance) else 'distance unavailable'
        timing = f'{elapsed:.3f} s' if np.isfinite(elapsed) else 'time unavailable'
        self.readout.setText(f'{position}  ·  {timing}' + ('' if available else '\nPosition outside valid GPS coverage'))
        self.canvas.draw_idle()
        window.canvas.draw_idle()

    def on_click(self, event):
        if event.button != 1 or event.inaxes != self.axis or self.track is None or not self.cursor_artists:
            return
        # Project onto rendered line segments, in pixels, so selection tolerance is size independent.
        points = self.axis.transData.transform(np.c_[self.track.x, self.track.y])
        a, b = points[:-1], points[1:]
        vector = b - a
        length = np.sum(vector * vector, axis=1)
        valid = np.isfinite(a).all(axis=1) & np.isfinite(b).all(axis=1) & (length > 0)
        if not valid.any():
            return
        indices = np.flatnonzero(valid)
        a, vector, length = a[valid], vector[valid], length[valid]
        fraction = np.clip(np.sum((np.array([event.x, event.y]) - a) * vector, axis=1) / length, 0, 1)
        error = np.sum((a + fraction[:, None] * vector - [event.x, event.y]) ** 2, axis=1)
        nearest = int(np.argmin(error))
        if error[nearest] > 12 ** 2:
            return
        index = indices[nearest]
        distance = self.track.distance[index] + fraction[nearest] * (self.track.distance[index+1] - self.track.distance[index])
        elapsed = interpolate_segments([distance], self.distances, self.times)[0]
        if not np.isfinite(elapsed):
            return
        coordinate = elapsed if self.window.horizontal_axis.currentText() == 'Time' else distance
        # Bring the selected position into view if a previous zoom hides it.
        axis = self.window.figure.axes[0]
        left, right = axis.get_xlim()
        if coordinate < left or coordinate > right:
            width = right - left
            axis.set_xlim(max(0, coordinate - width / 2), max(0, coordinate - width / 2) + width)
        self.navigate(coordinate)
