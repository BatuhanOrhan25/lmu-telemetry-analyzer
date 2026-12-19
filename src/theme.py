"""Central Abyss-inspired palette for Qt, Matplotlib and offline exports."""
BACKGROUND = '#040B18'
SIDEBAR = '#100722'
PANEL = '#151329'
PLOT = '#081222'
TABLE_ROW = '#100E23'
TABLE_ALTERNATE = PANEL
SELECTED = '#26164A'
BORDER = '#302445'
GRID = '#24304A'
TEXT = '#E5E9F5'
SECONDARY = '#9DA9C4'
REFERENCE = '#CBD5E1'
BEST = '#C084FC'
FASTER = '#00E676'
SLOWER = '#FF4560'
ACCENT = '#38BDF8'
COLORS = {'Ground Speed': ACCENT, 'Brake Pos': SLOWER,
          'Throttle Pos': FASTER, 'Steering Pos': '#818CF8',
          'Engine RPM': '#FFBF47', 'Gear': BEST}
TIMING_COLORS = {'purple': BEST, 'green': FASTER, 'red': SLOWER, 'grey': SECONDARY}

STYLESHEET = f'''
QMainWindow, QWidget {{ background: {BACKGROUND}; color: {TEXT}; font-size: 12px; }}
QWidget#sidebar, QWidget#sidebarControls {{ background: {SIDEBAR}; }}
QLabel {{ background: transparent; }}
QLabel#overviewLegend {{ color: {SECONDARY}; padding: 8px; }}
QCheckBox {{ spacing: 6px; background: transparent; }}
QCheckBox#channelVisibilityToggle {{ spacing: 4px; }}
QCheckBox:hover {{ color: {BEST}; }}
QCheckBox::indicator:unchecked, QAbstractItemView::indicator:unchecked {{ border: 1px solid {SECONDARY}; background: {PLOT}; border-radius: 2px; }}
QCheckBox::indicator:unchecked:hover, QAbstractItemView::indicator:unchecked:hover {{ border-color: {BEST}; background: {SELECTED}; }}
QCheckBox::indicator:unchecked:disabled, QAbstractItemView::indicator:unchecked:disabled {{ border-color: {BORDER}; }}
QMenuBar, QMenu, QToolBar, QStatusBar {{ background: {SIDEBAR}; color: {TEXT}; }}
QMenu {{ border: 1px solid {BORDER}; }}
QMenuBar::item:selected, QMenu::item:selected {{ background: {SELECTED}; color: {TEXT}; }}
QMenu::separator {{ background: {BORDER}; height: 1px; margin: 4px; }}
QToolBar {{ border: none; spacing: 8px; padding: 5px; }}
QToolButton, QPushButton, QComboBox, QDoubleSpinBox, QSpinBox {{ background: {PANEL}; color: {TEXT}; border: 1px solid {BORDER}; border-radius: 4px; padding: 5px; }}
QToolButton:hover, QPushButton:hover, QComboBox:hover {{ background: {SELECTED}; border-color: {BEST}; }}
QToolButton:pressed, QPushButton:pressed, QToolButton:checked, QPushButton:checked {{ border: 1px solid {BEST}; background: {SELECTED}; }}
QPushButton:focus, QToolButton:focus, QComboBox:focus, QLineEdit:focus {{ border: 1px solid {BEST}; }}
QWidget:disabled {{ color: {SECONDARY}; }}
QLineEdit, QTextEdit, QPlainTextEdit {{ background: {PLOT}; color: {TEXT}; border: 1px solid {BORDER}; selection-background-color: {SELECTED}; selection-color: {TEXT}; }}
QAbstractItemView {{ background: {PLOT}; alternate-background-color: {PANEL}; color: {TEXT}; selection-background-color: {SELECTED}; selection-color: {TEXT}; border: 1px solid {BORDER}; }}
QListWidget {{ border-radius: 4px; padding: 3px; }}
QListWidget::item {{ padding: 5px; }}
QAbstractItemView::item:hover, QAbstractItemView::item:selected {{ background: {SELECTED}; color: {TEXT}; }}
QTableWidget {{ background: {TABLE_ROW}; alternate-background-color: {TABLE_ALTERNATE}; gridline-color: {GRID}; }}
QTableWidget::item:hover {{ background: {SELECTED}; }}
QHeaderView::section, QTableCornerButton::section {{ background: {PANEL}; color: {TEXT}; padding: 10px; border: 1px solid {BORDER}; }}
QSplitter::handle {{ background: {BORDER}; }}
QTabWidget::pane {{ border: 1px solid {BORDER}; }}
QTabBar::tab {{ background: {PANEL}; color: {SECONDARY}; padding: 8px 18px; }}
QTabBar::tab:hover, QTabBar::tab:selected {{ background: {SELECTED}; color: {TEXT}; }}
QToolTip {{ background: {PANEL}; color: {TEXT}; border: 1px solid {BORDER}; }}
QScrollBar:vertical, QScrollBar:horizontal {{ background: {SIDEBAR}; border: none; }}
QScrollBar::handle:vertical, QScrollBar::handle:horizontal {{ background: {BORDER}; min-width: 16px; min-height: 16px; border-radius: 3px; }}
QScrollBar::handle:hover {{ background: {SELECTED}; }}
'''


def apply_theme(app):
    """Style platform widgets and owned dialogs; keep Qt optional for headless plots."""
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QColor, QPalette

    app.setStyle('Fusion')
    app.setAttribute(Qt.ApplicationAttribute.AA_DontUseNativeDialogs, True)
    palette = QPalette()
    roles = {'Window': BACKGROUND, 'WindowText': TEXT, 'Base': PLOT,
             'AlternateBase': PANEL, 'ToolTipBase': PANEL, 'ToolTipText': TEXT,
             'Text': TEXT, 'Button': PANEL, 'ButtonText': TEXT, 'BrightText': TEXT,
             'Highlight': SELECTED, 'HighlightedText': TEXT, 'Link': ACCENT,
             'LinkVisited': BEST, 'Light': SECONDARY, 'Midlight': BORDER,
             'Dark': SIDEBAR, 'Mid': BORDER, 'Shadow': BACKGROUND,
             'PlaceholderText': SECONDARY}
    for role, color in roles.items():
        palette.setColor(getattr(QPalette.ColorRole, role), QColor(color))
    for role in ('WindowText', 'Text', 'ButtonText'):
        palette.setColor(QPalette.ColorGroup.Disabled, getattr(QPalette.ColorRole, role), QColor(SECONDARY))
    app.setPalette(palette)
    app.setStyleSheet(STYLESHEET)


def style_axis(axis):
    axis.set_facecolor(PLOT)
    axis.tick_params(colors=SECONDARY, labelsize=9)
    axis.xaxis.label.set_color(TEXT)
    axis.yaxis.label.set_color(TEXT)
    axis.title.set_color(TEXT)
    axis.set_axisbelow(True)
    axis.tick_params(which='both', grid_color=GRID)
    for spine in axis.spines.values():
        spine.set_color(BORDER)
