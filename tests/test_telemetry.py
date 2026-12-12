"""Regression checks for time alignment, lap status and backend independence."""

import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
from contextlib import redirect_stderr
from io import StringIO

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
from data_process import channel_for_lap, clean_throttle_blips, gears_for_lap, get_laps
from data_plot import create_lap_figure, draw_lap, export_figure


def recording():
    names = ['Ground Speed', 'Brake Pos', 'Throttle Pos', 'Steering Pos', 'Engine RPM']
    return {
        'recording_start': 100.,
        'channels': {name: pd.DataFrame({'value': np.arange(40)}) for name in names},
        'channel_info': {name: {'frequency': 2, 'unit': ''} for name in names},
        'events': {
            'Lap': pd.DataFrame({'ts': [100., 105., 110., 115.], 'value': [0, 1, 2, 3]}),
            'Lap Time': pd.DataFrame({'ts': [105., 110., 115.], 'value': [5., 4.9, 4.8]}),
            'Gear': pd.DataFrame({'ts': [103., 106., 110.], 'value': [2, 3, 4]}),
        },
        'metadata': {},
    }


class TelemetryTests(unittest.TestCase):
    def test_frozen_headless_requires_external_database(self):
        from main import main
        errors = StringIO()
        with patch.object(sys, 'frozen', True, create=True), \
             patch.object(sys, 'argv', ['analyzer.exe', '--no-show']), \
             redirect_stderr(errors), self.assertRaises(SystemExit) as result:
            main()
        self.assertEqual(result.exception.code, 2)
        self.assertIn('Specify a DuckDB telemetry file', errors.getvalue())

    def test_best_lap_overlay_uses_relative_time_and_full_duration(self):
        data = recording()
        laps = get_laps(data)
        figure = create_lap_figure(data, laps[1])
        selected = dict(laps[1], end=106.)
        draw_lap(data, figure, figure.axes[:5], selected, figure.axes[5], comparison_lap=laps[2])
        self.assertTrue(all(len(axis.lines) == 2 for axis in figure.axes[:6]))
        times, values = channel_for_lap(data, 'Throttle Pos', laps[2])
        np.testing.assert_array_equal(figure.axes[2].lines[1].get_xdata(), times)
        np.testing.assert_array_equal(figure.axes[2].lines[1].get_ydata(), values)
        self.assertEqual(figure.axes[0].get_xlim(), (0, 5))
        draw_lap(data, figure, figure.axes[:5], laps[2], figure.axes[5], comparison_lap=laps[2])
        self.assertTrue(all(len(axis.lines) == 1 for axis in figure.axes[:6]))

    def test_throttle_shift_dips_and_spikes(self):
        gears = pd.DataFrame({'ts': [99., 100.04], 'value': [2, 3]})
        for raw in ([100, 100, 0, 0, 100, 100], [0, 0, 100, 100, 0, 0]):
            result = clean_throttle_blips(raw, 50, 100, gears)
            np.testing.assert_array_equal(result, np.full(6, raw[0]))
            self.assertEqual(raw[2], 100 - raw[0])

    def test_throttle_preserves_unrelated_sustained_and_subthreshold_changes(self):
        raw = [100, 100, 0, 0, 100, 100]
        unrelated = pd.DataFrame({'ts': [90., 91.], 'value': [2, 3]})
        repeated = pd.DataFrame({'ts': [99., 100.04], 'value': [2, 2]})
        shift = pd.DataFrame({'ts': [99., 100.04], 'value': [2, 3]})
        for events in (unrelated, repeated, shift.iloc[:1], shift.iloc[:0]):
            np.testing.assert_array_equal(clean_throttle_blips(raw, 50, 100, events), raw)
        np.testing.assert_array_equal(clean_throttle_blips(raw, 50, 100, shift, 6000), raw)
        sustained = [100, 100] + [0] * 30 + [100]
        np.testing.assert_array_equal(clean_throttle_blips(sustained, 50, 100, shift), sustained)

    def test_throttle_cleanup_before_lap_slice_preserves_raw(self):
        data = recording()
        data['channel_info']['Throttle Pos']['frequency'] = 50
        raw = np.array([100., 100., 0., 0., 100., 100.])
        data['channels']['Throttle Pos'] = pd.DataFrame({'value': raw})
        data['events']['Gear'] = pd.DataFrame({'ts': [99., 100.04], 'value': [2, 3]})
        _, values = channel_for_lap(data, 'Throttle Pos', {'start': 100.06, 'end': 100.12})
        np.testing.assert_array_equal(values, [100., 100., 100.])
        np.testing.assert_array_equal(data['channels']['Throttle Pos']['value'], raw)

    def test_laps_and_half_open_sample_bounds(self):
        data = recording()
        laps = get_laps(data)
        self.assertTrue(laps[0]['out_lap'])
        self.assertTrue(laps[2]['best'])
        self.assertFalse(laps[-1]['complete'])
        self.assertEqual(laps[2]['duration'], 4.8)
        times, values = channel_for_lap(data, 'Engine RPM', laps[1])
        np.testing.assert_array_equal(times, np.arange(0, 5, .5))
        np.testing.assert_array_equal(values, np.arange(10, 20))

    def test_discrete_gear_boundaries_and_empty_events(self):
        data = recording()
        lap = get_laps(data)[1]
        times, values = gears_for_lap(data, lap)
        np.testing.assert_array_equal(times, [0, 1, 5])
        np.testing.assert_array_equal(values, [2, 3, 3])
        data['events']['Gear'] = data['events']['Gear'].iloc[:0]
        self.assertEqual(len(gears_for_lap(data, lap)[0]), 0)

    def test_updates_keep_one_rpm_and_gear_axis_and_export_zoom(self):
        data = recording()
        laps = get_laps(data)
        figure = create_lap_figure(data, laps[1])
        for lap in laps:
            draw_lap(data, figure, figure.axes[:5], lap, figure.axes[5])
            self.assertEqual(len(figure.axes), 7)
            self.assertTrue(all(len(axis.lines) == 1 for axis in figure.axes[:6]))
        figure.axes[0].set_xlim(1, 2)
        with tempfile.TemporaryDirectory() as folder:
            for suffix in ('png', 'pdf', 'svg'):
                path = export_figure(figure, Path(folder) / f'lap.{suffix}')
                self.assertGreater(path.stat().st_size, 100)
                self.assertEqual(figure.axes[0].get_xlim(), (1, 2))

    def test_headless_plot_does_not_import_qt(self):
        env = dict(os.environ, PYTHONPATH=str(Path(__file__).resolve().parents[1] / 'src'))
        subprocess.run([sys.executable, '-c',
                        'import data_plot, sys; assert not any(n.startswith(("PySide6", "gui")) for n in sys.modules)'],
                       env=env, check=True)


if __name__ == '__main__':
    unittest.main()
