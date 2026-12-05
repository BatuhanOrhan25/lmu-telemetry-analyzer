"""Distance coordinates for original samples; independent of plotting and Qt."""

import numpy as np


def sample_timestamps(data, name):
    """Prefer channel ts, otherwise index the recorded clock from a shared start.

    Frequency-only formats cannot reveal individual channel phase offsets.
    channel_info.start_time can explicitly override the assumed shared start.
    """
    samples = data['channels'][name]
    if 'ts' in samples:
        return samples['ts'].to_numpy(dtype=float)
    info = data['channel_info'][name]
    frequency = info['frequency']
    if frequency is None or not np.isfinite(frequency) or frequency <= 0:
        raise ValueError(f'Invalid sampling frequency for {name}: {frequency}')
    start = info.get('start_time', data['recording_start'])
    timestamps = start + np.arange(len(samples)) / frequency
    clock = data.get('sample_clock')
    if clock is not None and start == data['recording_start']:
        clock = np.asarray(clock, dtype=float)
        if len(clock):
            positions = np.arange(len(samples)) * data['clock_frequency'] / frequency
            timestamps = np.interp(positions, np.arange(len(clock)), clock,
                                   left=np.nan, right=np.nan)
    return timestamps


def distance_at_times(data, lap, relative_times):
    """Interpolate only adjacent valid Lap Dist measurements in this lap.

    Invalid coordinates remain NaN so plots break rather than bridge gaps.
    Reversals are suppressed until the previous high water mark is recovered.
    Gaps larger than 1.5 nominal periods are not bridged. No extrapolation,
    boundary anchors, sorting, or inferred track length is used.
    """
    query = np.asarray(relative_times, dtype=float) + lap['start']
    result = np.full(query.shape, np.nan)
    if 'Lap Dist' not in data['channels']:
        return result
    times = sample_timestamps(data, 'Lap Dist')
    values = data['channels']['Lap Dist']['value'].to_numpy(dtype=float).copy()
    inside = (times >= lap['start']) & (times < lap['end'])
    times, values = times[inside], values[inside]
    high = -np.inf
    for index, value in enumerate(values):
        if not np.isfinite(value) or value < 0 or value < high:
            values[index] = np.nan
        else:
            high = value
    if not len(times):
        return result
    # Unordered or duplicate timestamps are unsafe; invalidate both neighbours.
    bad = np.flatnonzero(~np.isfinite(np.diff(times)) | (np.diff(times) <= 0))
    values[bad] = np.nan
    values[bad + 1] = np.nan
    period = 1 / data['channel_info']['Lap Dist']['frequency']
    for index in range(len(times) - 1):
        t1, t2 = times[index:index + 2]
        d1, d2 = values[index:index + 2]
        if not np.isfinite(d1 + d2) or not 0 < t2 - t1 <= 1.5 * period:
            continue
        mask = (query >= t1) & (query <= t2)
        result[mask] = d1 + (d2 - d1) * (query[mask] - t1) / (t2 - t1)
    for time, value in zip(times, values):
        if np.isfinite(value):
            result[query == time] = value
    return result
