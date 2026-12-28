"""python -m sbms_bench {fetch,fit,tune,test,all}"""

from __future__ import annotations

import argparse
import json

import numpy as np

from . import datasets, evaluate, export, figure, life, tuning
from .core import ROOT, CellModel
from .identify import fit_cell

PARAMS = ROOT / "params"
RESULTS = ROOT / "results"

# The role of every LG drive trip, fixed before the test trips were looked at.
# On the Samsung cell FIT serves the cell model and every other trip is a test.
FIT = ("Mixed1", "Mixed2")
TUNE = ("Mixed3", "Mixed4")
CALIBRATE = ("Mixed5", "Mixed6", "Mixed7", "Mixed8")
TEST = datasets.STANDARD


def recorded_order(trips, groups):
    """By campaign, then in the order the laboratory used for the four cycles."""
    rank = {name: k for k, name in enumerate(TEST)}
    groups = list(groups)
    return sorted(trips, key=lambda t: (groups.index(t.group), rank.get(t.name, 9)))


def _groups(trips, group_names, fit_names, shared_c20=None):
    by = {(t.group, t.name): t for t in trips}
    kind = {(t.group, t.kind): t for t in trips}
    return [
        (
            [by[g, n] for n in fit_names],
            [kind[g, "hppc"]],
            shared_c20 or kind[g, "c20"],
        )
        for g in group_names
    ]


def fit() -> None:
    PARAMS.mkdir(exist_ok=True)
    report = {}
    lg = datasets.lg_trips()
    pan = datasets.panasonic_trips()
    sam = datasets.samsung_trips()
    c20 = next(t for t in pan if t.kind == "c20")
    for name, groups, q in (
        ("lg_hg2", _groups(lg, datasets.LG_GROUPS, FIT), 3.0),
        (
            "panasonic_18650pf",
            _groups(pan, datasets.PANASONIC_GROUPS, ("Cycle_1", "Cycle_2"), c20),
            2.9,
        ),
        ("samsung_30t", _groups(sam, datasets.SAMSUNG_GROUPS, FIT), 3.0),
    ):
        model, fits = fit_cell(groups, q)
        model.save(PARAMS / f"{name}.json")
        shape = fits[0].fit.shape
        report[name] = {
            "tau1_s": shape.tau1,
            "tau2_s": shape.tau2,
            "activation_k": shape.activation_k,
            "held_out_voltage_rmse_mv": {
                g[0][0].group: round(1000 * f.held_out_rmse_v, 2)
                for g, f in zip(groups, fits, strict=True)
            },
        }
        print(name, json.dumps(report[name]))
    RESULTS.mkdir(exist_ok=True)
    (RESULTS / "fit.json").write_text(json.dumps(report, indent=1) + "\n")


def tune() -> None:
    """Not part of `all`: it repeats a choice and changes no setting."""
    trips = [t for t in datasets.lg_trips() if t.name in TUNE]
    report = tuning.search(CellModel.load(PARAMS / "lg_hg2.json"), trips)
    text = json.dumps(_rounded(report), indent=1)
    (RESULTS / "tuning.json").write_text(text + "\n")
    print(text)


def test() -> None:
    lg = datasets.lg_trips()
    pan = datasets.panasonic_trips()
    sam = datasets.samsung_trips()
    lg_model = CellModel.load(PARAMS / "lg_hg2.json")
    pan_model = CellModel.load(PARAMS / "panasonic_18650pf.json")
    sam_model = CellModel.load(PARAMS / "samsung_30t.json")
    calibration = [t for t in lg if t.name in CALIBRATE]
    sets = {
        "lg_test": (lg_model, [t for t in lg if t.kind == "standard"]),
        "panasonic_transfer": (pan_model, [t for t in pan if t.kind == "standard"]),
        "samsung_transfer": (
            sam_model,
            [t for t in sam if t.kind in ("standard", "mixed") and t.name not in FIT],
        ),
    }
    order = {
        "lg_test": datasets.LG_GROUPS,
        "panasonic_transfer": datasets.PANASONIC_GROUPS,
    }
    lives = {
        name: recorded_order(trips, order[name]) if name in order else trips
        for name, (_, trips) in sets.items()
    }
    report: dict = {"calibration_trips": len(calibration), "bands": {}}
    for method in evaluate.METHODS:
        band = capacity_band = None
        if method != "coulomb":
            cal = evaluate.run_all(lg_model, calibration, method, "field")
            band = evaluate.conformal_factor(evaluate.grid(cal, lambda r: r.score))
            capacity_band = evaluate.conformal_factor(
                evaluate.grid(cal, lambda r: r.capacity_score)
            )
            report["bands"][method] = {"soc": band, "capacity": capacity_band}
        if method in ("sbms", "ekf_tuned"):
            audit_score = life.audit_quantile(
                lg_model, recorded_order(calibration, datasets.LG_GROUPS), method
            )
            report["bands"][method]["audit"] = audit_score
            for set_name, trips in lives.items():
                model = sets[set_name][0]
                run = life.run_lives(model, trips, method, band, audit_score)
                report.setdefault("life", {}).setdefault(set_name, {})[method] = (
                    life.summarise_lives(run, trips, band)
                )
        for set_name, (model, trips) in sets.items():
            for scenario in evaluate.SCENARIOS:
                res = evaluate.run_all(model, trips, method, scenario)
                block = evaluate.summarise(res, band, capacity_band)
                if set_name != "lg_test" and band is not None:
                    block["recalibrated"] = evaluate.leave_one_out_coverage(res)
                block["by_group"] = {
                    g: {
                        k: v
                        for k, v in evaluate.summarise(
                            [r for r in res if r[0].group == g], band, capacity_band
                        ).items()
                        if k
                        in (
                            "trips",
                            "soc_rmse_pct",
                            "half_width_pct",
                            "trip_coverage_pct",
                        )
                    }
                    for g in dict.fromkeys(t.group for t in trips)
                }
                report.setdefault(set_name, {}).setdefault(scenario, {})[method] = block
    RESULTS.mkdir(exist_ok=True)
    text = json.dumps(_rounded(report), indent=1)
    (RESULTS / "benchmark.json").write_text(text + "\n")
    bands = report["bands"]["sbms"]
    export.write_header(lg_model, bands, PARAMS / "lg_hg2.h")
    # Fixed before drawing, so the picture is not a selected best case.
    shown = next(t for t in lg if t.label == "0degC/LA92")
    figure.draw_trip(lg_model, shown, bands["soc"], RESULTS / "example.png")
    export.write_tables(report, RESULTS / "tables.md")
    print((RESULTS / "tables.md").read_text())


def _rounded(x):
    if isinstance(x, dict):
        return {k: _rounded(v) for k, v in x.items()}
    if isinstance(x, list):
        return [_rounded(v) for v in x]
    return round(x, 3) if isinstance(x, float | np.floating) else x


def main() -> None:
    parser = argparse.ArgumentParser(prog="sbms_bench")
    parser.add_argument("command", choices=("fetch", "fit", "tune", "test", "all"))
    command = parser.parse_args().command
    if command in ("fetch", "all"):
        datasets.fetch()
    if command in ("fit", "all"):
        fit()
    if command == "tune":
        tune()
    if command in ("test", "all"):
        test()


if __name__ == "__main__":
    main()
