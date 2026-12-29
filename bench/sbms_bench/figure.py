"""One test trip: the error, its calibrated band, and what the band is made of."""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from .core import CAUSES, CellModel, default_config
from .datasets import Trip
from .scenarios import FIELD, draw, run_filter

INK, MUTED, GRID, SURFACE = "#191919", "#666666", "#e6e6e6", "#ffffff"
SERIES = ("#257de0", "#f47230", "#00b894", "#f2a600")
STACK = (
    ("Voltage model", ("voltage model",)),
    ("Noise and fast mismatch", ("noise",)),
    ("Starting SOC", ("initial SOC",)),
    ("Capacity and current sensor", ("capacity", "current offset", "current gain")),
)


def draw_trip(model: CellModel, trip: Trip, band: float, path: Path) -> None:
    case = draw(trip, FIELD, seed=0)
    out = run_filter(model, default_config(), FIELD, case)
    minutes = np.arange(1, len(out) + 1) / 60
    error = 100 * (out["soc"] - case.soc)
    half = 100 * band * out["soc_sigma"]

    plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 10})
    fig, (top, low) = plt.subplots(
        2, 1, figsize=(8, 5.6), sharex=True, facecolor=SURFACE, layout="constrained"
    )
    top.fill_between(
        minutes, -half, half, color=SERIES[0], alpha=0.18, lw=0, label="Calibrated band"
    )
    top.plot(minutes, error, color=SERIES[0], lw=2, label="Actual error")
    top.axhline(0, color=MUTED, lw=0.8)
    limit = 1.15 * max(half[60:].max(), np.abs(error[60:]).max())
    top.set_ylim(-limit, limit)
    top.set_ylabel("SOC error, percentage points", color=MUTED)
    top.legend(frameon=False, loc="upper right", labelcolor=INK)
    top.set_title(
        f"{trip.cell}, {trip.name} at {np.median(trip.temp):.0f} °C, "
        f"starting SOC off by {abs(100 * (case.soc0 - case.soc[0])):.0f} %",
        loc="left",
        color=INK,
        fontsize=11,
    )

    parts = [
        100 * sum(out["share"][:, CAUSES.index(c)] for c in causes)
        for _, causes in STACK
    ]
    low.stackplot(
        minutes,
        parts,
        labels=[name for name, _ in STACK],
        colors=SERIES,
        edgecolor=SURFACE,
        lw=1,
    )
    low.set_ylim(0, 100)
    low.set_xlim(0, minutes[-1])
    low.set_ylabel("Share of SOC variance, %", color=MUTED)
    low.set_xlabel("Minutes since start", color=MUTED)
    low.set_title(
        "Why the band is as wide as it is", loc="left", color=INK, fontsize=11
    )
    fig.legend(
        *low.get_legend_handles_labels(),
        frameon=False,
        loc="outside lower center",
        ncols=4,
        labelcolor=INK,
        fontsize=9,
    )
    for ax in (top, low):
        ax.set_facecolor(SURFACE)
        ax.tick_params(colors=MUTED, length=0)
        ax.spines[["top", "right", "left"]].set_visible(False)
        ax.spines["bottom"].set_color(GRID)
    top.grid(axis="y", color=GRID, lw=0.8)
    top.set_axisbelow(True)
    fig.savefig(path, dpi=150)
    plt.close(fig)
