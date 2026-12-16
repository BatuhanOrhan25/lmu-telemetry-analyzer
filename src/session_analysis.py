"""Session timing analysis independent of Qt and plotting.

Timing events are sparse state updates in seconds. Sector2 is cumulative.
No explicit lap-validity event is recorded: validity below means a positive
recorded time consistent with a full observed lap (excluding the first lap).
"""
from dataclasses import dataclass
from math import isfinite
from statistics import fmean, median, pstdev

import numpy as np

from data_process import get_laps
from distance_process import distance_at_times, sample_timestamps

# Events are quantized to roughly 20 ms; allow two ticks plus float rounding.
TIMING_TOLERANCE = 0.05
EQUALITY_TOLERANCE = 0.0005


@dataclass(frozen=True)
class LapTiming:
    number: int
    sectors: tuple[float | None, float | None, float | None]
    total: float | None
    valid: bool
    status: str
    issues: tuple[str, ...] = ()


@dataclass(frozen=True)
class SessionOverview:
    laps: tuple[LapTiming, ...]
    reference: LapTiming | None
    best_sectors: tuple[float | None, float | None, float | None]
    theoretical_best: float | None
    valid_count: int


@dataclass(frozen=True)
class LapConsistency:
    mean: float | None
    median: float | None
    population_stddev: float | None
    count: int
    included_laps: tuple[int, ...]


def calculate_consistency(overview, included_laps=None):
    """Summarize selected valid laps in seconds; empty selections are unavailable.

    Invalid laps cannot be admitted by a manual selection. Reference and sector
    best calculations are deliberately independent of this selection.
    """
    selection = None if included_laps is None else set(included_laps)
    laps = [lap for lap in overview.laps
            if lap.valid and lap.total is not None and isfinite(lap.total) and lap.total > 0
            and (selection is None or lap.number in selection)]
    values = [lap.total for lap in laps]
    if not values:
        return LapConsistency(None, None, None, 0, ())
    return LapConsistency(fmean(values), median(values), pstdev(values), len(values),
                          tuple(lap.number for lap in laps))


@dataclass(frozen=True)
class SectorRange:
    sector: int
    elapsed: tuple[float, float]
    distance: tuple[float, float]


def sector_navigation_ranges(data, lap):
    """Map actual 1→2→0 sector crossings to native lap distance, without extrapolation.

    Missing/ambiguous transitions, conflicting official splits or gaps in distance
    coverage disable affected sectors. The first and last native samples clip
    start/finish to supported telemetry (at most 1.5 sample periods from the line).
    Partial laps may expose already traversed sectors, never an unfinished one.
    """
    unavailable = (None, None, None)
    events = data['events'].get('Current Sector')
    if (lap['out_lap'] or _state(data, 'In Pits', lap['start']) == 1
            or events is None or events.empty or 'Lap Dist' not in data['channels']):
        return unavailable
    events = events.sort_values('ts')
    initial = events.loc[events.ts <= lap['start'] + 1e-6]
    if initial.empty or initial.iloc[-1]['value'] != 1:
        return unavailable
    crossings = events.loc[(events.ts > lap['start'] + 1e-6) & (events.ts < lap['end'])]
    states = crossings['value'].tolist()
    # A second start, reversed sequence or duplicate split is ambiguous.
    if states not in ([], [2], [2, 0]):
        return unavailable
    if lap['complete']:
        finish = events.loc[(events.ts-lap['end']).abs() <= 1e-6]
        if finish.empty or finish.iloc[-1]['value'] != 1:
            return unavailable
    frequency = data['channel_info']['Lap Dist']['frequency']
    if frequency is None or not isfinite(frequency) or frequency <= 0:
        return unavailable
    times = sample_timestamps(data, 'Lap Dist')
    inside = times[(times >= lap['start']) & (times < lap['end']) & np.isfinite(times)]
    if len(inside) < 2:
        return unavailable
    period = 1 / frequency
    boundary_times = [float(inside[0]), None, None, float(inside[-1]) if lap['complete'] else None]
    if inside[0] - lap['start'] > 1.5 * period:
        boundary_times[0] = None
    if lap['complete'] and lap['end'] - inside[-1] > 1.5 * period:
        boundary_times[3] = None
    for i, crossing in enumerate(crossings.itertuples(), 1):
        elapsed = float(crossing.ts) - lap['start']
        current = _current_split(data, f'Current Sector{i}', lap)
        last = _state(data, f'Last Sector{i}', lap['end']) if lap['complete'] else None
        if any(value is not None and abs(value-elapsed) > TIMING_TOLERANCE
               for value in (current, last)):
            continue
        boundary_times[i] = float(crossing.ts)
    relative = np.array([t-lap['start'] if t is not None else np.nan for t in boundary_times])
    distances = distance_at_times(data, lap, relative)
    ranges = []
    for i in range(3):
        start, end = relative[i:i+2]
        left, right = distances[i:i+2]
        ranges.append(SectorRange(i+1, (float(start), float(end)), (float(left), float(right)))
                      if np.isfinite([start, end, left, right]).all() and end > start and right > left
                      else None)
    return tuple(ranges)


def _state(data, name, timestamp):
    events = data['events'].get(name)
    if events is None or events.empty:
        return None
    rows = events.loc[events.ts <= timestamp + 1e-6].sort_values('ts')
    if rows.empty:
        return None
    value = float(rows.iloc[-1]['value'])
    return value if isfinite(value) and value > 0 else None


def _current_split(data, name, lap):
    """Only accept an update inside this lap; never reuse a stale current split."""
    events = data['events'].get(name)
    if events is None:
        return None
    rows = events.loc[(events.ts > lap['start']) & (events.ts < lap['end'])]
    return _state(data, name, float(rows.ts.max())) if not rows.empty else None


def analyze_session(data, laps=None):
    """Return official split-derived timings, availability and diagnostics.

    Last splits belong to the lap ending at that boundary, and carry forward
    when unchanged. Current splits are useful for the final partial lap.
    Zero last splits explicitly suppress stale current values.
    """
    results = []
    for lap in get_laps(data) if laps is None else laps:
        total = _state(data, 'Lap Time', lap['end']) if lap['complete'] else None
        issues = []
        out_lap = lap['out_lap'] or _state(data, 'In Pits', lap['start']) == 1
        if out_lap:
            status = 'Out lap / initial partial'
        elif not lap['complete']:
            status = 'Incomplete'
        elif total is None:
            status = 'Invalid / untimed'
        elif abs(total - (lap['end'] - lap['start'])) > TIMING_TOLERANCE:
            status = 'Timing mismatch'
            issues.append('Recorded lap time differs from observed lap duration by more than 0.050 s')
        else:
            status = 'Valid'
        valid = status == 'Valid'
        splits = []
        for i in (1, 2):
            name = f'Last Sector{i}'
            if lap['complete'] and name in data['events']:
                split = _state(data, name, lap['end'])
            else:
                split = _current_split(data, f'Current Sector{i}', lap)
            splits.append(split)
            current = _current_split(data, f'Current Sector{i}', lap)
            if lap['complete'] and current is not None and split is not None and abs(current-split) > EQUALITY_TOLERANCE:
                issues.append(f'Current and Last Sector{i} disagree')
        s1, cumulative = splits
        if cumulative is not None and total is not None and cumulative >= total:
            cumulative = None
            issues.append('Cumulative Sector2 is not less than the lap time')
        s2 = cumulative - s1 if cumulative is not None and s1 is not None and cumulative > s1 else None
        s3 = total - cumulative if total is not None and cumulative is not None and total > cumulative else None
        if s1 is not None and total is not None and s1 >= total:
            s1 = None
            issues.append('Sector1 is not less than the lap time')
        if cumulative is not None and (s2 is None or (total is not None and s3 is None)):
            issues.append('Non-monotonic cumulative sector timings')
        if out_lap:
            # Its timing origin may precede the recording or include a formation lap.
            s1 = s2 = s3 = None
        sectors = (s1, s2, s3)
        if all(s is not None for s in sectors) and total is not None:
            if abs(sum(sectors)-total) > EQUALITY_TOLERANCE:
                issues.append('Sector sum differs from recorded lap time')
        results.append(LapTiming(lap['number'], sectors, total, valid, status, tuple(issues)))
    candidates = [lap for lap in results if lap.valid]
    reference = min(candidates, key=lambda lap: lap.total) if candidates else None
    best = tuple(min((lap.sectors[i] for lap in candidates if lap.sectors[i] is not None), default=None) for i in range(3))
    theoretical = sum(best) if all(s is not None for s in best) else None
    return SessionOverview(tuple(results), reference, best, theoretical, len(candidates))


def sector_color(value, reference, best, valid):
    """Semantic color shared by absolute and difference displays."""
    if value is None:
        return 'grey'
    if valid and best is not None and abs(value-best) < EQUALITY_TOLERANCE:
        return 'purple'
    if reference is None or abs(value-reference) < EQUALITY_TOLERANCE:
        return 'grey'
    return 'green' if value < reference else 'red'


def timing_differences(lap, reference):
    """Return individual sector differences and a valid completed-lap difference."""
    if reference is None:
        return (None, None, None), None
    sectors = tuple(value-ref if value is not None and ref is not None else None
                    for value, ref in zip(lap.sectors, reference.sectors))
    total = lap.total-reference.total if lap.valid else None
    return sectors, total
