"""Write the fitted model as a C header and the results as Markdown."""

from __future__ import annotations

from pathlib import Path

import numpy as np

from .core import CellModel


def _array(name: str, values: np.ndarray, dims: str) -> str:
    text = [f"{v:.6g}" for v in np.ravel(values)]
    text = [(t if any(c in t for c in ".e") else t + ".0") + "f" for t in text]
    rows = [", ".join(text[k : k + 8]) for k in range(0, len(text), 8)]
    body = ",\n    ".join(rows)
    return f"static const float {name}[{dims}] = {{\n    {body}}};\n"


def write_header(model: CellModel, bands: dict, path: Path) -> None:
    guard = path.name.upper().replace(".", "_")
    prefix = path.stem
    nt, nz = model.ocv_v.shape
    npar = model.r0_ohm.shape[1]
    parts = [
        f"/* Written by `make benchmark`. Do not edit. */\n#ifndef {guard}\n"
        f'#define {guard}\n\n#include "sbms.h"\n',
        f"#define {prefix.upper()}_SOC_BAND {bands['soc']:.3f}f",
        f"#define {prefix.upper()}_CAPACITY_BAND {bands['capacity']:.3f}f\n",
    ]
    for name in CellModel.ARRAYS:
        values = getattr(model, name)
        dims = {1: f"{nt}", 2: f"{nt} * {nz if name == 'ocv_v' else npar}"}
        parts.append(_array(f"{prefix}_{name}", values, dims[values.ndim]))
    names = ", ".join(f"{prefix}_{n}" for n in CellModel.ARRAYS)
    parts.append(
        f"static const sbms_model_t {prefix}_model = {{\n"
        f"    {model.q_nominal_ah:.3f}f, {nt}, {nz}, {npar},\n    {names}}};\n"
    )
    parts.append("#endif\n")
    path.write_text("\n".join(parts))


LABELS = {
    "sbms": "This estimator",
    "ekf_tuned": "EKF, noise tuned by search",
    "ekf_textbook": "EKF, textbook noise",
    "coulomb": "Coulomb counting",
}


def write_tables(report: dict, path: Path) -> None:
    lines = []
    for set_name in ("lg_test", "panasonic_transfer"):
        for scenario, methods in report[set_name].items():
            first = next(iter(methods.values()))
            lines += [
                f"### {set_name}, {scenario} ({first['trips']} trips, "
                f"{first['runs']} runs)\n",
                "| Method | SOC RMSE | Trips fully inside +/-2 sigma | Calibrated "
                "band | Trips fully inside band | Capacity error before / after |",
                "|---|---|---|---|---|---|",
            ]
            for method, r in methods.items():
                cells = [LABELS[method], f"{r['soc_rmse_pct']:.2f} %"]
                if "band" in r:
                    low, high = r["trip_coverage_95ci_pct"]
                    cells += [
                        f"{r['two_sigma_trip_coverage_pct']:.0f} %",
                        f"±{r['half_width_pct']:.1f} %",
                        f"{r['trip_coverage_pct']:.0f} % ({low:.0f}–{high:.0f})",
                        f"{r['capacity_prior_rms_pct']:.1f} / "
                        f"{r['capacity_rms_pct']:.1f} %",
                    ]
                else:
                    cells += ["–", "–", "–", f"{r['capacity_prior_rms_pct']:.1f} / – %"]
                lines.append("| " + " | ".join(cells) + " |")
            lines.append("")
    path.write_text("\n".join(lines))
