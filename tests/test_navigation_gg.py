"""Navigation geometry, timestamp pairing, physical units and real-session G-G."""
import os
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
import numpy as np
import pandas as pd
from matplotlib.backend_bases import MouseEvent
from matplotlib.backends.backend_agg import FigureCanvasAgg
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
from gg_process import gg_for_lap, acceleration_in_g, verify_signs, sign_description
from gg_plot import create_gg_figure, draw_gg
from data_extract import extract_data, DEFAULT_DATABASE
from data_process import get_laps
from data_plot import export_figure
from track_map import TrackMap, visible_track_segments


class AccelerationTests(unittest.TestCase):
    def data(self, lat_times, long_times, lat, long, unit='G'):
        return {'recording_start': 0, 'channels': {
            'G Force Lat': pd.DataFrame({'ts': lat_times, 'value': lat}),
            'G Force Long': pd.DataFrame({'ts': long_times, 'value': long})},
            'channel_info': {name: {'frequency': 10, 'unit': unit}
                             for name in ('G Force Lat', 'G Force Long')}}

    def test_units_pairing_and_half_open_lap(self):
        data = self.data([0, .05, .15, .25, .3], [0, .1, .2, .3],
                         [9.80665] * 5, [0, 9.80665, 19.6133, 29.41995], 'm/s²')
        result = gg_for_lap(data, {'start': 0, 'end': .3})
        np.testing.assert_allclose(result.times, [0, .05, .15])
        np.testing.assert_allclose(result.lateral, [1, 1, 1])
        np.testing.assert_allclose(result.longitudinal, [0, .5, 1.5])
        with self.assertRaisesRegex(ValueError, 'unit'):
            acceleration_in_g([1], '')
        np.testing.assert_equal(acceleration_in_g([-2, 3], 'G'), [-2, 3])

    def test_gaps_nulls_duplicates_and_no_extrapolation(self):
        data = self.data([-.1, 0, .1, .2, .3, .4, .5, .6], [0, .1, .2, .5],
                         [1] * 8, [0, 1, np.nan, 5])
        result = gg_for_lap(data, {'start': -1, 'end': 1})
        np.testing.assert_allclose(result.times, [1, 1.1, 1.5])
        data = self.data([0, .1, .2, .3], [0, .1, .1, .3], [1]*4, [0, 1, 2, 3])
        result = gg_for_lap(data, {'start': 0, 'end': 1})
        np.testing.assert_allclose(result.times, [0, .3])

    def test_missing_units_or_channels_leave_a_usable_figure(self):
        figure = create_gg_figure()
        FigureCanvasAgg(figure)
        draw_gg({'channels': {}, 'channel_info': {}}, figure, {'start': 0, 'end': 1, 'number': 1})
        self.assertIn('unavailable', figure._gg_footer.get_text())
        with tempfile.TemporaryDirectory() as folder:
            export_figure(figure, Path(folder) / 'missing.png')

    def test_database_missing_acceleration_still_loads(self):
        import shutil
        import duckdb
        if not DEFAULT_DATABASE.exists():
            self.skipTest('Local recording unavailable')
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder) / 'missing.duckdb'
            shutil.copy2(DEFAULT_DATABASE, target)
            with duckdb.connect(str(target)) as connection:
                connection.execute('DROP TABLE "G Force Lat"')
                connection.execute('DROP TABLE "G Force Long"')
                connection.execute('DELETE FROM "channelsList" WHERE "channelName" LIKE \'G Force%\'')
            data = extract_data(target)
            self.assertTrue(get_laps(data))
            self.assertNotIn('G Force Lat', data['channels'])
            figure = create_gg_figure()
            draw_gg(data, figure, get_laps(data)[1])
            self.assertIn('unavailable', figure._gg_footer.get_text())

    def test_all_recordings_timestamp_pairs_units_and_exports(self):
        paths = sorted(DEFAULT_DATABASE.parent.glob('*.duckdb'))
        if not paths:
            self.skipTest('Local recordings unavailable')
        for path in paths:
            with self.subTest(recording=path.name):
                data = extract_data(path)
                laps = get_laps(data)
                for name in ('G Force Lat', 'G Force Long'):
                    self.assertEqual(data['channel_info'][name], {'frequency': 10, 'unit': 'G'})
                for lap in laps:
                    result = gg_for_lap(data, lap)
                    # These files have matching native 10 Hz clocks: no interpolation is necessary.
                    from distance_process import sample_timestamps
                    times = sample_timestamps(data, 'G Force Lat')
                    mask = (times >= lap['start']) & (times < lap['end'])
                    np.testing.assert_allclose(result.times, times[mask] - lap['start'])
                    np.testing.assert_allclose(result.lateral, data['channels']['G Force Lat'].value[mask])
                    np.testing.assert_allclose(result.longitudinal, data['channels']['G Force Long'].value[mask])
                evidence = verify_signs(data)
                if path.name == 'Circuit de la Sarthe_R_2026-12-11T17_14_43Z.duckdb':
                    self.assertGreater(evidence['longitudinal_correlation'], .95)
                    self.assertGreater(evidence['lateral_correlation'], .9)
                if path == DEFAULT_DATABASE:
                    self.assertIn('unverified', sign_description(evidence))
                    figure = create_gg_figure()
                    FigureCanvasAgg(figure)
                    draw_gg(data, figure, laps[2], laps[7], evidence)
                    self.assertEqual(figure.axes[0].get_aspect(), 1.)
                    self.assertEqual(len(figure.axes[0].collections), 2)
                    figure.axes[0].set_xlim(-1, 1)
                    with tempfile.TemporaryDirectory() as folder:
                        for suffix in ('png', 'pdf', 'svg'):
                            output = export_figure(figure, Path(folder) / f'gg.{suffix}')
                            self.assertGreater(output.stat().st_size, 1000)
                    self.assertEqual(figure.axes[0].get_xlim(), (-1, 1))


class NavigationTests(unittest.TestCase):
    def test_map_clips_edges_and_preserves_gaps(self):
        track = TrackMap(1, np.arange(5.), np.array([0, 10, np.nan, 30, 40]),
                         np.zeros(5), 0, 0)
        segments = visible_track_segments(track, track.distance, (.5, 3.5))
        np.testing.assert_allclose(segments, [[[5, 0], [10, 0]], [[30, 0], [35, 0]]])

    def test_real_gui_navigation_comparison_map_and_tab_export(self):
        from PySide6.QtWidgets import QApplication
        from gui import TelemetryWindow
        if not DEFAULT_DATABASE.exists():
            self.skipTest('Local recording unavailable')
        app = QApplication.instance() or QApplication([])
        window = TelemetryWindow()
        window.show()
        try:
            with patch('gui.QMessageBox.critical') as errors:
                data = extract_data()
                window.set_recording(data, get_laps(data), DEFAULT_DATABASE, 2)
                window.loading_finished()
                window.compare_button.setChecked(True)
                for mode, coordinate in [('Time', 50), ('Distance', 3000)]:
                    window.horizontal_axis.setCurrentText(mode)
                    app.processEvents()
                    window.canvas.draw()
                    axis = window.figure.axes[2]
                    x, y = axis.transData.transform((coordinate, 50))
                    before = len(window.circuit_panel.visible_range.get_segments())
                    home = axis.get_xlim()
                    # Wheel zoom and drag pan remain available before Full lap reset.
                    window.canvas.callbacks.process('scroll_event', MouseEvent(
                        'scroll_event', window.canvas, x, y, button='up', step=5))
                    self.assertLess(np.ptp(axis.get_xlim()), np.ptp(home))
                    wheel_limits = axis.get_xlim()
                    window.canvas.callbacks.process('button_press_event', MouseEvent(
                        'button_press_event', window.canvas, x, y, button=1))
                    window.canvas.callbacks.process('motion_notify_event', MouseEvent(
                        'motion_notify_event', window.canvas, x+25, y, buttons={1}))
                    window.canvas.callbacks.process('button_release_event', MouseEvent(
                        'button_release_event', window.canvas, x+25, y, button=1))
                    self.assertNotEqual(axis.get_xlim(), wheel_limits)
                    window.reset_zoom_button.click()
                    self.assertEqual(axis.get_xlim(), home)
                    full_vertical = [a.get_ylim() for a in window.figure.axes]
                    window.navigation.push_current()
                    window.navigation.zoom()
                    window.canvas.callbacks.process('button_press_event', MouseEvent(
                        'button_press_event', window.canvas, x-20, y-10, button=1))
                    window.canvas.callbacks.process('button_release_event', MouseEvent(
                        'button_release_event', window.canvas, x+20, y+10, button=1))
                    window.navigation.zoom()
                    limits = axis.get_xlim()
                    self.assertLess(limits[1]-limits[0], home[1]-home[0])
                    for sibling in window.figure.axes:
                        np.testing.assert_allclose(sibling.get_xlim(), limits)
                    self.assertLess(len(window.circuit_panel.visible_range.get_segments()), before)
                    self.assertTrue(all(len(a.lines) == 2 for a in window.figure.axes[1:]))
                    self.assertEqual(len(window.circuit_panel.cursor_artists), 8)
                    window.reset_zoom_button.click()
                    for sibling, ylim in zip(window.figure.axes, full_vertical):
                        np.testing.assert_allclose(sibling.get_xlim(), home)
                        np.testing.assert_allclose(sibling.get_ylim(), ylim)
                window.tabs.setCurrentIndex(2)
                app.processEvents()
                self.assertEqual(len(window.gg_figure.axes[0].collections), 2)
                window.gg_toolbar.push_current()
                window.gg_figure.axes[0].set_xlim(-1, 1)
                with tempfile.TemporaryDirectory() as folder:
                    target = Path(folder) / 'gg.png'
                    with patch('gui.QFileDialog.getSaveFileName', return_value=(str(target), 'PNG image (*.png)')):
                        window.choose_export()
                    self.assertTrue(target.exists())
                    self.assertEqual(window.gg_figure.axes[0].get_xlim(), (-1, 1))
                window.gg_reset_button.click()
                self.assertNotEqual(window.gg_figure.axes[0].get_xlim(), (-1, 1))
                window.grab().save('/tmp/lmu-beta-gg.png')
                window.tabs.setCurrentIndex(0)
                window.figure.axes[0].set_xlim(2500, 4500)
                window.canvas.draw()
                app.processEvents()
                window.grab().save('/tmp/lmu-beta-navigation.png')
                window.compare_button.setChecked(False)
                self.assertEqual(len(window.gg_figure.axes[0].collections), 1)
                # Reopening must rebind the mouse handlers to the new figure.
                window.set_recording(data, get_laps(data), DEFAULT_DATABASE, 2)
                window.canvas.draw()
                axis = window.figure.axes[2]
                x, y = axis.transData.transform((3000, 50))
                old = axis.get_xlim()
                window.canvas.callbacks.process('scroll_event', MouseEvent(
                    'scroll_event', window.canvas, x, y, button='up', step=1))
                self.assertNotEqual(axis.get_xlim(), old)
                window.reset_zoom_button.click()
                self.assertEqual(axis.get_xlim(), old)
                # Built-in toolbar callbacks must also follow the replaced figure.
                window.navigation.pan()
                old = axis.get_xlim()
                window.canvas.callbacks.process('button_press_event', MouseEvent(
                    'button_press_event', window.canvas, x, y, button=1))
                window.canvas.callbacks.process('motion_notify_event', MouseEvent(
                    'motion_notify_event', window.canvas, x+30, y, buttons={1}))
                window.canvas.callbacks.process('button_release_event', MouseEvent(
                    'button_release_event', window.canvas, x+30, y, button=1))
                self.assertNotEqual(axis.get_xlim(), old)
                window.navigation.pan()
                errors.assert_not_called()
        finally:
            window.close()


if __name__ == '__main__':
    unittest.main()
