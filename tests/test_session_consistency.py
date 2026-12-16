"""Independent statistics checks and progression/selection UI behavior."""
import os
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
from pathlib import Path
import sys
import unittest
from math import sqrt
import numpy as np
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication
from data_extract import extract_data, DEFAULT_DATABASE
from session_analysis import LapTiming, SessionOverview, analyze_session, calculate_consistency
from session_overview import SessionOverviewPanel
from session_plot import format_lap_time


class ConsistencyTests(unittest.TestCase):
    def test_population_formula_selection_empty_and_single_lap(self):
        laps = tuple(LapTiming(i, (None, None, None), t, True, 'Valid')
                     for i, t in enumerate((60., 62., 64.), 1))
        invalid = LapTiming(4, (None, None, None), 400., False, 'Invalid')
        overview = SessionOverview(laps + (invalid,), laps[0], (None, None, None), None, 3)
        result = calculate_consistency(overview)
        self.assertEqual((result.mean, result.median, result.count), (62, 62, 3))
        self.assertAlmostEqual(result.population_stddev, sqrt(8/3))
        result = calculate_consistency(overview, {1, 3, 4})
        self.assertEqual((result.mean, result.median, result.population_stddev, result.count), (62, 62, 2, 2))
        result = calculate_consistency(overview, {3})
        self.assertEqual((result.mean, result.median, result.population_stddev, result.count), (64, 64, 0, 1))
        result = calculate_consistency(overview, {4, 99})
        self.assertEqual((result.mean, result.median, result.population_stddev, result.count), (None, None, None, 0))
        self.assertEqual(calculate_consistency(overview, []).count, 0)
        self.assertIs(overview.reference, laps[0])
        self.assertEqual(format_lap_time(125.4), '2:05.4')

    def test_all_recordings_against_numpy_and_recorded_values(self):
        paths = sorted(DEFAULT_DATABASE.parent.glob('*.duckdb'))
        if not paths:
            self.skipTest('Local recordings unavailable')
        from data_process import get_laps
        for path in paths:
            data = extract_data(path)
            raw_laps = get_laps(data)
            overview = analyze_session(data, raw_laps)
            for selection in (None, set(), {lap.number for lap in overview.laps if lap.number % 2}):
                result = calculate_consistency(overview, selection)
                # Read original sparse events, independently of the statistics implementation.
                values = []
                for raw, lap in zip(raw_laps, overview.laps):
                    if lap.valid and (selection is None or lap.number in selection):
                        events = data['events']['Lap Time']
                        values.append(float(events.loc[events.ts <= raw['end'], 'value'].iloc[-1]))
                self.assertEqual(result.count, len(values), path.name)
                if values:
                    self.assertAlmostEqual(result.mean, np.mean(values), places=10)
                    self.assertAlmostEqual(result.median, np.median(values), places=10)
                    self.assertAlmostEqual(result.population_stddev, np.std(values, ddof=0), places=10)
                else:
                    self.assertIsNone(result.population_stddev)

    def test_checkboxes_reset_graph_and_fastest_reference_independence(self):
        app = QApplication.instance() or QApplication([])
        panel = SessionOverviewPanel()
        try:
            if not DEFAULT_DATABASE.exists():
                self.skipTest('Local Spa recording unavailable')
            panel.set_recording(extract_data(DEFAULT_DATABASE), None)
            overview = panel.result
            reference = overview.reference
            row = next(i for i, lap in enumerate(overview.laps) if lap is reference)
            self.assertEqual(panel.consistency.count, 9)
            self.assertFalse(panel.table.item(0, panel.INCLUDE_COLUMN).flags() & Qt.ItemFlag.ItemIsEnabled)
            panel.table.item(row, panel.INCLUDE_COLUMN).setCheckState(Qt.CheckState.Unchecked)
            self.assertEqual(panel.consistency.count, 8)
            self.assertNotIn(reference.number, panel.consistency.included_laps)
            self.assertIs(panel.result.reference, reference)
            self.assertEqual(panel.result.theoretical_best, overview.theoretical_best)
            axis = panel.progression_figure.axes[0]
            labels = axis.get_legend_handles_labels()[1]
            self.assertIn('Excluded', labels)
            self.assertIn(f'Fastest valid · lap {reference.number}', labels)
            means = [line for line in axis.lines if line.get_label() == 'Mean']
            self.assertEqual(len(means), 1)
            self.assertEqual(means[0].get_linestyle(), '--')
            self.assertAlmostEqual(means[0].get_ydata()[0], panel.consistency.mean)
            panel.differences.setChecked(True)
            self.assertEqual(panel.table.item(row, panel.INCLUDE_COLUMN).checkState(), Qt.CheckState.Unchecked)
            for i, lap in enumerate(overview.laps):
                if lap.valid:
                    panel.table.item(i, panel.INCLUDE_COLUMN).setCheckState(Qt.CheckState.Unchecked)
            self.assertEqual(panel.consistency.count, 0)
            self.assertIsNone(panel.consistency.mean)
            self.assertFalse(any(line.get_label() == 'Mean' for line in axis.lines))
            panel.reset_button.click()
            self.assertEqual(panel.consistency.count, 9)
            self.assertIs(panel.result.reference, reference)
            app.processEvents()
            panel.set_recording(extract_data(DEFAULT_DATABASE), None)
            self.assertEqual(panel.consistency.count, 9)
        finally:
            panel.close()
