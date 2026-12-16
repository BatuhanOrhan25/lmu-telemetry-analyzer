# Session Overview timing validation (v0.3.0 development)

The implementation uses existing extraction and `get_laps()` boundaries. Session
calculations live in `src/session_analysis.py`; `src/session_overview.py` presents
its results. Existing plotting and lap-processing algorithms remain unchanged.
No network access or new dependencies are required.

## Recording evidence

Inspected all 13 local DuckDB recordings (Spa, Imola and Le Mans). `eventsList`
labels Current Sector1/2, Last Sector1/2 and Lap Time in **seconds**. Event `ts`
is session time, not time relative to an individual lap. These are sparse state
updates: repeated values can be omitted, including a repeated zero Lap Time.

- `Lap` changes at the start/finish boundary; its value identifies the lap being
  started. The first stored row establishes the initial state.
- `Current Sector` follows **1 → 2 → 0 → 1**. A change to 2 marks the end of
  sector 1; a change to 0 marks the end of sector 2; 1 starts the next lap.
- `Current Sector1` gives elapsed time from the lap start to the first split.
  `Current Sector2` gives elapsed time from the lap start to the second split:
  it is **cumulative**, not an individual second-sector duration. Current split
  values can remain from an earlier lap, so only updates within the current lap
  are accepted when displaying partial laps.
- `Last Sector1/2` at the next lap boundary describe the lap just finished.
  Unchanged state is carried forward; an explicit zero is unavailable and must
  not be replaced by a stale current split.
- `Lap Time` at the next boundary describes the completed lap. Zero is untimed
  or invalid; a repeated zero can produce no update at the next boundary.
- `Current LapTime` is not a continuously advancing stopwatch in these files
  (e.g. Imola contains completed-lap values). It is not used for this analysis.

For example, Spa race lap 1 has Last Sector1 = 37.986114502,
Last Sector2 = 99.868713379 and Lap Time = 138.505737305 s. Its individual
sectors are 37.986114502, 61.882598877 and 38.637023926 s.

## Calculations and limits

Individual timings are S1 = Last Sector1, S2 = Last Sector2 − Last Sector1,
S3 = Lap Time − Last Sector2. There are no equal-distance divisions or estimates
from sampled vehicle position. The final partial lap can display official current
splits; its total and sector 3 remain unavailable.

All three available sectors sum to the recorded lap time within 0.0005 s.
**This sum check is algebraic**, since sector 3 is derived from the total; no
independent official Sector3 stream exists. Independent verification compares
current cumulative splits with their actual sector-crossing timestamps and checks
that current and last split values agree where both exist. All available current
split updates on non-initial laps coincide with the expected sector transition
and agree with elapsed boundary time within 0.050 s. The largest completed valid
lap-time versus boundary-duration residual is **0.017300 s**, consistent with
approximately 20 ms event sampling. The implementation allows 0.050 s for this
boundary check and uses 0.0005 s for display equality and split comparisons.

These recordings contain **no explicit lap-validity event**. A valid overview lap
means a completed non-initial lap starting outside the pits with a finite positive recorded lap time that
agrees with its observed boundary duration. This cannot certify every simulator
track-limit decision. Sector flag events are not interpreted as validity flags.
The initial lap is conservatively treated as an out lap / initial partial lap,
as are subsequent laps starting in the pits. This applies even if a race recording contains formation time and a later timed start before
its first Lap change. No initial-lap sectors enter session best calculations.
The existing sidebar's lap selection and comparison behavior is preserved; the
overview always chooses its own fastest valid reference independently.

Session best sectors use available positive sectors from valid completed laps.
The theoretical best is unavailable unless all three sector minima exist.
Completed valid laps with missing splits still count and can be the reference;
differences against an unavailable reference split are unavailable.

## Results and discrepancies

- **33 completed valid laps** across all recordings, **32 with complete sectors**.
- Spa qualifying (`12_48_43Z`), lap 2: positive recorded lap time
  **134.214752197 s**, Last Sector1 **36.980316162 s**, but Last Sector2
  explicitly becomes zero and no Current Sector2 is recorded for that lap.
  Sectors 2 and 3 remain unavailable; no timestamp-derived replacement is used.
- Imola (`17_54_34Z`), laps **8, 9 and 12**: zero Lap Time state. Lap 9 has no
  new Lap Time event because it remains zero. These laps are excluded from
  session best/reference calculations. Available official sectors can still be
  displayed without receiving session-best status.
- Race initial laps have different observed and official timing origins (formation
  time / initial partial capture). They are excluded as described above.
- No conflicting positive Current/Last splits or non-monotonic positive cumulative
  splits were found on the tested laps.

Automated tests cover sparse repeated times, explicit zero state, stale partial
splits, missing sectors, mismatched duration, unavailable reference, colors,
sector display toggle, and all local recordings. Qt regression tests exercise the
new tab ordering and existing Driving, Powertrain, G-G navigation and exports.
Linux Qt tests run offscreen. Native Windows execution was not performed here;
the implementation uses the existing cross-platform Python/PySide6 stack.
