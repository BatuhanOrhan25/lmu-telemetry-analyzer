"""Timestamp-aligned acceleration samples and unit/sign checks, independent of UI."""
from dataclasses import dataclass
import numpy as np
from distance_process import sample_timestamps
from track_map import interpolate_segments, EARTH_RADIUS

STANDARD_GRAVITY = 9.80665
ACCELERATION_CHANNELS = ('G Force Lat', 'G Force Long')


@dataclass
class GGSamples:
    times: np.ndarray
    lateral: np.ndarray
    longitudinal: np.ndarray


def acceleration_in_g(values, unit):
    """Convert declared units only; never infer units from sample magnitude."""
    normalized = (unit or '').strip().lower().replace('²', '2').replace(' ', '')
    factors = {'g': 1., 'm/s2': 1 / STANDARD_GRAVITY,
               'm/s^2': 1 / STANDARD_GRAVITY, 'm/s/s': 1 / STANDARD_GRAVITY}
    if normalized not in factors:
        raise ValueError(f'Acceleration unit {unit!r} is unsupported; expected g or m/s²')
    return np.asarray(values, dtype=float) * factors[normalized]


def acceleration_stream(data, name):
    if name not in data['channels'] or name not in data['channel_info']:
        raise ValueError(f'{name} unavailable')
    info = data['channel_info'][name]
    frequency = info['frequency']
    if frequency is None or not np.isfinite(frequency) or frequency <= 0:
        raise ValueError(f'Invalid sampling frequency for {name}')
    return (sample_timestamps(data, name),
            acceleration_in_g(data['channels'][name]['value'], info.get('unit')), frequency)


def gg_for_lap(data, lap):
    """Pair on lateral timestamps within the lap, interpolating adjacent long samples.

    No extrapolation, gap bridging, sign flipping or lap-boundary interpolation.
    Explicit timestamps take precedence; value-only recordings use the recorded
    clock and declared frequency under the existing shared-start assumption.
    """
    lt, lat, _ = acceleration_stream(data, 'G Force Lat')
    tt, long, frequency = acceleration_stream(data, 'G Force Long')
    lm = (lt >= lap['start']) & (lt < lap['end'])
    tm = (tt >= lap['start']) & (tt < lap['end'])
    times, lat = lt[lm], lat[lm]
    tt, long = tt[tm], long[tm].copy()
    bad = np.flatnonzero(np.diff(tt) <= 0)
    long[bad] = np.nan
    long[bad + 1] = np.nan
    aligned = interpolate_segments(times, tt, long, 1.5 / frequency)
    valid = np.isfinite(times) & np.isfinite(lat) & np.isfinite(aligned)
    # Duplicate or reversed lateral timestamps cannot establish a unique sample pair.
    bad = np.flatnonzero(np.diff(times) <= 0)
    valid[bad] = False
    valid[bad + 1] = False
    return GGSamples(times[valid] - lap['start'], lat[valid], aligned[valid])


def _correlation(a, b, mask):
    mask = mask & np.isfinite(a) & np.isfinite(b)
    if mask.sum() < 30 or np.std(a[mask]) < .05 or np.std(b[mask]) < .05:
        return None
    return float(np.corrcoef(a[mask], b[mask])[0, 1])


def verify_signs(data):
    """Check recorded signs against speed derivative and GPS leftward curvature.

    Evidence is descriptive, never an automatic channel shift or sign correction.
    Weak correlations leave direction unverified (e.g. older misaligned streams).
    """
    result = {'longitudinal_correlation': None, 'lateral_correlation': None}
    for name in ACCELERATION_CHANNELS:
        acceleration_stream(data, name)  # Validate both declared units first.
    t, long, _ = acceleration_stream(data, 'G Force Long')
    if 'Ground Speed' in data['channels'] and len(t) > 2:
        info = data['channel_info']['Ground Speed']
        unit = info.get('unit', '').lower()
        if unit in ('km/h', 'm/s'):
            speed = interpolate_segments(t, sample_timestamps(data, 'Ground Speed'),
                data['channels']['Ground Speed']['value'].to_numpy(dtype=float), 1.5 / info['frequency'])
            if unit == 'km/h':
                speed /= 3.6
            if np.all(np.diff(t) > 0):
                derivative = np.gradient(speed, t)
                result['longitudinal_correlation'] = _correlation(
                    long, derivative, (speed > 15) & (abs(derivative) < 15) & (abs(long) > .1))
    t, lat, _ = acceleration_stream(data, 'G Force Lat')
    names = ('GPS Latitude', 'GPS Longitude')
    if all(name in data['channels'] for name in names) and len(t) > 2 and np.all(np.diff(t) > 0):
        coords = [interpolate_segments(t, sample_timestamps(data, name),
            data['channels'][name]['value'].to_numpy(dtype=float),
            1.5 / data['channel_info'][name]['frequency']) for name in names]
        latitude, longitude = coords
        if np.isfinite(latitude).any():
            x = EARTH_RADIUS * np.cos(np.deg2rad(np.nanmedian(latitude))) * np.deg2rad(longitude)
            y = EARTH_RADIUS * np.deg2rad(latitude)
            vx, vy = np.gradient(x, t), np.gradient(y, t)
            ax, ay = np.gradient(vx, t), np.gradient(vy, t)
            speed = np.hypot(vx, vy)
            left = np.divide(vx * ay - vy * ax, speed, out=np.full_like(speed, np.nan), where=speed > 0)
            result['lateral_correlation'] = _correlation(
                lat, left, (speed > 20) & (abs(left) < 30) & (abs(lat) > .2))
    return result


def sign_description(evidence):
    descriptions = []
    for name, positive, negative in [('lateral', 'left', 'right'),
                                      ('longitudinal', 'acceleration', 'braking')]:
        correlation = evidence.get(name + '_correlation')
        direction = 'unverified'
        if correlation is not None and abs(correlation) >= .7:
            direction = '+ ' + (positive if correlation > 0 else negative) + ' verified'
        descriptions.append(f'{name}: {direction}')
    return 'Recorded signs · ' + ' · '.join(descriptions)
