"""Official timing interpretation, sparse events and Overview regressions."""
import os
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
from pathlib import Path
import sys
import unittest
import pandas as pd
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
from data_extract import extract_data, DEFAULT_DATABASE
from session_analysis import analyze_session, sector_color, timing_differences
from session_overview import SessionOverviewPanel
from test_telemetry import recording


class SessionTests(unittest.TestCase):
    def synthetic(self):
        data = recording()
        for name, times, values in [
            ('Lap Time', [100, 110], [0, 5]),
            ('Last Sector1', [100, 110], [0, 1]),
            ('Last Sector2', [100, 110], [0, 3]),
            ('Current Sector1', [100, 106, 116], [0, 1, 1.1]),
            ('Current Sector2', [100, 108], [0, 3]),
        ]:
            data['events'][name] = pd.DataFrame({'ts': times, 'value': values})
        return data

    def test_sparse_equal_times_and_partial_do_not_reuse_current_splits(self):
        result = analyze_session(self.synthetic())
        self.assertEqual(result.valid_count, 2)
        self.assertEqual(result.laps[1].sectors, (1, 2, 2))
        self.assertEqual(result.laps[2].sectors, (1, 2, 2))
        self.assertEqual(result.laps[3].sectors, (1.1, None, None))
        self.assertEqual(result.reference.number, 1)
        self.assertEqual(result.theoretical_best, 5)
        self.assertEqual(timing_differences(result.laps[2], result.reference), ((0, 0, 0), 0))

    def test_zero_time_missing_splits_and_mismatched_duration(self):
        data = self.synthetic()
        data['events']['Lap Time'].loc[2] = [115, 0]
        data['events']['Last Sector2'].loc[2] = [115, 0]
        result = analyze_session(data)
        self.assertFalse(result.laps[2].valid)
        self.assertIsNone(result.laps[2].total)
        self.assertEqual(result.laps[2].sectors, (1, None, None))
        data['events']['Lap Time'].loc[2] = [115, 9]
        self.assertEqual(analyze_session(data).laps[2].status, 'Timing mismatch')
        data['events']['Lap Time']['value'] = 0
        result = analyze_session(data)
        self.assertIsNone(result.reference)
        self.assertIsNone(result.theoretical_best)

    def test_pit_out_and_impossible_cumulative_split(self):
        data = self.synthetic()
        data['events']['In Pits'] = pd.DataFrame({'ts': [100, 111, 116], 'value': [0, 1, 0]})
        result = analyze_session(data)
        self.assertFalse(result.laps[3].valid)
        self.assertEqual(result.laps[3].sectors, (None, None, None))
        data['events']['Last Sector2'].loc[1, 'value'] = 6
        result = analyze_session(data)
        self.assertEqual(result.laps[1].sectors, (1, None, None))
        self.assertTrue(result.laps[1].issues)
        self.assertIsNone(result.theoretical_best)

    def test_semantic_colors(self):
        self.assertEqual(sector_color(1, 2, 1, True), 'purple')
        self.assertEqual(sector_color(1.5, 2, 1, True), 'green')
        self.assertEqual(sector_color(3, 2, 1, True), 'red')
        self.assertEqual(sector_color(2, 2, 1, True), 'grey')
        self.assertEqual(sector_color(None, 2, 1, True), 'grey')

    def test_local_recordings(self):
        paths = sorted(DEFAULT_DATABASE.parent.glob('*.duckdb'))
        if not paths:
            self.skipTest('Local recordings unavailable')
        count = 0
        for path in paths:
            result = analyze_session(extract_data(path))
            for lap in result.laps:
                self.assertFalse(lap.issues, (path.name, lap))
                if lap.valid and None not in lap.sectors:
                    count += 1
                    self.assertAlmostEqual(sum(lap.sectors), lap.total, places=6)
            # Independently verify cumulative timing against the observed sector crossings.
            from data_process import get_laps
            data = extract_data(path)
            for lap in get_laps(data):
                if lap['out_lap']:
                    continue
                for i, sector in ((1, 2), (2, 0)):
                    for event in data['events'][f'Current Sector{i}'].itertuples():
                        if lap['start'] < event.ts < lap['end'] and event.value > 0:
                            self.assertLess(abs(event.value-(event.ts-lap['start'])), .05)
                            crossing = data['events']['Current Sector']
                            self.assertTrue(((crossing.ts-event.ts).abs().lt(1e-6) & crossing.value.eq(sector)).any())
            if '_Q_' in path.name and 'Spa' in path.name:
                self.assertEqual(result.laps[2].sectors[1:], (None, None))
            if 'Ferrari' in path.name:
                self.assertFalse(result.laps[8].valid)
                self.assertFalse(result.laps[9].valid)
                self.assertFalse(result.laps[12].valid)
        self.assertEqual(count, 32)

    def test_overview_toggle_and_independent_reference(self):
        from PySide6.QtWidgets import QApplication
        app = QApplication.instance() or QApplication([])
        panel = SessionOverviewPanel()
        try:
            panel.set_recording(self.synthetic(), None)
            self.assertEqual(panel.table.rowCount(), 4)
            self.assertIn('BEST', panel.table.item(1, 0).text())
            self.assertEqual(panel.table.item(1, 2).text(), '0:02.000')
            color = panel.table.item(1, 2).foreground().color().name()
            panel.differences.setChecked(True)
            self.assertEqual(panel.table.item(1, 2).text(), '+0.000 s')
            self.assertEqual(panel.table.item(1, 2).foreground().color().name(), color)
            self.assertEqual(panel.table.item(3, 3).text(), '—')
            app.processEvents()
        finally:
            panel.close()


if __name__ == '__main__':
    unittest.main()
