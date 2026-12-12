"""Cursor-centered Matplotlib navigation independent of Qt."""
import numpy as np


class PlotNavigation:
    def __init__(self, canvas, axes, two_dimensional=False, busy=lambda: False):
        self.canvas, self.axes = canvas, list(axes)
        self.two_dimensional, self.busy = two_dimensional, busy
        self.drag = None
        self.connections = [canvas.mpl_connect(name, handler) for name, handler in (
            ('scroll_event', self.on_scroll), ('button_press_event', self.on_press),
            ('motion_notify_event', self.on_motion), ('button_release_event', self.on_release),
            ('figure_leave_event', self.on_release))]
        self.capture_home()

    def capture_home(self):
        self.home = [(axis.get_xlim(), axis.get_ylim()) for axis in self.axes]
        self.drag = None

    def disconnect(self):
        for connection in self.connections:
            self.canvas.mpl_disconnect(connection)

    def reset(self):
        """Restore the full plotted lap, including vertical limits after toolbar zoom."""
        self.drag = None
        for axis, (xlim, ylim) in zip(self.axes, self.home):
            axis.set_xlim(xlim)
            axis.set_ylim(ylim)
        self.canvas.draw_idle()

    def on_scroll(self, event):
        if self.busy() or event.inaxes not in self.axes or event.xdata is None:
            return
        step = getattr(event, 'step', 0)
        if not np.isfinite(step) or not step:
            return
        factor = 1.2 ** (-np.clip(step, -10, 10))
        axis = event.inaxes
        limits = event.xdata + (np.asarray(axis.get_xlim()) - event.xdata) * factor
        if not np.isfinite(limits).all() or np.ptp(limits) < 1e-6:
            return
        axis.set_xlim(limits)
        if self.two_dimensional and event.ydata is not None and np.isfinite(event.ydata):
            axis.set_ylim(event.ydata + (np.asarray(axis.get_ylim()) - event.ydata) * factor)
        self.canvas.draw_idle()

    def on_press(self, event):
        if self.busy() or event.inaxes not in self.axes or event.button not in (1, 2):
            return
        axis = event.inaxes
        self.drag = (axis, event.x, event.y, axis.get_xlim(), axis.get_ylim())

    def on_motion(self, event):
        if self.drag is None or self.busy() or event.x is None or event.y is None:
            return
        axis, x, y, xlim, ylim = self.drag
        dx = (event.x - x) * np.ptp(xlim) / axis.bbox.width
        axis.set_xlim(np.asarray(xlim) - dx)
        if self.two_dimensional:
            dy = (event.y - y) * np.ptp(ylim) / axis.bbox.height
            axis.set_ylim(np.asarray(ylim) - dy)
        self.canvas.draw_idle()

    def on_release(self, event):
        self.drag = None
