"""Plot driver inputs from the data returned by data_extract."""

from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np

from data_extract import get_lap_bounds


def plot_inputs(data, output_path, lap_number=2):
    """Save driver inputs for a recorded lap using its event boundaries."""
    start, end = get_lap_bounds(data, lap_number)
    names = ["Brake Pos", "Throttle Pos", "Steering Pos"]
    colors = ["tab:red", "tab:green", "tab:blue"]
    figure, axes = plt.subplots(3, 1, figsize=(14, 8), sharex=True)
    for axis, name, color in zip(axes, names, colors):
        samples = data["channels"][name]
        info = data["channel_info"][name]
        frequency = info["frequency"]
        if frequency is None or frequency <= 0:
            raise ValueError(f"Invalid sampling frequency for {name}: {frequency}")
        # These tables have no timestamps. Use each channel's own sample rate.
        timestamps = data["recording_start"] + np.arange(len(samples)) / frequency
        mask = (timestamps >= start) & (timestamps < end)
        if not mask.any():
            raise ValueError(f"No {name} samples found for lap {lap_number}")
        axis.plot(timestamps[mask] - start, samples.loc[mask, "value"], color=color, linewidth=0.8)
        unit = info["unit"]
        axis.set_ylabel(f"{name}\n({unit})" if unit else name)
        axis.grid(True, alpha=0.3)
    axes[-1].set_xlabel("Time since lap start (s, inferred from sampling frequency)")
    axes[-1].set_xlim(0, end - start)
    metadata = data["metadata"]
    figure.suptitle(
        f"{metadata.get('TrackName', '')} — {metadata.get('SessionType', '')}\n"
        f"Lap {lap_number} — {end - start:.2f} s — Brake, throttle and steering"
    )
    figure.tight_layout()
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    figure.savefig(output_path, dpi=160)
    plt.close(figure)
    return output_path
