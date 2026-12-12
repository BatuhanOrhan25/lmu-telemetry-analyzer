"""Shared offline dashboard palette, Qt stylesheet and Matplotlib styling."""
BACKGROUND = '#18181B'
SIDEBAR = '#202024'
PLOT = '#242428'
PANEL = '#2B2B30'
BORDER = '#3F3F46'
TEXT = '#F4F4F5'
SECONDARY = '#A1A1AA'
REFERENCE = '#D4D4D8'
COLORS = {'Ground Speed':'#38BDF8', 'Brake Pos':'#F43F5E',
          'Throttle Pos':'#22C55E', 'Steering Pos':'#60A5FA',
          'Engine RPM':'#F59E0B', 'Gear':'#A78BFA'}
STYLESHEET = f'''
QMainWindow, QWidget {{ background: {BACKGROUND}; color: {TEXT}; font-size: 12px; }}
QWidget#sidebar, QWidget#sidebarControls {{ background: {SIDEBAR}; }}
QLabel {{ background: transparent; }}
QCheckBox#channelVisibilityToggle {{ spacing: 4px; }}
QMenuBar, QMenu, QToolBar, QStatusBar {{ background: {SIDEBAR}; color: {TEXT}; }}
QToolBar {{ border: none; spacing: 8px; padding: 5px; }}
QToolButton, QPushButton, QComboBox, QDoubleSpinBox {{ background: {PANEL}; color: {TEXT}; border: 1px solid {BORDER}; border-radius: 4px; padding: 5px; }}
QToolButton:hover, QPushButton:hover {{ background: {BORDER}; }}
QPushButton:checked {{ border: 1px solid #38BDF8; background: #263944; }}
QWidget:disabled {{ color: {SECONDARY}; }}
QListWidget {{ background: {PLOT}; border: 1px solid {BORDER}; border-radius: 4px; padding: 3px; }}
QListWidget::item {{ padding: 5px; }}
QListWidget::item:selected {{ background: #344652; color: {TEXT}; }}
QSplitter::handle {{ background: {BORDER}; }}
QTabWidget::pane {{ border: 1px solid {BORDER}; }}
QTabBar::tab {{ background: {PANEL}; color: {SECONDARY}; padding: 8px 18px; }}
QTabBar::tab:selected {{ background: {BORDER}; color: {TEXT}; }}
QToolTip {{ background: {PANEL}; color: {TEXT}; border: 1px solid {BORDER}; }}
'''


def style_axis(axis):
    axis.set_facecolor(PLOT)
    axis.tick_params(colors=SECONDARY, labelsize=9)
    axis.xaxis.label.set_color(TEXT)
    axis.yaxis.label.set_color(TEXT)
    axis.title.set_color(TEXT)
    for spine in axis.spines.values():
        spine.set_color(BORDER)
