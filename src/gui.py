"""PySide6 analysis workspace; calculations and renderers remain independent."""
from pathlib import Path
from session_overview import SessionOverviewPanel
from theme import STYLESHEET, COLORS, TEXT, SELECTED, FASTER, SLOWER, apply_theme
from map_widget import CircuitPanel
from gg_plot import create_gg_figure, draw_gg
from gg_process import verify_signs
from version import VERSION
from plot_navigation import PlotNavigation
from analysis_plot import create_analysis_figure, draw_analysis, layout_channels
from PySide6.QtCore import Qt, QThread, Signal
from PySide6.QtGui import QAction, QColor, QKeySequence
from PySide6.QtWidgets import (
    QApplication, QCheckBox, QComboBox, QFileDialog, QFormLayout, QHBoxLayout,
    QLabel, QListWidget, QListWidgetItem, QMainWindow, QMessageBox, QPushButton,
    QScrollArea, QSplitter, QTabWidget, QVBoxLayout, QWidget,
)
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg, NavigationToolbar2QT
from data_extract import extract_data
from data_process import get_laps, lap_label
from data_plot import export_figure

class RecordingLoader(QThread):
    """Read the database off the UI thread; pass the in-memory result back."""

    loaded = Signal(object, object)
    failed = Signal(str)

    def __init__(self, path, parent=None):
        super().__init__(parent)
        self.path = path

    def run(self):
        try:
            data = extract_data(self.path)
            laps = get_laps(data)
            if not laps:
                raise ValueError('No laps found in the recording')
        except Exception as error:
            self.failed.emit(str(error))
        else:
            self.loaded.emit(data, laps)


class TelemetryWindow(QMainWindow):
    def __init__(self, output_dir=None):
        super().__init__()
        self.setWindowTitle(f'LMU Telemetry Analyzer v{VERSION}')
        self.resize(1600, 1050)
        apply_theme(QApplication.instance())
        self.setStyleSheet(STYLESHEET)
        self.data, self.laps, self.database = None, [], None
        self.output_dir, self.loader, self.pending_lap = output_dir, None, None
        self.gg_evidence = {}
        self.rendered_selection = None
        self.syncing_range = False
        self.range_connections = []
        self.open_action = QAction('Open telemetry…', self)
        self.open_action.setShortcut(QKeySequence.StandardKey.Open)
        self.open_action.triggered.connect(self.choose_file)
        self.export_action = QAction('Export displayed plots…', self)
        self.export_action.setShortcut(QKeySequence.StandardKey.SaveAs)
        self.export_action.setEnabled(False)
        self.export_action.triggered.connect(self.choose_export)
        menu = self.menuBar().addMenu('&File')
        menu.addAction(self.open_action)
        menu.addAction(self.export_action)
        menu.addSeparator()
        menu.addAction('Quit', self.close).setShortcut(QKeySequence.StandardKey.Quit)
        controls = self.addToolBar('File')
        controls.addAction(self.open_action)
        controls.addAction(self.export_action)

        sidebar = QWidget()
        sidebar.setObjectName('sidebar')
        sidebar.setMinimumWidth(260)
        sidebar_root = QVBoxLayout(sidebar)
        sidebar_root.setContentsMargins(4, 4, 4, 4)
        sidebar_controls = QWidget()
        sidebar_controls.setObjectName('sidebarControls')
        sidebar_layout = QVBoxLayout(sidebar_controls)
        sidebar_layout.setSpacing(7)
        heading = QLabel('LMU  /  TELEMETRY')
        heading.setStyleSheet('font-size: 17px; font-weight: 600; padding: 4px 0;')
        sidebar_layout.addWidget(heading)
        self.metadata_toggle = QPushButton('Session details ▸')
        self.metadata_toggle.setCheckable(True)
        sidebar_layout.addWidget(self.metadata_toggle)
        self.metadata_panel = QWidget()
        metadata_layout = QFormLayout(self.metadata_panel)
        metadata_layout.setContentsMargins(0, 0, 0, 0)
        self.metadata_labels = {}
        for name in ('Circuit', 'Vehicle', 'Class', 'Session', 'Driver'):
            label = QLabel('—')
            label.setWordWrap(True)
            label.setTextFormat(Qt.TextFormat.PlainText)
            metadata_layout.addRow(name + ':', label)
            self.metadata_labels[name] = label
        self.metadata_panel.hide()
        self.metadata_toggle.toggled.connect(self.toggle_metadata)
        sidebar_layout.addWidget(self.metadata_panel)
        lap_controls = QFormLayout()
        self.horizontal_axis = QComboBox()
        self.horizontal_axis.addItems(['Distance', 'Time'])
        self.horizontal_axis.currentTextChanged.connect(lambda _: self.select_lap(self.lap_list.currentRow()))
        lap_controls.addRow('Horizontal axis:', self.horizontal_axis)
        self.selected_lap = QComboBox()
        self.reference_lap = QComboBox()
        self.selected_lap.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.reference_lap.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.selected_lap.setMinimumContentsLength(16)
        self.reference_lap.setMinimumContentsLength(16)
        self.selected_lap.currentIndexChanged.connect(self.select_from_combo)
        self.reference_lap.currentIndexChanged.connect(lambda _: self.select_lap(self.lap_list.currentRow()))
        lap_controls.addRow('Selected · solid:', self.selected_lap)
        lap_controls.addRow('Reference · dashed:', self.reference_lap)
        sidebar_layout.addLayout(lap_controls)
        self.compare_button = QPushButton('Compare laps')
        self.compare_button.setCheckable(True)
        self.compare_button.setChecked(True)
        self.compare_button.setEnabled(False)
        self.compare_button.toggled.connect(self.comparison_changed)
        sidebar_layout.addWidget(self.compare_button)
        self.comparison_summary = QLabel('Select a recording')
        self.comparison_summary.setTextFormat(Qt.TextFormat.PlainText)
        self.comparison_summary.setWordWrap(True)
        sidebar_layout.addWidget(self.comparison_summary)
        self.total_delta = QLabel('Δ —')
        self.total_delta.setStyleSheet('font-size: 22px; font-weight: 600;')
        sidebar_layout.addWidget(self.total_delta)
        self.laps_heading = QLabel('SESSION LAPS · BEST = fastest completed')
        self.laps_heading.setWordWrap(True)
        sidebar_layout.addWidget(self.laps_heading)
        self.lap_list = QListWidget()
        self.lap_list.currentRowChanged.connect(self.select_lap)
        self.lap_list.setMinimumHeight(90)
        self.lap_list.setMaximumHeight(170)
        sidebar_layout.addWidget(self.lap_list)
        self.circuit_panel = CircuitPanel(self)
        sidebar_layout.addStretch()
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(sidebar_controls)
        scroll.setMinimumHeight(160)
        scroll.setStyleSheet('QScrollArea { border: none; }')
        self.sidebar_splitter = QSplitter(Qt.Orientation.Vertical)
        self.sidebar_splitter.setChildrenCollapsible(False)
        self.sidebar_splitter.addWidget(scroll)
        self.sidebar_splitter.addWidget(self.circuit_panel)
        self.sidebar_splitter.setStretchFactor(1, 1)
        self.sidebar_splitter.setSizes([530, 410])
        self.sidebar_splitter.setHandleWidth(5)
        sidebar_root.addWidget(self.sidebar_splitter)

        self.tabs = QTabWidget()
        self.overview = SessionOverviewPanel()
        self.overview.navigation_requested.connect(self.navigate_from_overview)
        self.tabs.addTab(self.overview, 'Overview')
        self.figure, self.canvas, self.navigation, self.plot_navigation, self.reset_zoom_button = self.make_analysis_tab('Driving')
        self.power_figure, self.power_canvas, self.power_toolbar, self.power_navigation, self.power_reset_button = self.make_analysis_tab('Powertrain')
        self.telemetry_figures = [self.figure, self.power_figure]
        self.telemetry_canvases = [self.canvas, self.power_canvas]
        self.telemetry_toolbars = [self.navigation, self.power_toolbar]
        for canvas in self.telemetry_canvases:
            canvas.mpl_connect('motion_notify_event', self.circuit_panel.on_motion)
        self.gg_figure = create_gg_figure()
        self.gg_canvas = FigureCanvasQTAgg(self.gg_figure)
        self.gg_toolbar = self.make_toolbar(self.gg_canvas)
        self.gg_navigation = PlotNavigation(self.gg_canvas, self.gg_figure.axes,
            two_dimensional=True, busy=lambda: bool(self.gg_toolbar.mode))
        gg_panel = QWidget()
        gg_layout = QVBoxLayout(gg_panel)
        gg_layout.setContentsMargins(0, 0, 0, 0)
        gg_layout.addWidget(self.gg_toolbar)
        self.gg_reset_button = QPushButton('Reset G-G zoom')
        self.gg_reset_button.clicked.connect(self.gg_navigation.reset)
        self.gg_toolbar.addWidget(self.gg_reset_button)
        gg_layout.addWidget(self.gg_canvas, 1)
        self.tabs.addTab(gg_panel, 'G-G Diagram')
        self.tabs.currentChanged.connect(self.tab_changed)
        self.splitter = QSplitter()
        self.splitter.addWidget(sidebar)
        self.splitter.addWidget(self.tabs)
        self.splitter.setStretchFactor(1, 1)
        self.splitter.setSizes([340, 1260])
        self.splitter.setChildrenCollapsible(False)
        self.splitter.setHandleWidth(6)
        self.setCentralWidget(self.splitter)
        self.statusBar().showMessage('Open a DuckDB telemetry file to begin')

    def make_toolbar(self, canvas):
        toolbar = NavigationToolbar2QT(canvas, self)
        for action in toolbar.actions():
            if action.text() == 'Save':
                toolbar.removeAction(action)
        return toolbar

    def make_analysis_tab(self, group):
        figure = create_analysis_figure(group)
        canvas = FigureCanvasQTAgg(figure)
        toolbar = self.make_toolbar(canvas)
        navigation = PlotNavigation(canvas, figure.axes, busy=lambda: bool(toolbar.mode))
        panel = QWidget()
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(2)
        layout.addWidget(toolbar)
        row = QHBoxLayout()
        row.setContentsMargins(12, 0, 12, 0)
        row.setSpacing(18)
        row.addWidget(QLabel('Channels:'))
        checks = {}
        short = {'Delta': 'Delta', 'Ground Speed': 'Speed', 'Brake Pos': 'Brake',
                 'Throttle Pos': 'Throttle', 'Steering Pos': 'Steering', 'Engine RPM': 'RPM', 'Gear': 'Gear'}
        for name in figure.channel_axes:
            check = QCheckBox(short[name])
            check.setObjectName('channelVisibilityToggle')
            check.setLayoutDirection(Qt.LayoutDirection.RightToLeft)
            check.setToolTip(name + (' to reference lap' if name == 'Delta' else ''))
            check.setChecked(True)
            checks[name] = check
            row.addWidget(check)
            check.toggled.connect(lambda _, f=figure: self.channels_changed(f))
        figure.visibility_controls = checks
        if group == 'Driving':
            self.delta_button = checks['Delta']
        row.addStretch()
        reset = QPushButton('Full lap')
        reset.clicked.connect(self.reset_telemetry_zoom)
        row.addWidget(reset)
        layout.addLayout(row)
        layout.addWidget(canvas, 1)
        self.tabs.addTab(panel, group)
        return figure, canvas, toolbar, navigation, reset

    def toggle_metadata(self, visible):
        self.metadata_panel.setVisible(visible)
        self.metadata_toggle.setText('Session details ▾' if visible else 'Session details ▸')

    def select_from_combo(self, index):
        self.lap_list.setCurrentRow(index)

    def comparison_changed(self, enabled):
        self.reference_lap.setEnabled(enabled and self.data is not None)
        self.select_lap(self.lap_list.currentRow())

    def visible_channels(self, figure):
        return {name for name, check in figure.visibility_controls.items() if check.isChecked()}

    def channels_changed(self, figure):
        layout_channels(figure, self.visible_channels(figure), self.horizontal_axis.currentText())
        if figure.canvas.isVisible():
            figure.canvas.draw_idle()

    def tab_changed(self, index):
        self.export_action.setEnabled(self.data is not None and index > 0)
        if index == 0:
            return
        index -= 1
        if self.data is not None:
            self.circuit_panel.update_visible_range()
        (self.telemetry_canvases[index] if index < 2 else self.gg_canvas).draw_idle()

    def reset_telemetry_zoom(self):
        self.circuit_panel.highlight_sector()
        self.plot_navigation.reset()
        self.power_navigation.reset()
        self.circuit_panel.update_visible_range()

    def navigate_from_overview(self, row, sector):
        """Apply overview selection once, then reuse synchronized distance zoom."""
        if self.data is None or not 0 <= row < len(self.laps) or sector not in (0, 1, 2, 3):
            return
        reference = self.overview.result.reference
        if reference is None:
            return
        bounds = self.overview.navigation_ranges[row][sector-1] if sector else None
        if sector and bounds is None:
            return
        reference_row = next(i for i, lap in enumerate(self.laps) if lap['number'] == reference.number)
        controls = (self.horizontal_axis, self.reference_lap, self.compare_button,
                    self.lap_list, self.selected_lap)
        blocked = [control.blockSignals(True) for control in controls]
        try:
            self.horizontal_axis.setCurrentText('Distance')
            self.reference_lap.setCurrentIndex(reference_row)
            self.compare_button.setChecked(True)
            self.reference_lap.setEnabled(True)
            self.lap_list.setCurrentRow(row)
            self.selected_lap.setCurrentIndex(row)
        finally:
            for control, previous in zip(controls, blocked):
                control.blockSignals(previous)
        # A repeated double-click must also replace an existing zoom with this target.
        self.rendered_selection = None
        if not self.select_lap(row):
            return
        self.tabs.setCurrentIndex(1)
        if bounds is not None:
            for toolbar in self.telemetry_toolbars:
                toolbar.push_current()
            self.figure.axes[0].set_xlim(bounds.distance)
            self.circuit_panel.highlight_sector(bounds.distance, sector)
            self.circuit_panel.navigate(bounds.distance[0])
            for toolbar in self.telemetry_toolbars:
                toolbar.push_current()
            self.canvas.draw_idle()

    def synchronize_range(self, source):
        if self.syncing_range:
            return
        self.syncing_range = True
        try:
            limits = source.get_xlim()
            for figure in self.telemetry_figures:
                if figure is not source.figure:
                    figure.axes[0].set_xlim(limits)
                    if figure.canvas.isVisible():
                        figure.canvas.draw_idle()
            self.circuit_panel.update_visible_range()
        finally:
            self.syncing_range = False

    def choose_file(self):
        path, _ = QFileDialog.getOpenFileName(
            self, 'Open telemetry database', str(self.database.parent) if self.database else '',
            'DuckDB databases (*.duckdb *.db);;All files (*)')
        if path:
            self.load_database(path)

    def load_database(self, path, lap_number=None):
        if self.loader is not None and self.loader.isRunning():
            return
        self.pending_lap = lap_number
        self.open_action.setEnabled(False)
        self.export_action.setEnabled(False)
        self.lap_list.setEnabled(False)
        self.selected_lap.setEnabled(False)
        self.reference_lap.setEnabled(False)
        self.compare_button.setEnabled(False)
        self.overview.setEnabled(False)
        self.statusBar().showMessage(f'Loading {Path(path).name}…')
        self.loader = RecordingLoader(Path(path), self)
        self.loader.loaded.connect(self.recording_loaded)
        self.loader.failed.connect(self.load_failed)
        self.loader.finished.connect(self.loading_finished)
        self.loader.start()

    def recording_loaded(self, data, laps):
        self.set_recording(data, laps, self.loader.path, self.pending_lap)

    def set_recording(self, data, laps, path, lap_number=None):
        if not laps:
            self.load_failed('No laps found in the recording')
            return
        selected = next((i for i, lap in enumerate(laps) if lap['number'] == lap_number), None)
        if lap_number is not None and selected is None:
            self.load_failed(f'Lap {lap_number} is not in the recording')
            return
        best = next((i for i, lap in enumerate(laps) if lap['best']), 0)
        selected = best if selected is None else selected
        # Validate signal preparation before replacing the current recording.
        try:
            preview = create_analysis_figure('Driving')
            draw_analysis(data, preview, laps[selected], laps[best], self.horizontal_axis.currentText())
        except Exception as error:
            self.load_failed(str(error))
            return
        self.circuit_panel.set_recording(data)
        try:
            self.gg_evidence = verify_signs(data)
        except ValueError:
            self.gg_evidence = {}
        self.data, self.laps, self.database = data, laps, Path(path)
        self.rendered_selection = None
        self.compare_button.setEnabled(True)
        self.reference_lap.setEnabled(self.compare_button.isChecked())
        metadata = data['metadata']
        for label, key in (('Circuit', 'TrackName'), ('Vehicle', 'CarName'), ('Class', 'CarClass'),
                           ('Session', 'SessionType'), ('Driver', 'DriverName')):
            self.metadata_labels[label].setText(str(metadata.get(key) or '—'))
        for control in (self.lap_list, self.selected_lap, self.reference_lap):
            control.blockSignals(True)
            control.clear()
        for lap in laps:
            label = lap_label(lap)
            item = QListWidgetItem(label)
            if lap['best']:
                font = item.font()
                font.setBold(True)
                item.setFont(font)
                item.setBackground(QColor(SELECTED))
                item.setForeground(QColor(COLORS['Throttle Pos']))
            self.lap_list.addItem(item)
            self.selected_lap.addItem(label)
            self.reference_lap.addItem(label)
        fastest = next((lap for lap in laps if lap['best']), None)
        self.laps_heading.setText('SESSION LAPS · ' + (lap_label(fastest) if fastest else 'No completed timed lap'))
        self.reference_lap.setCurrentIndex(best)
        self.selected_lap.setCurrentIndex(selected)
        self.lap_list.setCurrentRow(selected)
        for control in (self.lap_list, self.selected_lap, self.reference_lap):
            control.blockSignals(False)
        self.overview.set_recording(data, laps)
        self.tabs.setCurrentIndex(0)
        self.select_lap(selected)
        self.setWindowTitle(f'LMU Telemetry Analyzer v{VERSION} — {self.database.name}')

    def load_failed(self, message):
        self.statusBar().showMessage('Could not open recording')
        QMessageBox.critical(self, 'Unable to open telemetry', message)

    def loading_finished(self):
        self.overview.setEnabled(True)
        self.open_action.setEnabled(True)
        self.lap_list.setEnabled(True)
        self.selected_lap.setEnabled(self.data is not None)
        self.reference_lap.setEnabled(self.data is not None and self.compare_button.isChecked())
        self.compare_button.setEnabled(self.data is not None)
        self.export_action.setEnabled(self.data is not None and self.tabs.currentIndex() > 0)

    def update_comparison_summary(self, selected, reference):
        def timing(lap):
            minutes, seconds = divmod(lap['duration'], 60)
            status = ' · incomplete' if not lap['complete'] else ''
            return f'Lap {lap["number"]} · {int(minutes)}:{seconds:06.3f}{status}'
        summary = 'Selected (solid): ' + timing(selected)
        if reference is None:
            summary += '\nComparison disabled'
            text, color = 'Δ —', TEXT
        else:
            summary += '\nReference (dashed): ' + timing(reference)
            if not selected['complete'] or not reference['complete']:
                text, color = 'Δ total unavailable · incomplete', TEXT
            elif selected['duration'] <= 0 or reference['duration'] <= 0:
                text, color = 'Δ total unavailable · invalid time', TEXT
            else:
                delta = selected['duration'] - reference['duration']
                text = f'Δ total {delta:+.3f} s'
                color = SLOWER if delta > 0 else FASTER if delta < 0 else TEXT
        self.comparison_summary.setText(summary)
        self.total_delta.setText(text)
        self.total_delta.setWordWrap(True)
        self.total_delta.setStyleSheet(f'font-size: 20px; font-weight: 600; color: {color};')

    def select_lap(self, row):
        if self.data is None or not 0 <= row < len(self.laps):
            return False
        self.selected_lap.blockSignals(True)
        self.selected_lap.setCurrentIndex(row)
        self.selected_lap.blockSignals(False)
        try:
            mode = self.horizontal_axis.currentText()
            same_selection = self.rendered_selection == (row, mode)
            limits = self.figure.axes[0].get_xlim() if same_selection else None
            gg_limits = (self.gg_figure.axes[0].get_xlim(), self.gg_figure.axes[0].get_ylim()) if same_selection else None
            cursor = getattr(self.circuit_panel, 'coordinate', None) if same_selection else None
            reference = (self.laps[self.reference_lap.currentIndex()]
                         if self.compare_button.isChecked() and self.reference_lap.currentIndex() >= 0 else None)
            self.update_comparison_summary(self.laps[row], reference)
            for axis, connection in self.range_connections:
                axis.callbacks.disconnect(connection)
            self.range_connections = []
            self.syncing_range = True
            for figure in self.telemetry_figures:
                draw_analysis(self.data, figure, self.laps[row], reference, mode, self.visible_channels(figure), redraw=False)
            # The common horizontal domain includes every channel in either tab.
            domain = max(figure.axes[0].get_xlim()[1] for figure in self.telemetry_figures)
            for figure in self.telemetry_figures:
                figure.axes[0].set_xlim(0, domain)
            self.plot_navigation.capture_home()
            self.power_navigation.capture_home()
            if limits is not None and limits[1] > 0 and limits[0] < domain:
                for figure in self.telemetry_figures:
                    figure.axes[0].set_xlim(limits)
            self.syncing_range = False
            for figure in self.telemetry_figures:
                for axis in figure.axes:
                    connection = axis.callbacks.connect('xlim_changed', self.synchronize_range)
                    self.range_connections.append((axis, connection))
            self.circuit_panel.reset_cursor()
            if cursor is not None:
                self.circuit_panel.navigate(cursor)
            self.circuit_panel.update_visible_range()
            draw_gg(self.data, self.gg_figure, self.laps[row], reference, evidence=self.gg_evidence, redraw=self.gg_canvas.isVisible())
            self.gg_navigation.capture_home()
            if gg_limits is not None:
                self.gg_figure.axes[0].set_xlim(gg_limits[0])
                self.gg_figure.axes[0].set_ylim(gg_limits[1])
            for toolbar in [*self.telemetry_toolbars, self.gg_toolbar]:
                toolbar.update()
            for canvas in self.telemetry_canvases:
                if canvas.isVisible():
                    canvas.draw_idle()
            self.rendered_selection = (row, mode)
            diagnostic = self.figure.delta_result.diagnostic
            self.statusBar().setToolTip(diagnostic)
            self.statusBar().showMessage(f'{self.database.name} | {diagnostic}')
            return True
        except Exception as error:
            self.syncing_range = False
            QMessageBox.critical(self, 'Unable to plot lap', str(error))
            return False

    def choose_export(self):
        if self.data is None:
            return
        lap = self.laps[self.lap_list.currentRow()]
        folder = Path(self.output_dir) if self.output_dir else self.database.parent / 'plots'
        index = self.tabs.currentIndex() - 1
        if index < 0:
            return
        kind = ('driving', 'powertrain', 'gg')[index]
        figure = (self.figure, self.power_figure, self.gg_figure)[index]
        default = folder / f'{self.database.stem}_lap{lap["number"]}_{kind}.png'
        path, selected_filter = QFileDialog.getSaveFileName(
            self, 'Export displayed plots', str(default),
            'PNG image (*.png);;PDF document (*.pdf);;SVG image (*.svg)')
        if not path:
            return
        if not Path(path).suffix:
            path += {'PNG image (*.png)': '.png', 'PDF document (*.pdf)': '.pdf',
                     'SVG image (*.svg)': '.svg'}[selected_filter]
        try:
            export_figure(figure, path)
            self.statusBar().showMessage(f'Plots exported to {path}')
        except Exception as error:
            QMessageBox.critical(self, 'Unable to export plots', str(error))

    def closeEvent(self, event):
        if self.loader is not None and self.loader.isRunning():
            self.statusBar().showMessage('Wait for the recording to finish loading before closing')
            event.ignore()
            return
        super().closeEvent(event)


def browse_laps(data, lap_number=None):
    """Show already extracted data without re-reading it from disk."""
    app = QApplication.instance() or QApplication([])
    window = TelemetryWindow()
    window.set_recording(data, get_laps(data), Path('telemetry.duckdb'), lap_number)
    window.loading_finished()
    window.show()
    app.exec()
    return window
