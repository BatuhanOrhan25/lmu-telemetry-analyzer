"""Qt presentation for the independent session timing results."""
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QAbstractItemView, QCheckBox, QHeaderView, QLabel, QTableWidget,
    QTableWidgetItem, QVBoxLayout, QWidget,
)
from session_analysis import analyze_session, sector_color, timing_differences

PALETTE = {'purple': '#C084FC', 'green': '#42D392', 'red': '#FF5C5C', 'grey': '#A1A1AA'}


def timing(value):
    if value is None:
        return '—'
    minutes, seconds = divmod(value, 60)
    return f'{int(minutes)}:{seconds:06.3f}'


class SessionOverviewPanel(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.result = None
        layout = QVBoxLayout(self)
        self.summary = QLabel('Open a recording to view session timings')
        self.summary.setWordWrap(True)
        self.summary.setStyleSheet('font-size: 16px; padding: 12px;')
        layout.addWidget(self.summary)
        self.differences = QCheckBox('Show individual sector differences to fastest valid lap')
        self.differences.toggled.connect(self.render)
        layout.addWidget(self.differences)
        legend = QLabel('Purple · session best valid sector    Green · faster    Red · slower    Grey · equal / unavailable\n'
                        'Valid = completed, positive recorded time consistent with lap boundaries; initial lap excluded. '
                        'No explicit validity flag is recorded. — = unavailable.')
        legend.setWordWrap(True)
        legend.setStyleSheet('color: #A1A1AA; padding: 8px;')
        layout.addWidget(legend)
        self.table = QTableWidget(0, 6)
        self.table.setHorizontalHeaderLabels(['Lap number', 'Sector 1', 'Sector 2', 'Sector 3', 'Total lap time', 'Total time difference'])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.table.verticalHeader().hide()
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        self.table.setStyleSheet('QTableWidget { background: #242428; gridline-color: #3F3F46; } '
                                 'QHeaderView::section { background: #2B2B30; color: #F4F4F5; padding: 10px; border: 1px solid #3F3F46; }')
        layout.addWidget(self.table, 1)

    def set_recording(self, data, laps):
        self.result = analyze_session(data, laps)
        result = self.result
        fastest = f'Lap {result.reference.number} · {timing(result.reference.total)}' if result.reference else '—'
        self.summary.setText(f'Fastest valid lap: {fastest}     |     Theoretical best: {timing(result.theoretical_best)}'
                             f'     |     Completed valid laps: {result.valid_count}')
        self.render()

    def render(self):
        if self.result is None:
            return
        result = self.result
        reference = result.reference
        self.table.setRowCount(len(result.laps))
        for row, lap in enumerate(result.laps):
            best_lap = lap is reference
            label = f'{lap.number} · BEST' if best_lap else f'{lap.number}'
            if not lap.valid:
                label += f' · {lap.status}'
            sector_deltas, total_delta = timing_differences(lap, reference)
            values = [label]
            colors = ['grey']
            for i, value in enumerate(lap.sectors):
                ref = reference.sectors[i] if reference else None
                delta = sector_deltas[i]
                values.append(('—' if delta is None else f'{delta:+.3f} s') if self.differences.isChecked() else timing(value))
                colors.append(sector_color(value, ref, result.best_sectors[i], lap.valid))
            delta = total_delta
            values.extend([timing(lap.total), '—' if delta is None else f'{delta:+.3f} s'])
            colors.extend(['purple' if best_lap else 'grey',
                           'grey' if delta is None or abs(delta) < .0005 else 'green' if delta < 0 else 'red'])
            for column, (value, color) in enumerate(zip(values, colors)):
                item = QTableWidgetItem(value)
                item.setForeground(QColor(PALETTE[color]))
                item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                item.setToolTip('\n'.join((lap.status, *lap.issues)))
                if best_lap:
                    item.setBackground(QColor('#34263F'))
                    font = item.font()
                    font.setBold(True)
                    item.setFont(font)
                self.table.setItem(row, column, item)
