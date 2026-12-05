"""PySide6 window controls and embedded Matplotlib telemetry canvas."""

from pathlib import Path
from theme import STYLESHEET, COLORS
from map_widget import CircuitPanel

from PySide6.QtCore import Qt, QThread, Signal
from PySide6.QtGui import QAction, QColor, QKeySequence
from PySide6.QtWidgets import (
    QApplication, QComboBox, QDoubleSpinBox, QFileDialog, QFormLayout, QLabel, QListWidget,
    QListWidgetItem, QMainWindow, QMessageBox, QPushButton, QSplitter, QVBoxLayout, QWidget,
)
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg, NavigationToolbar2QT

from data_extract import extract_data
from data_process import DEFAULT_THROTTLE_DERIVATIVE_THRESHOLD, get_laps, lap_label
from data_plot import create_lap_figure, draw_lap, export_figure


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
        self.setWindowTitle('LMU Telemetry Analyzer')
        self.resize(1600, 1050)
        self.setStyleSheet(STYLESHEET)
        self.data = None
        self.laps = []
        self.database = None
        self.output_dir = output_dir
        self.loader = None
        self.pending_lap = None

        self.open_action = QAction('Open telemetry…', self)
        self.open_action.setShortcut(QKeySequence.StandardKey.Open)
        self.open_action.triggered.connect(self.choose_file)
        self.export_action = QAction('Export displayed plots…', self)
        self.export_action.setShortcut(QKeySequence.StandardKey.SaveAs)
        self.export_action.setEnabled(False)
        self.export_action.triggered.connect(self.choose_export)
        file_menu = self.menuBar().addMenu('&File')
        file_menu.addAction(self.open_action)
        file_menu.addAction(self.export_action)
        file_menu.addSeparator()
        quit_action = file_menu.addAction('Quit', self.close)
        quit_action.setShortcut(QKeySequence.StandardKey.Quit)
        controls = self.addToolBar('File')
        controls.addAction(self.open_action)
        controls.addAction(self.export_action)

        sidebar = QWidget()
        sidebar.setObjectName('sidebar')
        sidebar.setMinimumWidth(300)
        sidebar_layout = QVBoxLayout(sidebar)
        heading = QLabel('LMU  /  TELEMETRY')
        heading.setStyleSheet('font-size: 17px; font-weight: 600; padding: 8px 0;')
        sidebar_layout.addWidget(heading)
        metadata_layout = QFormLayout()
        self.metadata_labels = {}
        for name in ('Circuit', 'Vehicle', 'Class', 'Session', 'Driver'):
            label = QLabel('—')
            label.setWordWrap(True)
            label.setTextFormat(Qt.TextFormat.PlainText)
            metadata_layout.addRow(name + ':', label)
            self.metadata_labels[name] = label
        self.throttle_threshold = QDoubleSpinBox()
        self.throttle_threshold.setRange(1, 100000)
        self.throttle_threshold.setValue(DEFAULT_THROTTLE_DERIVATIVE_THRESHOLD)
        self.throttle_threshold.setSuffix(' %/s')
        self.throttle_threshold.setToolTip(
            'Remove short throttle excursions exceeding this derivative only near gear changes. '
            'Hold the preceding value until recovery (maximum 300 ms).')
        metadata_layout.addRow('Throttle derivative threshold:', self.throttle_threshold)
        self.throttle_threshold.valueChanged.connect(
            lambda _: self.select_lap(self.lap_list.currentRow()))
        self.horizontal_axis = QComboBox()
        self.horizontal_axis.addItems(['Distance', 'Time'])
        self.horizontal_axis.currentTextChanged.connect(
            lambda _: self.select_lap(self.lap_list.currentRow()))
        metadata_layout.addRow('Horizontal axis:', self.horizontal_axis)
        sidebar_layout.addLayout(metadata_layout)
        sidebar_layout.addWidget(QLabel('LAPS  ·  BEST = fastest completed timed lap'))
        self.lap_list = QListWidget()
        self.lap_list.currentRowChanged.connect(self.select_lap)
        self.lap_list.setMinimumHeight(120)
        sidebar_layout.addWidget(self.lap_list, 1)
        self.compare_button = QPushButton('Compare with best lap')
        self.compare_button.setCheckable(True)
        self.compare_button.setEnabled(False)
        self.compare_button.setToolTip('Overlay the best completed timed lap, aligned by the selected horizontal axis')
        self.compare_button.toggled.connect(lambda _: self.select_lap(self.lap_list.currentRow()))
        sidebar_layout.addWidget(self.compare_button)
        self.circuit_panel = CircuitPanel(self)
        sidebar_layout.addWidget(self.circuit_panel, 1)

        self.figure = create_lap_figure()
        self.canvas = FigureCanvasQTAgg(self.figure)
        self.motion_connection = self.canvas.mpl_connect('motion_notify_event', self.circuit_panel.on_motion)
        self.navigation = NavigationToolbar2QT(self.canvas, self)
        # Use the application's export action so errors and file extensions are handled consistently.
        for action in self.navigation.actions():
            if action.text() == 'Save':
                self.navigation.removeAction(action)
        plot_panel = QWidget()
        plot_layout = QVBoxLayout(plot_panel)
        plot_layout.setContentsMargins(0, 0, 0, 0)
        plot_layout.addWidget(self.navigation)
        plot_layout.addWidget(self.canvas, 1)
        splitter = QSplitter()
        splitter.addWidget(sidebar)
        splitter.addWidget(plot_panel)
        splitter.setStretchFactor(1, 1)
        splitter.setSizes([360, 1240])
        splitter.setChildrenCollapsible(False)
        self.setCentralWidget(splitter)
        self.statusBar().showMessage('Open a DuckDB telemetry file to begin')

    def choose_file(self):
        path, _ = QFileDialog.getOpenFileName(
            self, 'Open telemetry database', str(self.database.parent) if self.database else '',
            'DuckDB databases (*.duckdb *.db);;All files (*)',
        )
        if path:
            self.load_database(path)

    def load_database(self, path, lap_number=None):
        if self.loader is not None and self.loader.isRunning():
            return
        self.pending_lap = lap_number
        self.open_action.setEnabled(False)
        self.export_action.setEnabled(False)
        self.lap_list.setEnabled(False)
        self.compare_button.setEnabled(False)
        self.statusBar().showMessage(f'Loading {Path(path).name}…')
        self.loader = RecordingLoader(Path(path), self)
        self.loader.loaded.connect(self.recording_loaded)
        self.loader.failed.connect(self.load_failed)
        self.loader.finished.connect(self.loading_finished)
        self.loader.start()

    def recording_loaded(self, data, laps):
        self.set_recording(data, laps, self.loader.path, self.pending_lap)

    def set_recording(self, data, laps, path, lap_number=None):
        """Display extracted data; also supports callers that already have a recording."""
        if not laps:
            self.load_failed('No laps found in the recording')
            return
        selected = next((i for i, lap in enumerate(laps) if lap['number'] == lap_number), None)
        if lap_number is not None and selected is None:
            self.load_failed(f'Lap {lap_number} is not in the recording')
            return
        if selected is None:
            selected = next((i for i, lap in enumerate(laps) if lap['best']), 0)
        # Validate and render before replacing the previously loaded recording.
        try:
            figure = create_lap_figure(data, laps[selected], self.throttle_threshold.value(),
                                       horizontal_axis=self.horizontal_axis.currentText())
        except Exception as error:
            self.load_failed(str(error))
            return
        self.circuit_panel.set_recording(data)
        self.data, self.laps = data, laps
        self.compare_button.setEnabled(any(lap['best'] for lap in laps))
        self.database = Path(path)
        figure.set_dpi(self.figure.dpi)
        figure.set_size_inches(self.figure.get_size_inches(), forward=False)
        figure.tight_layout(rect=(0, 0, 1, 0.94))
        self.canvas.mpl_disconnect(self.motion_connection)
        self.canvas.figure = figure
        figure.set_canvas(self.canvas)
        self.motion_connection = self.canvas.mpl_connect('motion_notify_event', self.circuit_panel.on_motion)
        self.figure.clear()
        self.figure = figure
        self.navigation.update()
        metadata = data['metadata']
        for label, key in (('Circuit', 'TrackName'), ('Vehicle', 'CarName'),
                           ('Class', 'CarClass'), ('Session', 'SessionType'), ('Driver', 'DriverName')):
            self.metadata_labels[label].setText(str(metadata.get(key) or '—'))
        self.lap_list.blockSignals(True)
        self.lap_list.clear()
        for lap in laps:
            item = QListWidgetItem(lap_label(lap))
            if lap['best']:
                font = item.font()
                font.setBold(True)
                item.setFont(font)
                item.setBackground(QColor('#223A30'))
                item.setForeground(QColor(COLORS['Throttle Pos']))
            self.lap_list.addItem(item)
        self.lap_list.blockSignals(False)
        self.lap_list.setCurrentRow(selected)
        self.setWindowTitle(f'LMU Telemetry Analyzer — {self.database.name}')

    def load_failed(self, message):
        self.statusBar().showMessage('Could not open recording')
        QMessageBox.critical(self, 'Unable to open telemetry', message)

    def loading_finished(self):
        self.open_action.setEnabled(True)
        self.lap_list.setEnabled(True)
        self.export_action.setEnabled(self.data is not None)
        self.compare_button.setEnabled(any(lap['best'] for lap in self.laps))

    def select_lap(self, row):
        if self.data is None or not 0 <= row < len(self.laps):
            return
        try:
            best = next((lap for lap in self.laps if lap['best']), None)
            comparison_lap = best if self.compare_button.isChecked() else None
            draw_lap(self.data, self.figure, self.figure.axes[:5], self.laps[row], self.figure.axes[5],
                     self.throttle_threshold.value(), comparison_lap=comparison_lap,
                     horizontal_axis=self.horizontal_axis.currentText())
            self.circuit_panel.reset_cursor()
            # Discard zoom history from the previous lap.
            self.navigation.update()
            self.canvas.draw_idle()
            self.statusBar().showMessage(f'{self.database.name} | {lap_label(self.laps[row])}')
        except Exception as error:
            QMessageBox.critical(self, 'Unable to plot lap', str(error))

    def choose_export(self):
        if self.data is None:
            return
        lap = self.laps[self.lap_list.currentRow()]
        folder = Path(self.output_dir) if self.output_dir else self.database.parent / 'plots'
        default = folder / f'{self.database.stem}_lap{lap["number"]}_inputs.png'
        path, selected_filter = QFileDialog.getSaveFileName(
            self, 'Export displayed plots', str(default),
            'PNG image (*.png);;PDF document (*.pdf);;SVG image (*.svg)',
        )
        if not path:
            return
        if not Path(path).suffix:
            suffix = { 'PNG image (*.png)': '.png', 'PDF document (*.pdf)': '.pdf',
                       'SVG image (*.svg)': '.svg' }[selected_filter]
            path += suffix
        try:
            export_figure(self.figure, path)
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
