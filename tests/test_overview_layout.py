"""Exercise the redesigned Overview controls through actual Qt input events."""
import os
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
from pathlib import Path
import sys
import unittest
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QStyleOptionViewItem
from data_extract import extract_data, DEFAULT_DATABASE
from session_overview import SessionOverviewPanel, timing
from theme import apply_theme


class OverviewLayoutTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        apply_theme(cls.app)
        if not DEFAULT_DATABASE.exists():
            raise unittest.SkipTest('Local Spa recording unavailable')
        cls.data = extract_data(DEFAULT_DATABASE)

    def test_centered_checkbox_cards_segmented_modes_and_reset(self):
        panel = SessionOverviewPanel()
        panel.resize(940, 700)
        panel.set_recording(self.data, None)
        panel.show()
        self.app.processEvents()
        try:
            result = panel.result
            reference = result.reference
            self.assertEqual(panel.fastest_card.value.text(), timing(reference.total))
            self.assertIn(f'Lap {reference.number}', panel.fastest_card.detail.text())
            self.assertEqual(panel.theoretical_card.value.text(), timing(result.theoretical_best))
            self.assertIn(f'{result.theoretical_best-reference.total:+.3f}', panel.theoretical_card.detail.text())
            self.assertFalse(panel.table.showGrid())
            self.assertTrue(panel.table.alternatingRowColors())
            self.assertEqual([panel.table.horizontalHeaderItem(i).text() for i in range(7)],
                             ['Lap', 'S1', 'S2', 'S3', 'Lap Time', 'Delta', 'Include'])
            table = panel.table
            item = table.item(1, 6)
            rect = table.visualItemRect(item)
            option = QStyleOptionViewItem()
            option.rect, option.widget = rect, table
            self.assertEqual(table.itemDelegate().checkbox_rect(option, table).center(), rect.center())
            QTest.mouseClick(table.viewport(), Qt.MouseButton.LeftButton, pos=rect.center())
            self.app.processEvents()
            self.assertEqual(item.checkState(), Qt.CheckState.Unchecked)
            self.assertEqual(panel.consistency.count, 8)
            self.assertEqual(panel.average_card.value.text(), timing(panel.consistency.mean))
            self.assertEqual(panel.average_card.detail.text(), f'Median {timing(panel.consistency.median)}')
            self.assertEqual(panel.deviation_card.value.text(), f'{panel.consistency.population_stddev:.3f} s')
            self.assertEqual(panel.deviation_card.detail.text(), '8 laps selected')
            table.setCurrentCell(1, 6)
            QTest.keyClick(table, Qt.Key.Key_Space)
            self.assertEqual(panel.consistency.count, 9)
            self.assertEqual(item.checkState(), Qt.CheckState.Checked)
            # Invalid rows stay excluded even when clicked or reached by keyboard.
            table.scrollToItem(table.item(0, 6))
            self.app.processEvents()
            QTest.mouseClick(table.viewport(), Qt.MouseButton.LeftButton,
                             pos=table.visualItemRect(table.item(0, 6)).center())
            table.setCurrentCell(0, 6)
            QTest.keyClick(table, Qt.Key.Key_Space)
            self.assertEqual(panel.consistency.count, 9)
            QTest.mouseClick(panel.differences, Qt.MouseButton.LeftButton)
            self.assertTrue(panel.differences.isChecked())
            self.assertFalse(panel.sector_times.isChecked())
            self.assertIn(' s', table.item(1, 1).text())
            QTest.mouseClick(panel.sector_times, Qt.MouseButton.LeftButton)
            self.assertFalse(panel.differences.isChecked())
            self.assertEqual(table.item(1, 1).text(), timing(result.laps[1].sectors[0]))
            for row, lap in enumerate(result.laps):
                if lap.valid:
                    table.item(row, 6).setCheckState(Qt.CheckState.Unchecked)
            self.assertEqual(panel.average_card.value.text(), '—')
            self.assertEqual(panel.average_card.detail.text(), 'Median —')
            self.assertEqual(panel.deviation_card.value.text(), '—')
            self.assertEqual(panel.deviation_card.detail.text(), '0 laps selected')
            self.assertIs(panel.result.reference, reference)
            self.assertEqual(panel.fastest_card.value.text(), timing(reference.total))
            self.assertEqual(panel.theoretical_card.value.text(), timing(result.theoretical_best))
            panel.reset_button.click()
            self.assertEqual(panel.consistency.count, 9)
            # Four horizontal cards remain visible without clipping the values.
            for width in (740, 940, 1200):
                panel.resize(width, 700)
                self.app.processEvents()
                cards = (panel.fastest_card, panel.theoretical_card, panel.average_card, panel.deviation_card)
                self.assertEqual(len({card.y() for card in cards}), 1)
                self.assertTrue(all(card.value.fontMetrics().horizontalAdvance(card.value.text()) <= card.value.width() for card in cards))
            panel.splitter.setSizes([180, 400])
            self.app.processEvents()
            self.assertGreater(panel.splitter.sizes()[1], panel.splitter.sizes()[0])
            self.assertIn('No explicit lap-validity flag', panel.validity_note.toolTip())
        finally:
            panel.close()
