"""Numerical first crossing and dashboard delta regressions."""
import sys
from pathlib import Path
import unittest
import numpy as np
import pandas as pd
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
from lap_delta import calculate_lap_delta, elapsed_at_distance, forward_crossings
from test_telemetry import recording


def fixture(slower=12., complete=True):
    data = recording()
    best = dict(start=100., end=110., duration=10., complete=True, out_lap=False)
    selected = dict(start=120., end=120.+slower, duration=slower, complete=complete, out_lap=False)
    data['channels']['Lap Dist'] = pd.DataFrame({
        'ts': np.r_[np.linspace(100, 110, 101), np.linspace(120, 120+slower, 101)],
        'value': np.tile(np.arange(101.), 2)})
    data['channel_info']['Lap Dist'] = dict(frequency=5., unit='m')
    return data, selected, best


class DeltaTests(unittest.TestCase):
    def test_self_close_and_slow_laps_and_preservation(self):
        for duration in (9.5, 10.001, 12., 20.):
            data, selected, best = fixture(duration)
            before = data['channels']['Lap Dist'].copy(deep=True)
            result = calculate_lap_delta(data, selected, best)
            np.testing.assert_allclose(result.delta, np.arange(101) * (duration-10)/100, atol=1e-12)
            self.assertEqual(result.delta[0], 0.)
            self.assertAlmostEqual(result.delta[-1], selected['duration']-best['duration'])
            np.testing.assert_array_equal(calculate_lap_delta(data,best,best).delta, np.zeros(101))
            pd.testing.assert_frame_equal(before, data['channels']['Lap Dist'])

    def test_dwell_reversal_reset_missing_and_gap(self):
        data, lap, _ = fixture()
        lap.update(start=100., end=109.)
        data['channel_info']['Lap Dist']['frequency'] = 1.
        data['channels']['Lap Dist'] = pd.DataFrame({'ts': np.arange(100.,110.),
                                                   'value': [0,10,10,5,15,np.nan,20,0,25,30]})
        times = elapsed_at_distance(forward_crossings(data,lap), np.array([0.,5,10,11,15,17,20,21,25,30]))
        np.testing.assert_allclose(times, [0,.5,1,3.6,4,np.nan,6,7.84,8,9], atol=1e-12)
        data['channels']['Lap Dist'] = pd.DataFrame({'ts':[100.,101.,105.,106.], 'value':[0,10,20,30]})
        self.assertTrue(np.isnan(elapsed_at_distance(forward_crossings(data,lap),np.array([15.]))[0]))

    def test_stationary_delay_and_incomplete_coverage(self):
        data, lap, best = fixture()
        data['channel_info']['Lap Dist']['frequency'] = 1.
        data['channels']['Lap Dist'] = pd.DataFrame({'ts':[120.,121.,122.,123.], 'value':[0,10,10,20]})
        np.testing.assert_allclose(elapsed_at_distance(forward_crossings(data,lap), np.array([10.,15.])),[1.,2.5])
        data, lap, best = fixture(12., False)
        data['channels']['Lap Dist'] = data['channels']['Lap Dist'].iloc[:-30]
        result = calculate_lap_delta(data,lap,best)
        self.assertEqual(result.distance[-1],70.)
        self.assertIn('incomplete',result.diagnostic)
        self.assertTrue(np.isnan(result.at(71)))

    def test_duplicate_clock_and_zero_distance_departure(self):
        data, lap, _ = fixture()
        data['channels']['Lap Dist'] = pd.DataFrame({'ts':[120.1,120.2,120.3,120.4], 'value':[0,0,1,2]})
        self.assertEqual(elapsed_at_distance(forward_crossings(data,lap),np.array([0.]))[0],0)
        data['channels']['Lap Dist'] = pd.DataFrame({'ts':[120.,120.1,120.1,120.2,120.3], 'value':[0,1,2,3,4]})
        result = elapsed_at_distance(forward_crossings(data,lap),np.arange(5.))
        self.assertTrue(np.isnan(result[1:3]).all())
        data['channels']['Lap Dist'] = pd.DataFrame({'ts':[120.,np.nan,120.2,120.3], 'value':[0,1,2,3]})
        result = elapsed_at_distance(forward_crossings(data,lap),np.array([1.,2.,3.]))
        np.testing.assert_allclose(result,[np.nan,np.nan, .3])

    def test_actual_start_and_uncorrected_finish(self):
        data, lap, best = fixture()
        data['channels']['Lap Dist'] = data['channels']['Lap Dist'].drop(index=[0,101])
        result = calculate_lap_delta(data,lap,best)
        self.assertEqual(result.distance[0],0)
        self.assertEqual(result.delta[0],0)
        lap['duration'] += .025
        result = calculate_lap_delta(data,lap,best)
        self.assertAlmostEqual(result.delta[-1],2.)
        self.assertIn('discrepancy -0.0250 s',result.diagnostic)
        self.assertEqual(len(calculate_lap_delta(data,lap,None).distance),0)
