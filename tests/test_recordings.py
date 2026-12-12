"""Integration checks against the repository's recorded sessions and Qt app."""
import os
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
from pathlib import Path
import sys
import time
import unittest
from unittest.mock import patch
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from PySide6.QtWidgets import QApplication
from gui import TelemetryWindow
from data_process import channel_for_lap
from distance_process import distance_at_times, sample_timestamps

class RecordingTests(unittest.TestCase):
    def test_real_recordings_in_application(self):
        app = QApplication.instance() or QApplication([])
        paths = sorted((Path(__file__).resolve().parents[1]/'data').glob('*.duckdb'))
        if not paths: self.skipTest('Local telemetry recordings unavailable')
        window = TelemetryWindow()
        window.show()
        try:
            with patch('gui.QMessageBox.critical') as errors:
                for path in paths:
                    window.load_database(path)
                    deadline = time.monotonic()+20
                    while not window.open_action.isEnabled() and time.monotonic()<deadline:
                        app.processEvents()
                        time.sleep(.01)
                    self.assertTrue(window.open_action.isEnabled())
                    self.assertEqual(window.database,path)
                    window.horizontal_axis.setCurrentText('Distance')
                    window.compare_button.setChecked(True)
                    for row,lap in enumerate(window.laps):
                        window.lap_list.setCurrentRow(row)
                        app.processEvents()
                        for name in ['Brake Pos','Throttle Pos','Steering Pos']:
                            axis = window.figure.channel_axes[name]
                            times, values = channel_for_lap(window.data,name,lap)
                            x = axis.lines[0].get_xdata()
                            np.testing.assert_array_equal(axis.lines[0].get_ydata(),values)
                            np.testing.assert_array_equal(x,distance_at_times(window.data,lap,times))
                            valid = np.isfinite(x)
                            self.assertTrue(np.all(np.diff(x[valid])>=0))
                            # Independently verify every usable sample against its two native distance neighbours.
                            dt = sample_timestamps(window.data,'Lap Dist')
                            dv = window.data['channels']['Lap Dist']['value'].to_numpy()
                            q = times[valid]+lap['start']
                            right = np.searchsorted(dt,q,side='right')
                            right = np.minimum(right,len(dt)-1)
                            left = np.maximum(right-1,0)
                            expected = dv[left]+(dv[right]-dv[left])*(q-dt[left])/(dt[right]-dt[left])
                            np.testing.assert_allclose(x[valid],expected,atol=1e-8)
                    self.assertEqual(window.figure.channel_axes['Steering Pos'].get_xlabel(),'Lap distance (m)')
                    if path.name.endswith('12_58_50Z.duckdb'):
                        window.lap_list.setCurrentRow(2)
                        app.processEvents()
                        window.grab().save('/tmp/lmu-distance-application.png')
                    window.horizontal_axis.setCurrentText('Time')
                errors.assert_not_called()
        finally:
            window.close()
