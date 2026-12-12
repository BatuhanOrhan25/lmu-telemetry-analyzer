"""Distance interpolation regression and native sample preservation."""
import sys
from pathlib import Path
import unittest
import numpy as np
import pandas as pd
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
from distance_process import distance_at_times, sample_timestamps
from data_process import channel_for_lap
from test_telemetry import recording

class DistanceTests(unittest.TestCase):
    def setUp(self):
        self.data = recording()
        self.data['channels']['Lap Dist'] = pd.DataFrame({'ts': [105.,105.1,105.2,105.3,105.4], 'value':[0.,10.,20.,30.,40.]})
        self.data['channel_info']['Lap Dist'] = {'frequency':10, 'unit':'m'}
        self.lap = {'start':105., 'end':105.5}

    def test_interpolation_no_extrapolation_and_original_values(self):
        result = distance_at_times(self.data,self.lap,[-.01,0,.05,.15,.4,.41])
        np.testing.assert_allclose(result,[np.nan,0,5,15,40,np.nan],atol=1e-10)
        self.data['channels']['Brake Pos'] = pd.DataFrame({'ts':[105.025,105.045], 'value':[77.,32.]})
        times, values = channel_for_lap(self.data,'Brake Pos',self.lap)
        np.testing.assert_allclose(distance_at_times(self.data,self.lap,times),[2.5,4.5])
        np.testing.assert_array_equal(values,[77,32])

    def test_missing_reversal_and_boundary(self):
        self.data['channels']['Lap Dist']['value'] = [0,10,np.nan,5,40]
        result = distance_at_times(self.data,self.lap,[.05,.15,.25,.35,.4])
        np.testing.assert_allclose(result,[5,np.nan,np.nan,np.nan,40])
        np.testing.assert_allclose(distance_at_times(self.data,{'start':105.1,'end':105.3},[0,.15]),[10,np.nan])

    def test_gap_and_clock_offsets(self):
        self.data['channels']['Lap Dist']['ts'] = [105.,105.1,105.4,105.5,105.6]
        self.assertTrue(np.isnan(distance_at_times(self.data,self.lap,[.25])[0]))
        self.data['sample_clock'] = np.arange(100,120,.01)
        self.data['clock_frequency'] = 100
        np.testing.assert_allclose(sample_timestamps(self.data,'Engine RPM')[:3],[100,100.5,101])
        self.data['channel_info']['Engine RPM']['start_time'] = 101
        self.assertEqual(sample_timestamps(self.data,'Engine RPM')[0],101)

if __name__ == '__main__': unittest.main()
