# Changelog

The format follows [Keep a Changelog](https://keepachangelog.com/).

## [Unreleased]

### Added
- State-of-charge and capacity estimator in C99 that carries sensor and model errors in its covariance and reports the
  uncertainty by cause.
- Error band calibrated on whole trips, and an optional audit that checks the band after every full charge.
- Benchmark on public data from three cells, against two Kalman filters and coulomb counting. One command repeats it.
- Test coverage in CI, which fails below 95 % of the lines in `core/src`.
- Tests on the host with sanitizers, a check against an independent filter, and a replay on an emulated Cortex-M4
  and on an emulated STM32F446RE.
