"""ctypes binding to the C library, so the benchmark measures the shipped code."""

from __future__ import annotations

import ctypes as ct
import json
import os
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
CAUSES = (
    "initial SOC",
    "capacity",
    "current offset",
    "current gain",
    "voltage model",
    "noise",
)
NX = 5
_F = ct.c_float
_FP = ct.POINTER(ct.c_float)


class _Model(ct.Structure):
    _fields_ = [
        ("q_nominal_ah", _F),
        ("n_temp", ct.c_int32),
        ("n_ocv", ct.c_int32),
        ("n_par", ct.c_int32),
        *[
            (name, _FP)
            for name in (
                "temp_c",
                "ocv_v",
                "r0_ohm",
                "r1_ohm",
                "r2_ohm",
                "sigma_v",
                "tau1_s",
                "tau2_s",
                "i0_a",
            )
        ],
    ]


class Config(ct.Structure):
    _fields_ = [
        (name, _F)
        for name in (
            "sigma_capacity",
            "sigma_current_offset",
            "sigma_current_gain",
            "sigma_voltage_offset",
            "sigma_voltage_noise",
            "sigma_rho",
            "walk_rho",
            "walk_kappa",
            "polarisation_error",
            "prior_current_a",
            "load_error",
            "model_error_length",
            "missing_current_c",
            "outlier_sigma",
            "soc_band",
            "capacity_band",
        )
    ]

    def replace(self, **changes: float) -> Config:
        new = Config.from_buffer_copy(self)
        for name, value in changes.items():
            if name not in dict(self._fields_):
                raise KeyError(name)
            setattr(new, name, value)
        return new


ESTIMATE = np.dtype(
    [
        ("soc", "f4"),
        ("soc_sigma", "f4"),
        ("soc_low", "f4"),
        ("soc_high", "f4"),
        ("capacity_ah", "f4"),
        ("capacity_low_ah", "f4"),
        ("capacity_high_ah", "f4"),
        ("capacity_sigma", "f4"),
        ("resistance_scale", "f4"),
        ("share", "f4", (len(CAUSES),)),
        ("dominant", "i4"),
        ("nis", "f4"),
        ("coasted", "u4"),
        ("reopened", "u4"),
    ]
)


class State(ct.Structure):
    """Mirror of sbms_t, for tests that inspect the covariance."""

    _fields_ = [
        ("x", _F * NX),
        ("z_carry", _F),
        ("s", (_F * NX) * 4),
        ("b_cov", (_F * NX) * NX),
        ("b_cross", _F * NX),
        ("n_cov", (_F * NX) * NX),
        ("nis", _F),
        ("coasted", ct.c_uint32),
        ("started", ct.c_uint32),
        ("reopened", ct.c_uint32),
        ("temp_c", _F),
        ("model", ct.POINTER(_Model)),
        ("cfg", Config),
    ]


AUDIT_POINTS = 32
AUDIT_RESULTS = (
    "inside",
    "outside",
    "no trip",
    "no capacity",
    "unbalanced",
    "too long",
)


class AuditConfig(ct.Structure):
    _fields_ = [
        (name, _F)
        for name in (
            "band",
            "score",
            "miss_rate",
            "step",
            "max_score",
            "min_rest_temp_c",
            "max_rest_soc",
            "max_offset_a",
        )
    ]


class _AuditPoint(ct.Structure):
    _fields_ = [("ah", _F), ("soc", _F), ("sigma", _F), ("ms", ct.c_uint32)]


class AuditState(ct.Structure):
    """Mirror of sbms_audit_t."""

    _fields_ = [
        ("cfg", AuditConfig),
        ("log_score", _F),
        ("capacity_ah", _F),
        ("current_offset_a", _F),
        ("last_score", _F),
        ("ah", _F),
        ("ah_carry", _F),
        ("ms", ct.c_uint32),
        ("rest_ah", _F),
        ("rest_soc", _F),
        ("rest_ms", ct.c_uint32),
        ("period_ms", ct.c_uint32),
        ("due_ms", ct.c_uint32),
        ("n", ct.c_int32),
        ("log", _AuditPoint * AUDIT_POINTS),
    ]


def _load() -> ct.CDLL:
    path = os.environ.get("SBMS_LIB", str(ROOT / "build" / "libsbms.so"))
    lib = ct.CDLL(path)
    lib.sbms_sizeof.restype = ct.c_size_t
    if lib.sbms_sizeof() != ct.sizeof(State):
        raise RuntimeError("sbms_t layout differs from the Python mirror")
    lib.sbms_init.argtypes = [
        ct.POINTER(State),
        ct.POINTER(_Model),
        ct.POINTER(Config),
        _F,
        _F,
        _F,
    ]
    lib.sbms_init_from_rest.argtypes = lib.sbms_init.argtypes
    lib.sbms_step.argtypes = [ct.POINTER(State), _F, _F, _F, _F]
    lib.sbms_batch.argtypes = [ct.POINTER(State), ct.c_int32, *[ct.c_void_p] * 5]
    lib.sbms_audit_sizeof.restype = ct.c_size_t
    if lib.sbms_audit_sizeof() != ct.sizeof(AuditState):
        raise RuntimeError("sbms_audit_t layout differs from the Python mirror")
    audit = ct.POINTER(AuditState)
    lib.sbms_audit_default_config.argtypes = [ct.POINTER(AuditConfig), _F, _F]
    lib.sbms_audit_init.argtypes = [audit, ct.POINTER(AuditConfig)]
    lib.sbms_audit_count.argtypes = [audit, _F, _F]
    lib.sbms_audit_batch.argtypes = [audit, ct.c_int32, *[ct.c_void_p] * 3]
    lib.sbms_audit_rest.argtypes = [audit, ct.POINTER(_Model), _F, _F]
    lib.sbms_audit_full.argtypes = [audit]
    lib.sbms_audit_band.argtypes = [audit]
    lib.sbms_audit_band.restype = _F
    return lib


_LIB = _load()


def default_config() -> Config:
    cfg = Config()
    _LIB.sbms_default_config(ct.byref(cfg))
    return cfg


@dataclass
class CellModel:
    """Cell parameters, kept as arrays and handed to C by pointer."""

    q_nominal_ah: float
    temp_c: np.ndarray
    ocv_v: np.ndarray
    r0_ohm: np.ndarray
    r1_ohm: np.ndarray
    r2_ohm: np.ndarray
    sigma_v: np.ndarray
    tau1_s: np.ndarray
    tau2_s: np.ndarray
    i0_a: np.ndarray
    _c: _Model = field(init=False, repr=False)

    ARRAYS = (
        "temp_c",
        "ocv_v",
        "r0_ohm",
        "r1_ohm",
        "r2_ohm",
        "sigma_v",
        "tau1_s",
        "tau2_s",
        "i0_a",
    )

    def __post_init__(self) -> None:
        c = _Model()
        for name in self.ARRAYS:
            arr = np.ascontiguousarray(getattr(self, name), dtype=np.float32)
            setattr(self, name, arr)
            setattr(c, name, arr.ctypes.data_as(_FP))
        c.q_nominal_ah = self.q_nominal_ah
        c.n_temp = len(self.temp_c)
        c.n_ocv = self.ocv_v.shape[1]
        c.n_par = self.r0_ohm.shape[1]
        self._c = c

    def __reduce__(self):  # the C pointers are rebuilt in the other process
        arrays = [getattr(self, name) for name in self.ARRAYS]
        return CellModel, (self.q_nominal_ah, *arrays)

    def save(self, path: Path) -> None:
        doc = {"q_nominal_ah": self.q_nominal_ah}
        for name in self.ARRAYS:
            doc[name] = np.round(getattr(self, name).astype(float), 6).tolist()
        path.write_text(json.dumps(doc, indent=1) + "\n")

    @classmethod
    def load(cls, path: Path) -> CellModel:
        doc = json.loads(path.read_text())
        return cls(**{k: np.array(v) if k in cls.ARRAYS else v for k, v in doc.items()})


class Estimator:
    def __init__(self, model: CellModel, cfg: Config) -> None:
        self.model = model
        self.cfg = cfg
        self.state = State()

    def _check(self, status: int) -> None:
        if status != 0:
            raise ValueError(f"estimator refused to start (status {status})")

    def init(self, soc: float, soc_sigma: float, capacity_ah: float = 0.0) -> None:
        self._check(
            _LIB.sbms_init(
                ct.byref(self.state),
                ct.byref(self.model._c),
                ct.byref(self.cfg),
                soc,
                soc_sigma,
                capacity_ah,
            )
        )

    def init_from_rest(
        self, voltage_v: float, temp_c: float, capacity_ah: float = 0.0
    ) -> None:
        self._check(
            _LIB.sbms_init_from_rest(
                ct.byref(self.state),
                ct.byref(self.model._c),
                ct.byref(self.cfg),
                voltage_v,
                temp_c,
                capacity_ah,
            )
        )

    def step(self, i: float, v: float, t: float, dt: float) -> int:
        return _LIB.sbms_step(ct.byref(self.state), i, v, t, dt)

    def run(
        self, i: np.ndarray, v: np.ndarray, t: np.ndarray, dt: np.ndarray
    ) -> np.ndarray:
        cols = [np.ascontiguousarray(a, dtype=np.float32) for a in (i, v, t, dt)]
        out = np.zeros(len(cols[0]), dtype=ESTIMATE)
        _LIB.sbms_batch(
            ct.byref(self.state),
            len(out),
            *[c.ctypes.data for c in cols],
            out.ctypes.data,
        )
        return out


class Audit:
    """The band that corrects itself at every full charge."""

    def __init__(self, band: float, score: float) -> None:
        cfg = AuditConfig()
        _LIB.sbms_audit_default_config(ct.byref(cfg), band, score)
        self.state = AuditState()
        if _LIB.sbms_audit_init(ct.byref(self.state), ct.byref(cfg)) != 0:
            raise ValueError("audit refused to start")

    def count(self, current_a: float, dt_s: float) -> None:
        _LIB.sbms_audit_count(ct.byref(self.state), current_a, dt_s)

    def trip(self, i: np.ndarray, dt: np.ndarray, estimate: np.ndarray) -> None:
        i, dt = (np.ascontiguousarray(a, dtype=np.float32) for a in (i, dt))
        _LIB.sbms_audit_batch(
            ct.byref(self.state),
            len(i),
            i.ctypes.data,
            dt.ctypes.data,
            estimate.ctypes.data,
        )

    def rest(self, model: CellModel, voltage_v: float, temp_c: float) -> None:
        _LIB.sbms_audit_rest(
            ct.byref(self.state), ct.byref(model._c), voltage_v, temp_c
        )

    def full(self) -> str:
        return AUDIT_RESULTS[_LIB.sbms_audit_full(ct.byref(self.state))]

    @property
    def band(self) -> float:
        return _LIB.sbms_audit_band(ct.byref(self.state))
