"""Qt presentation for the independent session timing results."""
from PySide6.QtCore import Qt, Signal, QEvent, QRect
from PySide6.QtGui import QColor, QFontDatabase
from PySide6.QtWidgets import (
    QAbstractItemView, QHeaderView, QLabel, QTableWidget,
    QTableWidgetItem, QVBoxLayout, QWidget, QHBoxLayout, QPushButton, QSplitter,
    QButtonGroup, QFrame, QSizePolicy, QStyledItemDelegate, QStyleOptionViewItem,
    QStyleOptionButton, QStyle,
)
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg
from data_process import get_laps
from session_analysis import (analyze_session, sector_color, timing_differences,
                              calculate_consistency, sector_navigation_ranges)
from session_plot import create_progression_figure, draw_progression

from theme import TIMING_COLORS, SELECTED, PANEL, BORDER, GRID, TEXT, SECONDARY, FASTER, BEST


def timing(value):
    if value is None:
        return '—'
    minutes, seconds = divmod(value, 60)
    return f'{int(minutes)}:{seconds:06.3f}'


class SummaryCard(QFrame):
    """Compact metric presentation using the existing shared palette."""
    def __init__(self, title, accent=TEXT, parent=None):
        super().__init__(parent)
        self.setObjectName('overviewCard')
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setMinimumWidth(0)
        self.setStyleSheet(f'QFrame#overviewCard {{ background: {PANEL}; border: 1px solid {BORDER}; border-radius: 7px; }}')
        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 12, 14, 12)
        layout.setSpacing(5)
        self.title = QLabel(title.upper())
        self.title.setStyleSheet(f'font-size: 11px; font-weight: 600; color: {SECONDARY};')
        self.value = QLabel('—')
        self.value.setStyleSheet(f'font-size: 27px; font-weight: 600; color: {accent};')
        self.detail = QLabel('—')
        self.detail.setStyleSheet(f'font-size: 11px; color: {SECONDARY};')
        for label in (self.title, self.value, self.detail):
            label.setMinimumWidth(0)
            label.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
            layout.addWidget(label)

    def set_metric(self, value, detail):
        self.value.setText(value)
        self.detail.setText(detail)
        self.setToolTip(f'{self.title.text()}: {value}\n{detail}')


class OverviewTableDelegate(QStyledItemDelegate):
    """Horizontal separators and a centered, keyboard-accessible include control."""
    @staticmethod
    def checkbox_rect(option, widget):
        style = widget.style()
        width = style.pixelMetric(QStyle.PixelMetric.PM_IndicatorWidth, None, widget)
        height = style.pixelMetric(QStyle.PixelMetric.PM_IndicatorHeight, None, widget)
        return QStyle.alignedRect(option.direction, Qt.AlignmentFlag.AlignCenter,
                                  QRect(0, 0, width, height).size(), option.rect)

    def paint(self, painter, option, index):
        opt = QStyleOptionViewItem(option)
        self.initStyleOption(opt, index)
        if index.column() == SessionOverviewPanel.INCLUDE_COLUMN:
            opt.features &= ~QStyleOptionViewItem.ViewItemFeature.HasCheckIndicator
            opt.widget.style().drawControl(QStyle.ControlElement.CE_ItemViewItem, opt, painter, opt.widget)
            check = QStyleOptionButton()
            check.rect = self.checkbox_rect(opt, opt.widget)
            check.palette = opt.palette
            check.state = QStyle.StateFlag.State_On if index.data(Qt.ItemDataRole.CheckStateRole) == Qt.CheckState.Checked.value else QStyle.StateFlag.State_Off
            if index.flags() & Qt.ItemFlag.ItemIsEnabled:
                check.state |= QStyle.StateFlag.State_Enabled
            if opt.state & QStyle.StateFlag.State_HasFocus:
                check.state |= QStyle.StateFlag.State_HasFocus
            opt.widget.style().drawControl(QStyle.ControlElement.CE_CheckBox, check, painter, opt.widget)
        else:
            super().paint(painter, opt, index)
        painter.save()
        painter.setPen(QColor(GRID))
        painter.drawLine(option.rect.bottomLeft(), option.rect.bottomRight())
        painter.restore()

    def editorEvent(self, event, model, option, index):
        if index.column() != SessionOverviewPanel.INCLUDE_COLUMN:
            return super().editorEvent(event, model, option, index)
        if not index.flags() & Qt.ItemFlag.ItemIsEnabled or not index.flags() & Qt.ItemFlag.ItemIsUserCheckable:
            return False
        if event.type() in (QEvent.Type.MouseButtonPress, QEvent.Type.MouseButtonDblClick, QEvent.Type.MouseButtonRelease):
            if event.button() != Qt.MouseButton.LeftButton or not self.checkbox_rect(option, option.widget).contains(event.position().toPoint()):
                return False
            if event.type() != QEvent.Type.MouseButtonRelease:
                return True
        elif event.type() == QEvent.Type.KeyPress:
            if event.key() not in (Qt.Key.Key_Space, Qt.Key.Key_Select):
                return False
        else:
            return False
        state = Qt.CheckState.Unchecked if index.data(Qt.ItemDataRole.CheckStateRole) == Qt.CheckState.Checked.value else Qt.CheckState.Checked
        return model.setData(index, state, Qt.ItemDataRole.CheckStateRole)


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
        layout.setContentsMargins(14, 14, 14, 8)
        layout.setSpacing(10)
        cards = QHBoxLayout()
        cards.setSpacing(10)
        self.fastest_card = SummaryCard('Fastest lap', FASTER)
        self.theoretical_card = SummaryCard('Theoretical best', BEST)
        self.average_card = SummaryCard('Average lap')
        self.deviation_card = SummaryCard('Standard deviation')
        for card in (self.fastest_card, self.theoretical_card, self.average_card, self.deviation_card):
            cards.addWidget(card, 1)
        layout.addLayout(cards)
        controls = QHBoxLayout()
        controls.setSpacing(0)
        self.sector_times = QPushButton('Sector Times')
        self.differences = QPushButton('Sector Deltas')
        self.sector_mode = QButtonGroup(self)
        for button in (self.sector_times, self.differences):
            button.setCheckable(True)
            button.setObjectName('sectorMode')
            button.setStyleSheet('QPushButton#sectorMode { padding: 6px 12px; border-radius: 0; }')
            self.sector_mode.addButton(button)
            controls.addWidget(button)
        self.sector_times.setChecked(True)
        self.differences.toggled.connect(self.render)
        controls.addStretch()
        self.reset_button = QPushButton('Reset Selection')
        self.reset_button.clicked.connect(self.reset_selection)
        controls.addWidget(self.reset_button)
        layout.addLayout(controls)
        legend_row = QHBoxLayout()
        legend_row.setSpacing(12)
        for label, color in (('● Best sector', BEST), ('● Faster', FASTER),
                             ('● Slower', TIMING_COLORS['red']), ('— Equal / unavailable', SECONDARY)):
            legend = QLabel(label)
            legend.setStyleSheet(f'font-size: 11px; color: {color};')
            legend_row.addWidget(legend)
        legend_row.addStretch()
        self.validity_note = QLabel('Validity inferred ⓘ')
        self.validity_note.setStyleSheet(f'font-size: 11px; color: {SECONDARY};')
        self.validity_note.setToolTip('No explicit lap-validity flag is recorded. Validity is inferred from a positive recorded lap time consistent with complete lap boundaries. Initial/pit-out, incomplete and invalid laps are excluded from statistics.')
        legend_row.addWidget(self.validity_note)
        layout.addLayout(legend_row)
        self.table = QTableWidget(0, 7)
        self.table.setHorizontalHeaderLabels(['Lap', 'S1', 'S2', 'S3', 'Lap Time', 'Delta', 'Include'])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(self.INCLUDE_COLUMN, QHeaderView.ResizeMode.Fixed)
        self.table.setColumnWidth(self.INCLUDE_COLUMN, 70)
        self.table.horizontalHeaderItem(self.INCLUDE_COLUMN).setToolTip('Include in lap consistency analysis')
        self.table.verticalHeader().hide()
        self.table.verticalHeader().setDefaultSectionSize(36)
        self.table.setMinimumHeight(140)
        self.table.setShowGrid(False)
        self.table.setItemDelegate(OverviewTableDelegate(self.table))
        self.table.setStyleSheet(f'QTableWidget {{ font-size: 13px; }} QTableWidget::item {{ padding: 0 10px; }} QHeaderView::section {{ border: none; border-bottom: 1px solid {BORDER}; padding: 8px 10px; font-size: 11px; font-weight: 600; color: {SECONDARY}; }}')
        self.table.setToolTip('Double-click S1–S3 for sector comparison in Driving, or Lap Time for full-lap comparison. Include controls statistical selection only.')
        self.table.horizontalHeader().setMinimumSectionSize(65)
        for column in range(7):
            alignment = Qt.AlignmentFlag.AlignLeft if column == 0 else Qt.AlignmentFlag.AlignCenter if column == 6 else Qt.AlignmentFlag.AlignRight
            self.table.horizontalHeaderItem(column).setTextAlignment(alignment | Qt.AlignmentFlag.AlignVCenter)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        self.table.setAlternatingRowColors(True)
        self.table.setMouseTracking(True)
        self.table.itemChanged.connect(self.inclusion_changed)
        self.table.cellDoubleClicked.connect(self.activate_cell)
        self.progression_figure = create_progression_figure()
        self.progression_canvas = FigureCanvasQTAgg(self.progression_figure)
        self.progression_canvas.setMinimumHeight(240)
        self.progression_canvas.setToolTip('Grey crosses are excluded; untimed laps have no point. The green ring always marks the fastest valid lap.')
        self.splitter = QSplitter(Qt.Orientation.Vertical)
        self.splitter.addWidget(self.table)
        self.splitter.addWidget(self.progression_canvas)
        self.splitter.setChildrenCollapsible(False)
        self.splitter.setHandleWidth(4)
        self.splitter.setStretchFactor(0, 1)
        self.splitter.setStretchFactor(1, 1)
        self.splitter.setSizes([330, 350])
        layout.addWidget(self.splitter, 1)

    def set_recording(self, data, laps):
        laps = get_laps(data) if laps is None else laps
        self.result = analyze_session(data, laps)
        self.navigation_ranges = tuple(sector_navigation_ranges(data, lap) for lap in laps)
        self.included_laps = set(calculate_consistency(self.result).included_laps)
        result = self.result
        reference = result.reference
        self.fastest_card.set_metric(timing(reference.total) if reference else '—',
                                     f'Lap {reference.number} · {result.valid_count} valid laps' if reference else 'No valid completed lap')
        difference = (f'{result.theoretical_best-reference.total:+.3f} s vs fastest'
                      if reference and result.theoretical_best is not None else 'Sector timings unavailable')
        self.theoretical_card.set_metric(timing(result.theoretical_best), difference)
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
                status = {'Out lap / initial partial': 'Out lap', 'Invalid / untimed': 'Invalid / untimed'}.get(lap.status, lap.status)
                label += f' · {status}'
            sector_deltas, total_delta = timing_differences(lap, reference)
            values = [label]
            colors = ['green' if best_lap else 'grey']
            for i, value in enumerate(lap.sectors):
                ref = reference.sectors[i] if reference else None
                delta = sector_deltas[i]
                values.append(('—' if delta is None else f'{delta:+.3f} s') if self.differences.isChecked() else timing(value))
                colors.append(sector_color(value, ref, result.best_sectors[i], lap.valid))
            delta = total_delta
            values.extend([timing(lap.total), '—' if delta is None else f'{delta:+.3f} s'])
            colors.extend(['green' if best_lap else 'grey',
                           'grey' if delta is None or abs(delta) < .0005 else 'green' if delta < 0 else 'red'])
            for column, (value, color) in enumerate(zip(values, colors)):
                item = QTableWidgetItem(value)
                item.setForeground(QColor(TIMING_COLORS[color]))
                item.setTextAlignment((Qt.AlignmentFlag.AlignLeft if column == 0 else Qt.AlignmentFlag.AlignRight) | Qt.AlignmentFlag.AlignVCenter)
                if column > 0:
                    font = QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont)
                    font.setPixelSize(13)
                    item.setFont(font)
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
                    item.setBackground(QColor(SELECTED))
                    font = item.font()
                    font.setBold(True)
                    item.setFont(font)
                self.table.setItem(row, column, item)

            check = QTableWidgetItem()
            check.setFlags(Qt.ItemFlag.ItemIsUserCheckable | (Qt.ItemFlag.ItemIsEnabled if lap.valid else Qt.ItemFlag.NoItemFlags))
            check.setCheckState(Qt.CheckState.Checked if lap.number in self.included_laps else Qt.CheckState.Unchecked)
            check.setToolTip('Include in consistency analysis' if lap.valid else f'Excluded: {lap.status}')
            if best_lap:
                check.setBackground(QColor(SELECTED))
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
        self.average_card.set_metric(timing(result.mean), f'Median {timing(result.median)}')
        self.deviation_card.set_metric(deviation, f'{result.count} laps selected')
        draw_progression(self.progression_figure, self.result, result)

    def activate_cell(self, row, column):
        item = self.table.item(row, column)
        if item is not None and item.data(Qt.ItemDataRole.UserRole) in ('sector', 'lap'):
            self.navigation_requested.emit(row, column if column <= 3 else 0)
