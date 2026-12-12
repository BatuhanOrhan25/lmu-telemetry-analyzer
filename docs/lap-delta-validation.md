# Lap delta validation

Implementation: `src/lap_delta.py`. GUI and rendering consume the result without
changing the original telemetry. The reference is the existing fastest completed
timed lap (out laps and nonpositive recorded durations are excluded).

Synthetic checks cover exact self comparison, zero at the measured lap-start
event, a 1 ms lap difference, a faster selected lap, 2 s and 10 s slower laps,
stationary dwell, reversals, recovery after resets, missing distance samples,
clock gaps, duplicate timestamps, incomplete coverage and unavailable reference.
A deliberately inconsistent recorded duration remains a reported discrepancy.

Recorded-session spot checks, with a 1 metre grid:

| Session | Selected lap | Last covered delta | Recorded difference | Discrepancy |
| --- | ---: | ---: | ---: | ---: |
| Spa qualifying, Nov 29 12:48:43Z | 2 | +0.0641 s | +0.0588 s | +0.0052 s |
| Spa qualifying, Nov 29 12:48:43Z | 1 | +3.9491 s | +3.9600 s | -0.0108 s |
| Spa race, Nov 29 12:58:50Z | 4 | +0.0491 s | +0.0546 s | -0.0055 s |
| Spa race, Nov 29 12:58:50Z | 6 | +10.8529 s | +10.8591 s | -0.0062 s |
| Imola practice, Dec 5 17:54:34Z | 5 | +26.9183 s | +26.9282 s | -0.0100 s |
| Le Mans practice, Dec 11 18:38:04Z | 2 | +6.4472 s | +6.4432 s | +0.0040 s |
| Le Mans race, Dec 11 17:14:43Z | 3 | +1.5488 s | +1.5499 s | -0.0011 s |

These endpoints precede S/F by approximately 0.027–0.092 s. Rounding of displayed
values can affect the last displayed digit in their differences. No finish
correction is applied. Self comparisons returned exactly zero across every
available grid position in all eight sessions with completed reference laps.
Final partial laps displayed their covered portion without extrapolation.

Imola lap 8 reports a zero recorded lap time despite a 102.18 s boundary duration.
The calculated endpoint delta is +0.6023 s; its reported discrepancy against the
zero recorded time is +102.1829 s. This source inconsistency is retained and
reported, rather than changing either the recorded time or computed delta.

GUI tests exercise delta visibility, cursor values in distance and time views,
shared limits, map navigation, zoom/pan/reset, lap selection and export. The
real-recording integration test opens all 13 bundled databases. Visual inspection
confirmed the dark theme, zero line, red positive fill and dashboard layout.
Validation runs on Ubuntu with Qt's offscreen backend. No Windows runtime was
available; the implementation adds only NumPy/Python code and uses the existing
cross-platform Qt/Matplotlib stack, with no new dependencies or network access.
