"""Offline projection, GPS gaps and actual Matplotlib interaction tests."""
import os
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
from pathlib import Path
import sys
import unittest
from unittest.mock import patch
import numpy as np
import pandas as pd
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
from track_map import EARTH_RADIUS, reconstruct_track, interpolate_segments
from data_process import get_laps
from distance_process import distance_at_times
from test_telemetry import recording


class TrackMapTests(unittest.TestCase):
    def test_projection_best_lap_and_missing_gps(self):
        data = recording()
        ts = np.arange(100, 120, .1)
        for name, values in [('GPS Latitude', 60 + (ts-100)*.0001),
                             ('GPS Longitude', (ts-100)*.0002),
                             ('Lap Dist', ((ts-100) % 5)*20)]:
            data['channels'][name] = pd.DataFrame({'ts': ts, 'value': values})
            data['channel_info'][name] = {'frequency': 10, 'unit': ''}
        track = reconstruct_track(data)
        self.assertEqual(track.lap_number, 2)
        finite = np.flatnonzero(np.isfinite(track.x))
        a,b = finite[:2]
        self.assertAlmostEqual(track.x[b]-track.x[a], EARTH_RADIUS*np.cos(track.latitude_ref)*np.deg2rad(.00002),places=6)
        self.assertAlmostEqual(track.y[b]-track.y[a], EARTH_RADIUS*np.deg2rad(.00001),places=6)
        gap = np.flatnonzero((ts > 111) & (ts < 111.4))
        data['channels']['GPS Longitude'].loc[gap,'value'] = np.nan
        track = reconstruct_track(data)
        self.assertTrue(np.isnan(track.position(25)[0][0]))
        self.assertTrue(np.isnan(track.position(-1)[0][0]))
        self.assertTrue(np.isnan(track.position(10000)[0][0]))
        data['events']['Lap'] = data['events']['Lap'].iloc[:1]
        self.assertIsNone(reconstruct_track(data))

    def test_segment_lookup_never_bridges_missing_or_large_gaps(self):
        np.testing.assert_allclose(interpolate_segments([.5,1.5,2.5,3.5],
            [0,1,2,3,4], [0,10,np.nan,30,40]), [5,np.nan,np.nan,35])
        self.assertTrue(np.isnan(interpolate_segments([2],[0,1,3,4],[0,1,3,4],1.5)[0]))

    def test_spa_map_and_mouse_events(self):
        from PySide6.QtWidgets import QApplication
        from matplotlib.backend_bases import MouseEvent
        from gui import TelemetryWindow
        from data_extract import extract_data, DEFAULT_DATABASE
        if not DEFAULT_DATABASE.exists():
            self.skipTest('Local Spa recording unavailable')
        app = QApplication.instance() or QApplication([])
        window = TelemetryWindow()
        window.show()
        try:
            with patch('gui.QMessageBox.critical') as errors:
                data = extract_data()
                window.set_recording(data,get_laps(data),DEFAULT_DATABASE,2)
                window.loading_finished()
                window.compare_button.setChecked(True)
                panel = window.circuit_panel
                self.assertEqual(panel.track.lap_number,7)
                self.assertEqual(panel.axis.get_aspect(),1.)
                valid = np.isfinite(panel.track.x)
                self.assertGreater(np.count_nonzero(valid),1200)
                self.assertGreater(np.ptp(panel.track.x[valid]),1000)
                self.assertGreater(np.ptp(panel.track.y[valid]),1900)
                for mode in ('Time','Distance'):
                    window.horizontal_axis.setCurrentText(mode)
                    app.processEvents()
                    window.canvas.draw()
                    panel.canvas.draw()
                    coordinate = 50. if mode=='Time' else 3000.
                    axis = window.figure.axes[2]
                    pixel = axis.transData.transform((coordinate,50.))
                    event = MouseEvent('motion_notify_event',window.canvas,*pixel)
                    window.canvas.callbacks.process('motion_notify_event',event)
                    expected = distance_at_times(data,window.laps[2],[coordinate])[0] if mode=='Time' else coordinate
                    x,y = panel.track.position(expected)
                    np.testing.assert_allclose(panel.marker.get_xdata(),x,atol=2.)
                    np.testing.assert_allclose(panel.marker.get_ydata(),y,atol=2.)
                    for cursor in panel.cursor_artists:
                        self.assertAlmostEqual(cursor.get_segments()[0][0,0],event.xdata,places=8)
                    # Click exactly on a reference trajectory sample, away from the crossing.
                    index = np.nanargmin(abs(panel.track.distance-4000))
                    pixel = panel.axis.transData.transform((panel.track.x[index],panel.track.y[index]))
                    event = MouseEvent('button_press_event',panel.canvas,*pixel,button=1)
                    panel.canvas.callbacks.process('button_press_event',event)
                    marker = np.array([panel.marker.get_xdata()[0],panel.marker.get_ydata()[0]])
                    np.testing.assert_allclose(marker,[panel.track.x[index],panel.track.y[index]],atol=15)
                panel.navigate(3000)
                app.processEvents()
                window.grab().save('/tmp/lmu-dashboard.png')
                window.figure.savefig('/tmp/lmu-dashboard-export.png')
                # A coverage gap hides the marker; the cursor still follows the selected plot.
                panel.navigate(100000)
                self.assertFalse(np.isfinite(np.asarray(panel.marker.get_xdata())).any())
                errors.assert_not_called()
        finally:
            window.close()

if __name__ == '__main__': unittest.main()
