"""Offline reference trajectory reconstruction and gap-aware coordinate lookup."""
from dataclasses import dataclass
import numpy as np
from distance_process import distance_at_times, sample_timestamps
from data_process import get_laps

EARTH_RADIUS = 6371000.0


def interpolate_segments(query, coordinates, values, max_gap=np.inf):
    """Interpolate adjacent finite, increasing coordinates only; never extrapolate."""
    q = np.atleast_1d(query).astype(float)
    result = np.full(q.shape, np.nan)
    coordinates, values = np.asarray(coordinates), np.asarray(values)
    # Process contiguous runs, retaining NaN breaks and rejecting reversals.
    valid = np.isfinite(coordinates) & np.isfinite(values)
    starts = np.flatnonzero(valid & ~np.r_[False, valid[:-1]])
    ends = np.flatnonzero(valid & ~np.r_[valid[1:], False]) + 1
    for start, end in zip(starts, ends):
        c, v = coordinates[start:end], values[start:end]
        splits = np.r_[0, np.flatnonzero((np.diff(c) <= 0) | (np.diff(c) > max_gap)) + 1, len(c)]
        for left, right in zip(splits[:-1], splits[1:]):
            cc, vv = c[left:right], v[left:right]
            if not len(cc):
                continue
            mask = (q >= cc[0]) & (q <= cc[-1])
            result[mask] = np.interp(q[mask], cc, vv)
    return result


@dataclass
class TrackMap:
    lap_number: int
    distance: np.ndarray
    x: np.ndarray
    y: np.ndarray
    latitude_ref: float
    longitude_ref: float

    def position(self, distance):
        return (interpolate_segments(distance, self.distance, self.x),
                interpolate_segments(distance, self.distance, self.y))


def visible_track_segments(track, coordinates, limits):
    """Clip adjacent trajectory segments to the visible coordinate interval.

    Coordinates can be reference distance or selected-lap elapsed time. Invalid
    pairs remain gaps; endpoints are interpolated without rebuilding the map.
    """
    lower, upper = sorted(limits)
    c = np.asarray(coordinates)
    points = np.c_[track.x, track.y]
    c1, c2 = c[:-1], c[1:]
    valid = (np.isfinite(points[:-1]).all(axis=1) & np.isfinite(points[1:]).all(axis=1)
             & np.isfinite(c1) & np.isfinite(c2) & (c2 > c1)
             & (c2 >= lower) & (c1 <= upper))
    a, b = points[:-1][valid], points[1:][valid]
    c1, c2 = c1[valid], c2[valid]
    start = np.clip((lower - c1) / (c2 - c1), 0, 1)
    end = np.clip((upper - c1) / (c2 - c1), 0, 1)
    return np.stack([a + start[:, None] * (b - a),
                     a + end[:, None] * (b - a)], axis=1)


def reconstruct_track(data):
    """Use the fastest completed timed lap; no fallback to a different trajectory.

    Coordinates describe the driven reference line, not circuit boundaries.
    Missing/unusable GPS leaves gaps. No closure or finish-line extrapolation.
    """
    laps = [lap for lap in get_laps(data)
            if lap['complete'] and not lap['out_lap'] and lap['duration'] > 0]
    if not laps or not all(name in data['channels'] for name in ('GPS Latitude', 'GPS Longitude', 'Lap Dist')):
        return None
    lap = min(laps, key=lambda item: item['duration'])
    times = sample_timestamps(data, 'GPS Latitude')
    mask = (times >= lap['start']) & (times < lap['end'])
    times = times[mask]
    latitude = data['channels']['GPS Latitude']['value'].to_numpy(dtype=float)[mask]
    longitude_values = data['channels']['GPS Longitude']['value'].to_numpy(dtype=float).copy()
    longitude_values[np.abs(longitude_values) > 180] = np.nan
    longitude = interpolate_segments(
        times, sample_timestamps(data, 'GPS Longitude'),
        longitude_values,
        1.5 / data['channel_info']['GPS Longitude']['frequency'])
    distance = distance_at_times(data, lap, times - lap['start'])
    valid = (np.isfinite(latitude) & np.isfinite(longitude) & np.isfinite(distance)
             & (np.abs(latitude) <= 90) & (np.abs(longitude) <= 180))
    if np.count_nonzero(valid) < 2:
        return None
    first = np.flatnonzero(valid)[0]
    lat_ref, lon_ref = np.deg2rad([latitude[first], longitude[first]])
    x = EARTH_RADIUS * np.cos(lat_ref) * (np.deg2rad(longitude) - lon_ref)
    y = EARTH_RADIUS * (np.deg2rad(latitude) - lat_ref)
    x[~valid] = y[~valid] = distance[~valid] = np.nan
    # Insert explicit breaks at missing GPS rows, duplicate or unordered timestamps.
    breaks = np.flatnonzero((np.diff(times) <= 0) |
                           (np.diff(times) > 1.5 / data['channel_info']['GPS Latitude']['frequency'])) + 1
    for array in (x, y, distance):
        array[breaks] = np.nan
    return TrackMap(lap['number'], distance, x, y, lat_ref, lon_ref)
