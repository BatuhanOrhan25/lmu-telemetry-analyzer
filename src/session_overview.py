"""Qt presentation for the independent session timing results."""
from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QAbstractItemView, QCheckBox, QHeaderView, QLabel, QTableWidget,
    QTableWidgetItem, QVBoxLayout, QWidget, QHBoxLayout, QPushButton, QSplitter,
)
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg
from data_process import get_laps
from session_analysis import (analyze_session, sector_color, timing_differences,
                              calculate_consistency, sector_navigation_ranges)
from session_plot import create_progression_figure, draw_progression

PALETTE = {'purple': '#C084FC', 'green': '#42D392', 'red': '#FF5C5C', 'grey': '#A1A1AA'}


def timing(value):
    if value is None:
        return '—'
    minutes, seconds = divmod(value, 60)
    return f'{int(minutes)}:{seconds:06.3f}'


class SessionOverviewPanel(QWidget):
    # Row and sector (0 means the full lap). The window owns plot selection.
    navigation_requested = Signal(int, int)
    INCLUDE_COLUMN = 6

    def __init__(self, parent=None):
        super().__init__(parent)
        self.result = None
        self.included_laps = set()
        self.navigation_ranges = ()
        layout = QVBoxLayout(self)
        self.summary = QLabel('Open a recording to view session timings')
        self.summary.setWordWrap(True)
        self.summary.setStyleSheet('font-size: 14px; padding: 8px;')
        layout.addWidget(self.summary)
        self.differences = QCheckBox('Show individual sector differences to fastest valid lap')
        self.differences.toggled.connect(self.render)
        controls = QHBoxLayout()
        controls.addWidget(self.differences)
        controls.addStretch()
        self.reset_button = QPushButton('Reset selection')
        self.reset_button.clicked.connect(self.reset_selection)
        controls.addWidget(self.reset_button)
        layout.addLayout(controls)
        self.statistics = QLabel('Mean: —     Median: —     Population σ: —     Included: 0')
        self.statistics.setStyleSheet('padding: 6px; font-size: 13px;')
        self.statistics.setWordWrap(True)
        layout.addWidget(self.statistics)
        legend = QLabel('Purple · session best valid sector    Green · faster    Red · slower    Grey · equal / unavailable\n'
                        'Valid = completed, positive recorded time consistent with lap boundaries; initial lap excluded. '
                        'No explicit validity flag is recorded. — = unavailable.\n'
                        'Double-click a sector to inspect it in Driving, or a total lap time for the full lap.')
        legend.setWordWrap(True)
        legend.setStyleSheet('color: #A1A1AA; padding: 8px;')
        layout.addWidget(legend)
        self.table = QTableWidget(0, 7)
        self.table.setHorizontalHeaderLabels(['Lap number', 'Sector 1', 'Sector 2', 'Sector 3', 'Total lap time', 'Total time difference', 'Include'])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(self.INCLUDE_COLUMN, QHeaderView.ResizeMode.Fixed)
        self.table.setColumnWidth(self.INCLUDE_COLUMN, 70)
        self.table.horizontalHeaderItem(self.INCLUDE_COLUMN).setToolTip('Include in lap consistency analysis')
        self.table.verticalHeader().hide()
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        self.table.setStyleSheet('QTableWidget { background: #242428; gridline-color: #3F3F46; } '
                                 'QHeaderView::section { background: #2B2B30; color: #F4F4F5; padding: 10px; border: 1px solid #3F3F46; }')
        self.table.itemChanged.connect(self.inclusion_changed)
        self.table.cellDoubleClicked.connect(self.activate_cell)
        self.progression_figure = create_progression_figure()
        self.progression_canvas = FigureCanvasQTAgg(self.progression_figure)
        self.progression_canvas.setMinimumHeight(180)
        self.progression_canvas.setToolTip('Grey crosses are excluded; untimed laps have no point. The green ring always marks the fastest valid lap.')
        self.splitter = QSplitter(Qt.Orientation.Vertical)
        self.splitter.addWidget(self.table)
        self.splitter.addWidget(self.progression_canvas)
        self.splitter.setChildrenCollapsible(False)
        self.splitter.setSizes([400, 260])
        layout.addWidget(self.splitter, 1)

    def set_recording(self, data, laps):
        laps = get_laps(data) if laps is None else laps
        self.result = analyze_session(data, laps)
        self.navigation_ranges = tuple(sector_navigation_ranges(data, lap) for lap in laps)
        self.included_laps = set(calculate_consistency(self.result).included_laps)
        result = self.result
        fastest = f'Lap {result.reference.number} · {timing(result.reference.total)}' if result.reference else '—'
        self.summary.setText(f'Fastest valid lap: {fastest}     |     Theoretical best: {timing(result.theoretical_best)}'
                             f'     |     Completed valid laps: {result.valid_count}')
        self.render()
        self.update_statistics()

    def render(self):
        if self.result is None:
            return
        result = self.result
        reference = result.reference
        self.table.blockSignals(True)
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
                tooltip = '\n'.join((lap.status, *lap.issues))
                if 1 <= column <= 3:
                    available = reference is not None and self.navigation_ranges[row][column-1] is not None
                    tooltip += ('\nDouble-click to compare this sector in Driving' if available
                                else '\nSector navigation unavailable: needs a valid reference and reliable recorded crossings with distance coverage')
                    if available:
                        item.setData(Qt.ItemDataRole.UserRole, 'sector')
                elif column == 4 and reference is not None and lap.total is not None:
                    tooltip += '\nDouble-click for full-lap comparison'
                    item.setData(Qt.ItemDataRole.UserRole, 'lap')
                item.setToolTip(tooltip)
                if best_lap:
                    item.setBackground(QColor('#34263F'))
                    font = item.font()
                    font.setBold(True)
                    item.setFont(font)
                self.table.setItem(row, column, item)

            check = QTableWidgetItem()
            check.setFlags(Qt.ItemFlag.ItemIsUserCheckable | (Qt.ItemFlag.ItemIsEnabled if lap.valid else Qt.ItemFlag.NoItemFlags))
            check.setCheckState(Qt.CheckState.Checked if lap.number in self.included_laps else Qt.CheckState.Unchecked)
            check.setToolTip('Include in consistency analysis' if lap.valid else f'Excluded: {lap.status}')
            self.table.setItem(row, self.INCLUDE_COLUMN, check)
        self.table.blockSignals(False)

    def reset_selection(self):
        if self.result is None:
            return
        self.included_laps = set(calculate_consistency(self.result).included_laps)
        self.render()
        self.update_statistics()

    def inclusion_changed(self, item):
        if self.result is None or item.column() != self.INCLUDE_COLUMN:
            return
        lap = self.result.laps[item.row()]
        if lap.valid and item.checkState() == Qt.CheckState.Checked:
            self.included_laps.add(lap.number)
        else:
            self.included_laps.discard(lap.number)
        self.update_statistics()

    def update_statistics(self):
        self.consistency = calculate_consistency(self.result, self.included_laps)
        result = self.consistency
        deviation = '—' if result.population_stddev is None else f'{result.population_stddev:.3f} s'
        self.statistics.setText(f'Mean: {timing(result.mean)}     |     Median: {timing(result.median)}'
                                f'     |     Population σ: {deviation}     |     Included: {result.count}')
        draw_progression(self.progression_figure, self.result, result)

    def activate_cell(self, row, column):
        item = self.table.item(row, column)
        if item is not None and item.data(Qt.ItemDataRole.UserRole) in ('sector', 'lap'):
            self.navigation_requested.emit(row, column if column <= 3 else 0)
