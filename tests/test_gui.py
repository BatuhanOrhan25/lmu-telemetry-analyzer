"""Exercise Qt controls without requiring a display server."""

import os
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')

from pathlib import Path
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
from PySide6.QtWidgets import QApplication
from PySide6.QtTest import QTest
from gui import TelemetryWindow
from test_telemetry import recording


class GuiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def wait_loaded(self, window):
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline:
            self.app.processEvents()
            if window.loader.isFinished() and window.open_action.isEnabled():
                return
            QTest.qWait(10)
        self.fail('Recording loader did not finish')

    def test_load_select_export_and_failed_reopen(self):
        window = TelemetryWindow()
        window.show()
        self.app.processEvents()
        try:
            with patch('gui.extract_data', return_value=recording()):
                window.load_database('example.duckdb')
                self.wait_loaded(window)
            self.assertEqual(window.lap_list.count(), 4)
            self.assertTrue(window.laps[window.lap_list.currentRow()]['best'])
            window.lap_list.setCurrentRow(1)
            window.compare_button.click()
            self.assertTrue(all(len(axis.lines) == 2 for axis in window.figure.axes))
            self.assertEqual(window.figure.axes[0].lines[1].get_linestyle(), '--')
            window.lap_list.setCurrentRow(2)
            self.assertTrue(all(len(axis.lines) == 1 for axis in window.figure.axes))
            window.lap_list.setCurrentRow(3)
            self.assertTrue(all(len(axis.lines) == 2 for axis in window.figure.axes))
            window.compare_button.click()
            self.assertTrue(all(len(axis.lines) == 1 for axis in window.figure.axes))
            for row in (0, 3, 1, 2):
                window.lap_list.setCurrentRow(row)
                self.app.processEvents()
                self.assertEqual(len(window.figure.axes), 5)
            # Replacing the figure must retain the actual canvas dimensions.
            self.assertAlmostEqual(window.figure.bbox.width, window.canvas.width(), delta=2)
            self.assertAlmostEqual(window.figure.bbox.height, window.canvas.height(), delta=2)
            with tempfile.TemporaryDirectory() as folder:
                target = Path(folder) / 'displayed.png'
                window.figure.axes[0].set_xlim(1, 2)
                with patch('gui.QFileDialog.getSaveFileName', return_value=(str(target), 'PNG image (*.png)')):
                    window.choose_export()
                self.assertTrue(target.exists())
                self.assertEqual(window.figure.axes[0].get_xlim(), (1, 2))
            old_data = window.data
            with patch('gui.extract_data', side_effect=ValueError('Invalid recording')), \
                 patch('gui.QMessageBox.critical') as error:
                window.load_database('broken.duckdb')
                self.wait_loaded(window)
                error.assert_called_once()
            self.assertIs(window.data, old_data)
            self.assertTrue(window.export_action.isEnabled())
        finally:
            window.close()


if __name__ == '__main__':
    unittest.main()
