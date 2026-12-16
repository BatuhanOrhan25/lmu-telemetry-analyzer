"""Recorded sector boundaries, safe distance coverage and table-to-Driving interaction."""
import os
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
from pathlib import Path
import sys
import unittest
from unittest.mock import patch
import numpy as np
import pandas as pd
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication
from data_extract import extract_data, DEFAULT_DATABASE
from data_process import get_laps, channel_for_lap
from distance_process import sample_timestamps
from session_analysis import sector_navigation_ranges
from gui import TelemetryWindow


def synthetic():
    times = np.round(np.arange(100, 141, .1), 4)
    data = {
        'recording_start': 100.,
        'channels': {'Lap Dist': pd.DataFrame({'ts': times, 'value': 2*np.maximum(times-110, 0)**2})},
        'channel_info': {'Lap Dist': {'frequency': 10, 'unit': 'm'}},
        'events': {},
    }
    for name, ts, values in [
        ('Lap', [100, 110, 140], [0, 1, 2]),
        ('Lap Time', [100, 140], [0, 30]),
        ('Current Sector', [100, 110, 115, 129, 140], [1, 1, 2, 0, 1]),
        ('Current Sector1', [100, 115], [0, 5]),
        ('Current Sector2', [100, 129], [0, 19]),
        ('Last Sector1', [100, 140], [0, 5]),
        ('Last Sector2', [100, 140], [0, 19]),
    ]:
        data['events'][name] = pd.DataFrame({'ts': ts, 'value': values})
    return data


class BoundaryTests(unittest.TestCase):
    def test_nonuniform_sectors_and_supported_finish(self):
        data = synthetic()
        lap = get_laps(data)[1]
        ranges = sector_navigation_ranges(data, lap)
        for value in ranges:
            self.assertIsNotNone(value)
        self.assertEqual(ranges[0].elapsed, (0, 5))
        self.assertEqual(ranges[1].elapsed, (5, 19))
        np.testing.assert_allclose(ranges[0].distance, [0, 50])
        np.testing.assert_allclose(ranges[1].distance, [50, 722])
        np.testing.assert_allclose(ranges[2].distance, [722, 2*29.9**2])
        self.assertLess(ranges[2].elapsed[1], 30)  # No finish-line extrapolation.

    def test_missing_conflicting_crossings_gaps_and_partial_lap(self):
        data = synthetic()
        lap = get_laps(data)[1]
        partial = dict(lap, complete=False, end=130)
        ranges = sector_navigation_ranges(data, partial)
        self.assertIsNotNone(ranges[0])
        self.assertIsNotNone(ranges[1])
        self.assertIsNone(ranges[2])
        data['events']['Last Sector1'].loc[1, 'value'] = 7
        ranges = sector_navigation_ranges(data, lap)
        self.assertEqual(ranges[:2], (None, None))
        self.assertIsNotNone(ranges[2])
        data = synthetic()
        samples = data['channels']['Lap Dist']
        data['channels']['Lap Dist'] = samples.loc[(samples.ts < 114.8) | (samples.ts > 115.2)]
        ranges = sector_navigation_ranges(data, lap)
        self.assertEqual(ranges[:2], (None, None))
        self.assertIsNotNone(ranges[2])
        data['events']['Current Sector'].loc[3, 'value'] = 2
        self.assertEqual(sector_navigation_ranges(data, lap), (None, None, None))
        del data['events']['Current Sector']
        self.assertEqual(sector_navigation_ranges(data, lap), (None, None, None))
        data = synthetic()
        self.assertEqual(sector_navigation_ranges(data, dict(lap, out_lap=True)), (None, None, None))
        del data['channels']['Lap Dist']
        self.assertEqual(sector_navigation_ranges(data, lap), (None, None, None))

    def test_all_recordings_against_native_distance_interpolation(self):
        paths = sorted(DEFAULT_DATABASE.parent.glob('*.duckdb'))
        if not paths:
            self.skipTest('Local recordings unavailable')
        count = 0
        for path in paths:
            data = extract_data(path)
            for lap in get_laps(data):
                ranges = sector_navigation_ranges(data, lap)
                times = sample_timestamps(data, 'Lap Dist')
                samples = data['channels']['Lap Dist']['value'].to_numpy()
                inside = (times >= lap['start']) & (times < lap['end'])
                times, samples = times[inside], samples[inside]
                events = data['events']['Current Sector']
                for bounds in ranges:
                    if bounds is None:
                        continue
                    count += 1
                    for elapsed, distance in zip(bounds.elapsed, bounds.distance):
                        absolute = elapsed + lap['start']
                        self.assertAlmostEqual(distance, np.interp(absolute, times, samples), places=7)
                        if elapsed > .1 and lap['end']-absolute > .1:
                            self.assertTrue(((events.ts-absolute).abs() < 1e-6).any())
        self.assertEqual(count, 113)


class NavigationUiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def double_click(self, window, row, column):
        window.tabs.setCurrentIndex(0)
        table = window.overview.table
        table.scrollToItem(table.item(row, column))
        self.app.processEvents()
        # QTest.mouseDClick emits the second press; supply the initial click too.
        QTest.mouseClick(table.viewport(), Qt.MouseButton.LeftButton,
                         pos=table.visualItemRect(table.item(row, column)).center())
        QTest.mouseDClick(table.viewport(), Qt.MouseButton.LeftButton,
                         pos=table.visualItemRect(table.item(row, column)).center())
        self.app.processEvents()

    def test_sector_double_click_reference_zoom_map_and_full_lap(self):
        paths = [DEFAULT_DATABASE,
                 DEFAULT_DATABASE.parent / 'Autodromo Enzo e Dino Ferrari_P_2026-12-05T17_54_34Z.duckdb',
                 DEFAULT_DATABASE.parent / 'Circuit de la Sarthe_R_2026-12-11T17_14_43Z.duckdb']
        if not all(path.exists() for path in paths):
            self.skipTest('Local recordings unavailable')
        window = TelemetryWindow()
        window.show()
        try:
            with patch('gui.QMessageBox.critical') as errors:
                for path in paths:
                    data = extract_data(path)
                    laps = get_laps(data)
                    window.set_recording(data, laps, path)
                    window.loading_finished()
                    reference = window.overview.result.reference
                    reference_row = next(i for i, lap in enumerate(laps) if lap['number'] == reference.number)
                    # Removing the fastest lap from statistics must not alter navigation's reference.
                    window.overview.table.item(reference_row, 6).setCheckState(Qt.CheckState.Unchecked)
                    for sector in (1, 2, 3):
                        window.horizontal_axis.setCurrentText('Time')
                        window.compare_button.setChecked(False)
                        window.reference_lap.setCurrentIndex(1)
                        self.double_click(window, 2, sector)
                        self.assertEqual(window.tabs.currentIndex(), 1)
                        self.assertEqual(window.lap_list.currentRow(), 2)
                        self.assertEqual(window.selected_lap.currentIndex(), 2)
                        self.assertEqual(window.reference_lap.currentIndex(), reference_row)
                        self.assertTrue(window.compare_button.isChecked())
                        self.assertEqual(window.horizontal_axis.currentText(), 'Distance')
                        bounds = window.overview.navigation_ranges[2][sector-1]
                        for figure in window.telemetry_figures:
                            for axis in figure.axes:
                                np.testing.assert_allclose(axis.get_xlim(), bounds.distance)
                        self.assertGreater(len(window.circuit_panel.sector_highlight.get_segments()), 0)
                        self.assertIn(f'SECTOR {sector}', window.circuit_panel.title.text())
                        # Selection and navigation never modify native processed throttle values.
                        np.testing.assert_array_equal(window.figure.channel_axes['Throttle Pos'].lines[0].get_ydata(),
                                                      channel_for_lap(data, 'Throttle Pos', laps[2])[1])
                    self.double_click(window, 2, 4)
                    self.assertEqual(window.tabs.currentIndex(), 1)
                    self.assertEqual(window.figure.axes[0].get_xlim()[0], 0)
                    self.assertGreater(window.figure.axes[0].get_xlim()[1], bounds.distance[1])
                    self.assertEqual(len(window.circuit_panel.sector_highlight.get_segments()), 0)
                    self.assertNotIn('SECTOR', window.circuit_panel.title.text())
                    self.double_click(window, 2, 2)
                    window.reset_telemetry_zoom()
                    self.assertEqual(len(window.circuit_panel.sector_highlight.get_segments()), 0)
                errors.assert_not_called()
        finally:
            window.close()

    def test_disabled_navigation_does_not_change_selection(self):
        if not DEFAULT_DATABASE.exists():
            self.skipTest('Local recording unavailable')
        window = TelemetryWindow()
        try:
            data = extract_data(DEFAULT_DATABASE)
            del data['events']['Current Sector']
            window.set_recording(data, get_laps(data), DEFAULT_DATABASE)
            window.figure.axes[0].set_xlim(100, 200)
            old_row = window.lap_list.currentRow()
            item = window.overview.table.item(2, 2)
            self.assertIsNone(item.data(Qt.ItemDataRole.UserRole))
            self.assertIn('unavailable', item.toolTip())
            window.overview.activate_cell(2, 2)
            window.navigate_from_overview(2, 2)
            self.assertEqual(window.tabs.currentIndex(), 0)
            self.assertEqual(window.lap_list.currentRow(), old_row)
            np.testing.assert_allclose(window.figure.axes[0].get_xlim(), [100, 200])
        finally:
            window.close()
