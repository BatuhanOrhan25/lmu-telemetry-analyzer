"""Lap boundaries and native-sample telemetry preparation; no GUI or I/O."""

import numpy as np
import pandas as pd

from distance_process import sample_timestamps

DEFAULT_THROTTLE_DERIVATIVE_THRESHOLD = 500.0


def clean_throttle_blips(values, frequency, recording_start, gear_events,
                         derivative_threshold=DEFAULT_THROTTLE_DERIVATIVE_THRESHOLD,
                         gear_window=0.1, max_blip_duration=0.3,
                         recovery_tolerance=2.0):
    """Hold pre-blip throttle through short, gear-correlated excursions.

    Derivatives use raw consecutive samples in percentage points per second.
    Both dips and spikes qualify. Recovery must reach/cross the preceding
    value (within recovery_tolerance percentage points) within the duration
    limit. Unrecovered changes are retained. The returned array is a copy.
    """
    parameters = (frequency, derivative_threshold, gear_window,
                  max_blip_duration, recovery_tolerance)
    if not all(np.isfinite(value) for value in parameters):
        raise ValueError('Throttle cleaning parameters must be finite')
    if frequency <= 0 or derivative_threshold <= 0:
        raise ValueError('Frequency and derivative threshold must be positive')
    if gear_window < 0 or max_blip_duration <= 0 or recovery_tolerance < 0:
        raise ValueError('Invalid throttle cleaning time window or tolerance')
    raw = np.asarray(values, dtype=float)
    cleaned = raw.copy()
    if len(raw) < 3 or gear_events.empty:
        return cleaned
    gears = gear_events.sort_values('ts')
    # The first event establishes a gear; repeated states are not shifts.
    shifts = gears.loc[gears['value'].diff().notna() & gears['value'].diff().ne(0), 'ts'].to_numpy()
    if not len(shifts):
        return cleaned
    derivative = np.diff(raw) * frequency
    candidates = np.flatnonzero(np.abs(derivative) > derivative_threshold) + 1
    skip_until = 0
    for index in candidates:
        if index < skip_until:
            continue
        time = recording_start + index / frequency
        left = np.searchsorted(shifts, time - 1 / frequency - gear_window)
        right = np.searchsorted(shifts, time + gear_window, side='right')
        if left == right:
            continue
        baseline = raw[index - 1]
        direction = np.sign(raw[index] - baseline)
        if abs(raw[index] - baseline) <= recovery_tolerance:
            continue
        stop = min(len(raw), index + int(np.floor(max_blip_duration * frequency)) + 1)
        excursion = raw[index:stop]
        # Never fill across missing samples.
        missing = np.flatnonzero(~np.isfinite(excursion))
        if len(missing):
            excursion = excursion[:missing[0]]
        recovery = np.flatnonzero(direction * (excursion - baseline) <= recovery_tolerance)
        if not len(recovery):
            continue
        end = index + recovery[0]
        cleaned[index:end] = baseline
        skip_until = end + 1
    return cleaned


def get_lap_bounds(data, lap_number):
    """Return stored session timestamps for a complete lap's [start, end)."""
    laps = data["events"]["Lap"].sort_values("ts").reset_index(drop=True)
    matches = laps.index[laps["value"] == lap_number]
    if len(matches) != 1:
        raise ValueError(f"Expected one start for lap {lap_number}; found {len(matches)}")
    index = matches[0]
    if index + 1 >= len(laps):
        raise ValueError(f"Lap {lap_number} has no recorded end boundary")
    return float(laps.loc[index, "ts"]), float(laps.loc[index + 1, "ts"])


def get_laps(data):
    """Describe every recorded lap, including the out lap and final partial lap."""
    boundaries = data["events"]["Lap"].sort_values("ts").reset_index(drop=True)
    recording_end = max(
        float(data["recording_start"]) + len(data["channels"][name]) / info["frequency"]
        for name, info in data["channel_info"].items()
        if info["frequency"] and info["frequency"] > 0
    )
    times = data["events"]["Lap Time"].sort_values("ts")
    result = []
    for index, row in boundaries.iterrows():
        complete = index + 1 < len(boundaries)
        end = float(boundaries.iloc[index + 1]["ts"]) if complete else recording_end
        # Lap Time is emitted at the next lap boundary and describes the lap just finished.
        reported = times.loc[(times["ts"] - end).abs() < 0.1, "value"]
        duration = float(reported.iloc[-1]) if complete and len(reported) else end - float(row["ts"])
        result.append(dict(number=int(row["value"]), start=float(row["ts"]),
                           end=end, duration=duration, complete=complete,
                           out_lap=index == 0, best=False))
    candidates = [lap for lap in result if lap["complete"] and not lap["out_lap"] and lap["duration"] > 0]
    if candidates:
        min(candidates, key=lambda lap: lap["duration"])["best"] = True
    return result


def lap_label(lap):
    minutes, seconds = divmod(lap['duration'], 60)
    status = ' — BEST' if lap['best'] else ''
    if lap['out_lap']:
        status += ' — out lap'
    if not lap['complete']:
        status += ' — incomplete'
    return f"Lap {lap['number']}: {int(minutes)}:{seconds:06.3f}{status}"


def channel_for_lap(data, name, lap,
                    throttle_derivative_threshold=DEFAULT_THROTTLE_DERIVATIVE_THRESHOLD):
    """Return lap-relative sample times and values at the stored sampling rate."""
    samples = data['channels'][name]
    frequency = data['channel_info'][name]['frequency']
    if frequency is None or frequency <= 0:
        raise ValueError(f'Invalid sampling frequency for {name}: {frequency}')
    timestamps = sample_timestamps(data, name)
    values = samples['value'].to_numpy()
    if name == 'Throttle Pos':
        # Clean before slicing so blips straddling lap boundaries are handled.
        values = clean_throttle_blips(values, frequency, data['recording_start'],
                                      data['events']['Gear'], throttle_derivative_threshold)
    mask = (timestamps >= lap['start']) & (timestamps < lap['end'])
    return timestamps[mask] - lap['start'], values[mask]


def gears_for_lap(data, lap):
    """Carry the last known gear into the lap and extend it to the lap end."""
    start, end = lap['start'], lap['end']
    gears = data['events']['Gear'].sort_values('ts')
    previous = gears.loc[gears['ts'] <= start].tail(1).copy()
    previous.loc[:, 'ts'] = start
    changes = gears.loc[(gears['ts'] > start) & (gears['ts'] < end)]
    gears = pd.concat([previous, changes])
    if gears.empty:
        return np.array([]), np.array([])
    return (np.r_[gears['ts'].to_numpy() - start, end - start],
            np.r_[gears['value'].to_numpy(), gears['value'].iloc[-1]])
