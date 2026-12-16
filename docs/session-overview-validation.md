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

## Lap consistency and progression

`calculate_consistency()` returns an immutable `LapConsistency` containing the
mean, median, **population** standard deviation (`ddof=0`), count and included lap
numbers. All values are calculated from original recorded seconds, before display
rounding. Default selection includes all valid completed timed laps. Checkboxes
can remove or restore eligible laps; ineligible laps have disabled checkboxes.
Reset restores the default, as does opening another recording. Statistics do not
modify the overview's fastest reference or theoretical best.

An empty selection returns unavailable statistics and count zero; a single lap
has its own time as mean/median and zero population standard deviation. No automatic
traffic/outlier filtering is performed. Excluded laps with a recorded time remain
visible as grey crosses; untimed laps cannot be plotted. The fastest valid lap
always retains a green ring, including when excluded from statistics. The mean
line is omitted for an empty selection.

Independent validation compares the standard-library calculations to NumPy
`mean`, `median` and `std(ddof=0)` for all 13 recordings, both default and manually
reduced selections (agreement to 10 decimal places in seconds). A separate hand
calculation for 60, 62, 64 s checks mean/median = 62 s and population deviation =
sqrt(8/3) s. Default examples, before display rounding:

| Recording | Included | Mean (s) | Median (s) | Population deviation (s) |
| --- | ---: | ---: | ---: | ---: |
| Spa race `12_58_50Z` | 9 | 137.359887017 | 135.918914795 | 3.256351509 |
| Imola practice `17_54_34Z` | 10 | 110.145605469 | 103.796142578 | 10.288033804 |
| Le Mans race `17_14_43Z` | 5 | 237.636254883 | 235.827209473 | 4.377497007 |

## Sector navigation

`sector_navigation_ranges()` returns up to three immutable `SectorRange` results
with lap-relative elapsed-time and distance limits. It requires an unambiguous
recorded Current Sector sequence starting in 1, crossing into 2 at the first
split, and into 0 at the second. Completed laps must also have a recorded return
to 1 at their end. Available official cumulative times must agree with crossing
timestamps within the existing 0.050 s tolerance. Missing official split times
are never substituted in the timing table; the separate recorded sector events
can nevertheless provide reliable navigation boundaries (e.g. Spa qualifying
lap 2). No equal-distance thirds or circuit-length estimates are used.

Crossing timestamps use the existing `distance_at_times()` interpolation. Missing
distance, gaps at a crossing, reversals, contradictory split times or ambiguous
sector sequences disable affected sectors. A missing first split therefore
disables sectors 1 and 2; a missing second split disables sectors 2 and 3. Initial
and pit-out laps are excluded from sector navigation because their timing origin
is uncertain. A partial lap may expose fully traversed sectors 1/2, never its
unfinished sector. Navigation also requires a valid completed reference lap.

Start/finish limits are clipped to the first/last supported native distance
samples inside the lap. These samples must lie within 1.5 native sample periods
of the recorded boundary; otherwise that endpoint is unavailable. This omits at
most a small sampling interval at the line, without extrapolating or importing a
reset distance from the next lap. Missing GPS keeps plot navigation available,
but naturally leaves the map highlight unavailable or fragmented. The map still
uses the existing fixed fastest-lap trajectory and distance coordinates.

Across the 13 recordings, **113 traversed sectors** have reliable navigation
ranges, including some on partial or untimed laps. Their limits were independently
checked against native distance samples and actual sector event timestamps.
Synthetic tests use deliberately unequal sectors and nonlinear distance, reject
missing/duplicate transitions and conflicting splits, and verify that a distance
gap disables navigation rather than being bridged. Qt double-click tests use Spa,
Imola and Le Mans recordings and check all three sectors, fastest-reference
selection even when unchecked, comparison re-enabling, distance mode, every
synchronized axis, map highlighting and full-lap/reset behavior. Original processed
throttle values remain unchanged through navigation.
