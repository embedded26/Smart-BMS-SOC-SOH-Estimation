# Changelog

The format follows [Keep a Changelog](https://keepachangelog.com/).

## [Unreleased]

### Fixed
- The band stays honest when current readings are lost. Such samples were dropped together with
  their time, so after a silent sensor the state of charge was wrong and the band did not show it.
- A sample with an unusable temperature still counts its charge. It was dropped as well.
- The scripts run in a clone on Windows. Git changed their line endings.

### Added
- `missing_current_c` in `sbms_config_t`: the current to allow for while its reading is unusable.
  Code that fills the struct by hand has to set it. `sbms_default_config()` sets 1 C.

### Changed
- `SBMS_REJECTED` for an unusable current now means that the time was counted and the band was
  widened. An unusable temperature gives `SBMS_COASTED`.

### Security
- The [OpenSSF Scorecard](https://scorecard.dev) rates the protection of this repository every week, and the README shows the result.
- The Python packages of the tests are locked with their hashes. `requirements.in` names the versions.
- Release files come with their signed build record. `gh attestation verify FILE --bundle Smart-BMS-SOC-SOH-Estimation.intoto.jsonl --repo embedded26/Smart-BMS-SOC-SOH-Estimation` checks a file without asking GitHub for the record.

## [3.0.0] - 2026-12-30

### Added
- State-of-charge and capacity estimator in C99 that carries sensor and model errors in its covariance and reports the
  uncertainty by cause.
- Error band calibrated on whole trips, and an optional audit that checks the band after every full charge.
- Benchmark on public data from three cells, against two Kalman filters and coulomb counting. One command repeats it.
- Test coverage in CI, which fails below 95 % of the lines in `core/src`.
- Tests on the host with sanitizers, a check against an independent filter, and a replay on an emulated Cortex-M4
  and on an emulated STM32F446RE.
- A release workflow that builds and signs everything for a version and leaves a draft, which a person reads and publishes. It can be rehearsed.
- CodeQL and a check of new dependencies on every pull request.
- Issue forms, also for results on real hardware, and release notes in `docs/releases/`.

### Fixed
- The audit no longer takes the 0 V of a loose sense wire for an empty cell, which gave a wrong capacity.
- A pack that is not fully charged for 49 days or more gets `SBMS_AUDIT_TOO_LONG`. The time used to wrap, which made
  the sensor offset look several times larger.
- `sbms_get()` after a refused start reports a band of 0 to 1. It used to leave the caller's struct as it was.
- `sbms_init()`, `sbms_init_from_rest()` and `sbms_audit_init()` accept the instance's own configuration for a restart.
  They used to clear it first.
