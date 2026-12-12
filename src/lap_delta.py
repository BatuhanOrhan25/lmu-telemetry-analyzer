"""Elapsed time at first reliable forward distance crossings; no plotting or I/O.

Lap events establish the time origin. Distance samples are never sorted or
resampled in time, and source arrays are never modified.
"""
from dataclasses import dataclass
import numpy as np
from distance_process import sample_timestamps


@dataclass
class LapDelta:
    distance: np.ndarray
    selected_time: np.ndarray
    best_time: np.ndarray
    delta: np.ndarray
    diagnostic: str

    def at(self, distance):
        """Interpolate only between adjacent valid grid points."""
        if not np.isfinite(distance) or not len(self.distance):
            return np.nan
        i = np.searchsorted(self.distance, distance)
        if i < len(self.distance) and self.distance[i] == distance:
            return float(self.delta[i])
        if i == 0 or i == len(self.distance):
            return np.nan
        return float(np.interp(distance, self.distance[i-1:i+1], self.delta[i-1:i+1]))


def forward_crossings(data, lap):
    """Return chronological, disjoint forward interpolation intervals (s1,s2,t1,t2).

    A high water mark protects the first crossing, including after reversals
    and resets. Recovery can cross that mark within an original adjacent pair.
    Missing samples, invalid clocks and clock gaps are not bridged. Stationary
    dwell is included in the next forward interval, not removed by deduplication.
    """
    if 'Lap Dist' not in data['channels']:
        return []
    times = sample_timestamps(data, 'Lap Dist')
    distances = data['channels']['Lap Dist']['value'].to_numpy(dtype=float).copy()
    # A sample with an unknown clock cannot safely be crossed after slicing.
    missing_clock = np.flatnonzero(~np.isfinite(times))
    for offset in (-1, 0, 1):
        neighbours = missing_clock + offset
        neighbours = neighbours[(neighbours >= 0) & (neighbours < len(distances))]
        distances[neighbours] = np.nan
    mask = (times >= lap['start']) & (times <= lap['end'])
    t, s = times[mask] - lap['start'], distances[mask].copy()
    bad = np.flatnonzero(np.diff(t) <= 0)
    s[bad] = np.nan
    s[bad + 1] = np.nan
    frequency = data['channel_info']['Lap Dist']['frequency']
    period = 1 / frequency if frequency and np.isfinite(frequency) and frequency > 0 else np.nan
    if not np.isfinite(period):
        steps = np.diff(t)
        period = np.median(steps[steps > 0]) if np.any(steps > 0) else 0
    intervals = []
    high = -np.inf
    # A timed lap boundary is a measured crossing at s=0. Only connect it
    # when the first native pair supports a nearby forward departure.
    if (not lap.get('out_lap', False) and len(t) and s[0] == 0
            and 0 <= t[0] <= 1.5 * period):
        intervals.append((0., 0., 0., 0.))
    if (not lap.get('out_lap', False) and len(t) >= 2 and 0 < t[0] <= 1.5 * period
            and np.isfinite(s[:2]).all() and 0 <= s[0] < s[1]
            and 0 < t[1] - t[0] <= 1.5 * period
            and s[0] <= (s[1] - s[0]) / (t[1] - t[0]) * t[0] * 1.5):
        if s[0] > 0:
            intervals.append((0., s[0], 0., t[0]))
    for i in range(len(s)):
        a = s[i]
        if not np.isfinite(a) or a < 0:
            continue
        previous_high = high
        high = max(high, a)
        # An isolated measurement still establishes its exact first arrival;
        # never substitute a later recovery crossing for that observation.
        if a > previous_high and (not intervals or intervals[-1][1] < a):
            intervals.append((a, a, t[i], t[i]))
        if i + 1 >= len(s):
            continue
        b = s[i+1]
        dt = t[i+1] - t[i]
        if (not np.isfinite(b) or b <= a or a < 0 or
                not 0 < dt <= 1.5 * period or b <= previous_high):
            continue
        left = max(a, previous_high)
        start = np.interp(left, [a, b], [t[i], t[i+1]])
        intervals.append((left, b, start, t[i+1]))
    return intervals


def elapsed_at_distance(intervals, grid):
    """Use NumPy linear interpolation on strictly increasing adjacent distances."""
    result = np.full(np.shape(grid), np.nan)
    for s1, s2, t1, t2 in intervals:
        left = np.searchsorted(grid, s1, side='left')
        right = np.searchsorted(grid, s2, side='right')
        indices = np.arange(left, right)
        indices = indices[~np.isfinite(result[indices])]
        result[indices] = t1 if s1 == s2 else np.interp(grid[indices], [s1, s2], [t1, t2])
    return result


def calculate_lap_delta(data, selected, best):
    """Calculate a common 1 m grid, leaving unreliable positions as NaN.

    The best parameter accepts any reference lap; its name is retained for API
    compatibility. Incomplete references use only their reliable coverage.
    No finish anchor or endpoint correction is inferred from a recorded lap
    time. Diagnostics explicitly distinguish the covered endpoint from S/F.
    """
    empty = np.array([], dtype=float)
    if best is None:
        return LapDelta(empty, empty, empty, empty, 'Delta unavailable: no reference lap')
    selected_intervals = forward_crossings(data, selected)
    best_intervals = forward_crossings(data, best)
    if not selected_intervals or not best_intervals:
        return LapDelta(empty, empty, empty, empty, 'Delta unavailable: insufficient reliable Lap Dist samples')
    lower = max(selected_intervals[0][0], best_intervals[0][0])
    upper = min(selected_intervals[-1][1], best_intervals[-1][1])
    grid = np.arange(np.ceil(lower), np.floor(upper) + 1, dtype=float)
    st = elapsed_at_distance(selected_intervals, grid)
    bt = elapsed_at_distance(best_intervals, grid)
    delta = st - bt
    valid = np.flatnonzero(np.isfinite(delta))
    if not len(valid):
        diagnostic = 'Delta unavailable: no common reliable distance coverage'
    else:
        i = valid[-1]
        diagnostic = f'Last covered delta {delta[i]:+.4f} s at {grid[i]:.0f} m'
        if selected.get('complete', False) and best.get('complete', False):
            recorded = selected['duration'] - best['duration']
            diagnostic += f'; recorded lap difference {recorded:+.4f} s; discrepancy {delta[i]-recorded:+.4f} s'
            diagnostic += (f'; endpoint before S/F by {selected["end"]-selected["start"]-st[i]:.4f}'
                           f' / {best["end"]-best["start"]-bt[i]:.4f} s (selected / reference)')
        else:
            diagnostic += '; ' + ('selected lap incomplete' if not selected.get('complete', False)
                                    else 'reference lap incomplete')
    return LapDelta(grid, st, bt, delta, diagnostic)
