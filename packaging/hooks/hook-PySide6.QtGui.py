"""Filter optional plugins before PyInstaller walks their native dependencies."""
from PyInstaller.utils.hooks.qt import add_qt6_dependencies
from release_support import filter_qt_entries

hiddenimports, binaries, datas = add_qt6_dependencies(__file__)
binaries = filter_qt_entries(binaries)
datas = filter_qt_entries(datas)
