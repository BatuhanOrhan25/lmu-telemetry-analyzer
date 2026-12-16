"""Driving/Powertrain workspace and arbitrary-reference regression on Spa."""
import os
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
import sys
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import numpy as np
import pandas as pd
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
from PySide6.QtWidgets import QApplication
from matplotlib.backend_bases import MouseEvent
from gui import TelemetryWindow
from data_extract import extract_data, DEFAULT_DATABASE
from data_process import get_laps, channel_for_lap, gears_for_lap
from lap_delta import calculate_lap_delta
from distance_process import distance_at_times


class AnalysisWorkspaceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        if not DEFAULT_DATABASE.exists():
            raise unittest.SkipTest('Local Spa recording unavailable')
        cls.data = extract_data(DEFAULT_DATABASE)
        cls.laps = get_laps(cls.data)

    def setUp(self):
        self.dialogs = patch('gui.QMessageBox.critical')
        self.errors = self.dialogs.start()
        self.window = TelemetryWindow()
        self.window.show()
        self.window.set_recording(self.data, self.laps, DEFAULT_DATABASE, 2)
        self.window.loading_finished()
        self.app.processEvents()

    def tearDown(self):
        self.window.close()
        self.errors.assert_not_called()
        self.dialogs.stop()

    def test_arbitrary_reference_traces_delta_gear_gg_and_partial_laps(self):
        w = self.window
        best_index = next(i for i, lap in enumerate(self.laps) if lap['best'])
        self.assertEqual(w.reference_lap.currentIndex(), best_index)
        self.assertEqual([w.tabs.tabText(i) for i in range(4)], ['Overview', 'Driving', 'Powertrain', 'G-G Diagram'])
        self.assertEqual(w.tabs.currentIndex(), 0)
        self.assertEqual(w.overview.table.rowCount(), len(self.laps))
        overview_reference = w.overview.result.reference
        raw = self.data['channels']['Throttle Pos'].copy(deep=True)
        w.reference_lap.setCurrentIndex(1)
        self.assertIs(w.overview.result.reference, overview_reference)
        selected, reference = self.laps[2], self.laps[1]
        expected = calculate_lap_delta(self.data, selected, reference)
        np.testing.assert_allclose(w.figure.delta_result.delta, expected.delta, equal_nan=True)
        self.assertIn(f"{selected['duration']-reference['duration']:+.3f}", w.total_delta.text())
        self.assertIn('BEST', w.lap_list.item(best_index).text())
        self.assertIn('Reference lap 1', w.gg_figure.axes[0].get_legend_handles_labels()[1])
        for figure in w.telemetry_figures:
            for name, axis in figure.channel_axes.items():
                if name in ('Delta', 'Gear'):
                    continue
                for line, lap, style in zip(axis.lines, [selected, reference], ['-', '--']):
                    times, values = channel_for_lap(self.data, name, lap)
                    np.testing.assert_array_equal(line.get_xdata(), distance_at_times(self.data, lap, times))
                    np.testing.assert_array_equal(line.get_ydata(), values)
                    self.assertEqual(line.get_linestyle(), style)
        gear_axis = w.power_figure.channel_axes['Gear']
        self.assertEqual(len(gear_axis.lines), 2)
        for line, lap in zip(gear_axis.lines, [selected, reference]):
            self.assertTrue(set(line.get_ydata()).issubset(set(gears_for_lap(self.data, lap)[1])))
        # Reference stays independent when the selected combo or lap list changes.
        w.selected_lap.setCurrentIndex(3)
        self.assertEqual(w.lap_list.currentRow(), 3)
        self.assertEqual(w.reference_lap.currentIndex(), 1)
        w.lap_list.setCurrentRow(2)
        self.assertEqual(w.selected_lap.currentIndex(), 2)
        w.reference_lap.setCurrentIndex(len(self.laps)-1)
        self.assertGreater(np.isfinite(w.figure.delta_result.delta).sum(), 0)
        self.assertIn('reference lap incomplete', w.figure.delta_result.diagnostic)
        self.assertIn('unavailable', w.total_delta.text())
        w.reference_lap.setCurrentIndex(1)
        w.selected_lap.setCurrentIndex(len(self.laps)-1)
        self.assertIn('selected lap incomplete', w.figure.delta_result.diagnostic)
        w.compare_button.setChecked(False)
        self.assertFalse(w.reference_lap.isEnabled())
        self.assertEqual(len(w.figure.delta_result.delta), 0)
        self.assertEqual(len(w.gg_figure.axes[0].collections), 1)
        for figure in w.telemetry_figures:
            for name, axis in figure.channel_axes.items():
                if name != 'Delta':
                    self.assertEqual(len(axis.lines), 1)
        pd.testing.assert_frame_equal(raw, self.data['channels']['Throttle Pos'])

    def test_visibility_layout_sidebar_zoom_and_cursor_across_tabs(self):
        w = self.window
        for mode, limits, coordinate in [('Distance', (2200, 4200), 3000), ('Time', (20, 80), 50)]:
            w.horizontal_axis.setCurrentText(mode)
            w.power_figure.axes[1].set_xlim(limits)
            w.tabs.setCurrentIndex(2)
            self.app.processEvents()
            w.power_canvas.draw()
            axis = w.power_figure.channel_axes['Ground Speed']
            x, y = axis.transData.transform((coordinate, 200))
            event = MouseEvent('motion_notify_event', w.power_canvas, x, y)
            w.power_canvas.callbacks.process('motion_notify_event', event)
            distance = coordinate if mode == 'Distance' else distance_at_times(self.data, self.laps[2], [coordinate])[0]
            delta = w.figure.delta_result.at(distance)
            self.assertIn(f'Δ {delta:+.3f} s', w.circuit_panel.readout.text())
            for artist in w.circuit_panel.cursor_artists:
                self.assertAlmostEqual(artist.get_segments()[0][0, 0], event.xdata)
            w.power_canvas.callbacks.process('scroll_event', MouseEvent(
                'scroll_event', w.power_canvas, x, y, button='up', step=1))
            saved = w.power_figure.axes[0].get_xlim()
            w.tabs.setCurrentIndex(1)
            w.reference_lap.setCurrentIndex(1 if w.reference_lap.currentIndex() != 1 else 3)
            np.testing.assert_allclose(w.figure.axes[0].get_xlim(), saved)
            np.testing.assert_allclose(w.power_figure.axes[0].get_xlim(), saved)
            # Visibility changes reclaim the row without resetting zoom.
            check = w.figure.visibility_controls['Throttle Pos']
            before = w.figure.channel_axes['Brake Pos'].get_position().height
            check.setChecked(False)
            self.assertFalse(w.figure.channel_axes['Throttle Pos'].get_visible())
            self.assertGreater(w.figure.channel_axes['Brake Pos'].get_position().height, before)
            np.testing.assert_allclose(w.figure.axes[0].get_xlim(), saved)
            check.setChecked(True)
            w.reset_zoom_button.click()
            self.assertEqual(w.figure.axes[0].get_xlim()[0], 0)
        for figure in w.telemetry_figures:
            visible = [axis for axis in figure.axes if axis.get_visible()]
            figure.canvas.draw()
            for axis in visible[:-1]:
                self.assertFalse(any(label.get_visible() for label in axis.get_xticklabels()))
                self.assertEqual(axis.get_xlabel(), '')
            self.assertTrue(visible[-1].get_xlabel())
        self.assertLess(w.figure.delta_axis.get_position().height,
                        w.figure.channel_axes['Ground Speed'].get_position().height)
        w.figure.visibility_controls['Steering Pos'].setChecked(False)
        self.assertTrue(w.figure.channel_axes['Throttle Pos'].get_xlabel())
        w.metadata_toggle.click()
        self.assertTrue(w.metadata_panel.isVisible())
        w.metadata_toggle.click()
        self.assertFalse(w.metadata_panel.isVisible())
        w.resize(1280, 800)
        self.app.processEvents()
        self.assertEqual((w.width(), w.height()), (1280, 800))
        original = w.splitter.sizes()[0]
        w.splitter.setSizes([original+60, 1000])
        self.assertNotEqual(w.splitter.sizes()[0], original)
        for check in w.figure.visibility_controls.values():
            check.setChecked(False)
        self.assertTrue(w.figure._empty_message.get_visible())
        w.figure.visibility_controls['Delta'].setChecked(True)
        self.assertTrue(w.figure.delta_axis.get_xlabel())

    def test_active_tab_exports_and_spa_screenshots(self):
        w = self.window
        w.reference_lap.setCurrentIndex(1)
        with tempfile.TemporaryDirectory() as folder:
            for index, suffix in enumerate(('png', 'pdf', 'svg')):
                w.tabs.setCurrentIndex(index + 1)
                self.app.processEvents()
                figure = [w.figure, w.power_figure, w.gg_figure][index]
                limits = figure.axes[0].get_xlim()
                target = Path(folder) / f'analysis.{suffix}'
                with patch('gui.QFileDialog.getSaveFileName', return_value=(str(target), '')):
                    w.choose_export()
                self.assertGreater(target.stat().st_size, 1000)
                self.assertEqual(figure.axes[0].get_xlim(), limits)
                if index < 2:
                    w.circuit_panel.navigate(3000)
                    self.app.processEvents()
                    w.grab().save(f'/tmp/lmu-redesign-{index}.png')
