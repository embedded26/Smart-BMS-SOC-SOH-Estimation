# Smart BMS: state of charge with an honest error band

[![CI](https://github.com/embedded26/Smart-BMS-SOC-SOH-Estimation/actions/workflows/ci.yml/badge.svg)](https://github.com/embedded26/Smart-BMS-SOC-SOH-Estimation/actions/workflows/ci.yml)
[![OpenSSF Scorecard](https://api.scorecard.dev/projects/github.com/embedded26/Smart-BMS-SOC-SOH-Estimation/badge)](https://scorecard.dev/viewer/?uri=github.com/embedded26/Smart-BMS-SOC-SOH-Estimation)

Estimates the state of charge (SOC) and capacity of a lithium-ion cell, says how
far off each number can be, and says **why**. The core is C99 for
microcontrollers. The accuracy figures below come from public test data, and one
command repeats them.

```
 1200 s  true 0.7703  soc 0.7719 [0.7526, 0.7912]  cap 2.772 Ah  mostly noise
 4800 s  true 0.3363  soc 0.3378 [0.3187, 0.3569]  cap 2.597 Ah  mostly voltage model
```

![SOC error, its calibrated band, and the causes behind the band](results/example.png)

## Why another estimator

A Kalman filter reports a variance, but in a battery it is usually far too small.
The filter treats every voltage sample as fresh evidence, while the real error is
the same few millivolts of model error repeated thousands of times. On the test
trips below, the true SOC left the textbook filter's 2-sigma band on **every
trip**.

This estimator differs in three ways:

1. **Errors it cannot observe are carried, not guessed.** Current-sensor offset,
   sensor gain and voltage-model error stay in the covariance. The voltage-model
   error only changes when charge moves, so resting for an hour creates no false
   confidence.
2. **The variance is stored by cause.** The shares add up to the total, so
   firmware can report "wide because the capacity is uncertain".
3. **The band is calibrated on whole trips**, using split conformal prediction,
   and then checked on trips the design never saw.

The parts are established methods. [docs/design.md](docs/design.md) covers the
mathematics, the prior work and what a short literature search did not find.

## Measured results

LG 18650HG2 cell, 22 held-out drive cycles (UDDS, HWFET, LA92, US06) from -20 to
40 °C, 20 random draws each. "Field" adds what a product faces: it starts mid-trip
with the SOC wrong by 10 %, capacity wrong by 5 %, and a current sensor with 30 mA
offset and 0.5 % gain error (one standard deviation each).

| Field scenario | SOC RMSE | Calibrated band | Trips fully inside the band (target 90 %) |
|---|---|---|---|
| **This estimator** | 2.8 % | **±6.4 %** | 86 % |
| Kalman filter, noise tuned by search | 2.8 % | ±8.8 % | 86 % |
| Kalman filter, textbook noise | 4.7 % | ±31.7 % | 89 % |
| Coulomb counting | 10.4 % | none | – |

With laboratory-grade sensors and a known full charge, the error is 1.0 % and the
band ±2.4 %, with 91 % of trips inside.

**The calibration does not carry over to another cell.** The same settings and LG
calibration on two other cells, field scenario, trips fully inside the band:

| Cell | This estimator | Tuned Kalman filter |
|---|---|---|
| Panasonic 18650PF, 22 trips | 74 % | 90 % |
| Samsung 30T, 57 trips, untouched until the final run | **59 %** | 88 % |
| Samsung 30T, calibrated on its own trips | 91 %, ±6.2 % | 91 %, ±6.6 % |

So calibrate on your own cell. Without that, the tuned Kalman filter with its wider band
is the safer choice.

**What else to know**

- It is not more accurate than a well-tuned Kalman filter. The gain is a narrower band
  at the same coverage: 27 % on the LG cell and 7 % on the Samsung cell once each is
  calibrated. On the Panasonic cell it was wider (±10.1 % against ±8.5 %).
- An optional module, `sbms_audit`, lets a pack check its band after every full charge and
  widen it. On the Samsung cell that raised 57 % to 76 %, short of the 90 % target, and
  a fixed band of the same average width would have done better. Treat it as an alarm,
  not as a substitute for calibration.
- Cold is hard: at -20 °C the field band is ±13 %.
- Everything ran on recorded data. No real pack or microcontroller has been used.

All figures, including the ones that went the wrong way, are in
[docs/results.md](docs/results.md).

## Use it

```c
#include "sbms.h"
#include "lg_hg2.h"          /* fitted cell model, lives in flash */

static sbms_t cell;
sbms_config_t cfg;
sbms_estimate_t now;

sbms_default_config(&cfg);
cfg.soc_band = LG_HG2_SOC_BAND;
cfg.capacity_band = LG_HG2_CAPACITY_BAND;
cfg.sigma_current_offset = 0.030f;   /* from your sensor's datasheet */
sbms_init_from_rest(&cell, &lg_hg2_model, &cfg, rest_voltage, temp_c, 0.0f);

/* once per second, with averages over that second; charging is positive */
sbms_step(&cell, current_a, voltage_v, temp_c, 1.0f);
sbms_get(&cell, &now);       /* now.soc_low, now.soc_high, now.dominant ... */
```

**Where it is valid.** The LG table covers -18 to 39 °C. Up to 5 °C beyond, its end row is
used as it is. From there to 15 °C beyond (-33 to 54 °C) the band is widened, by rule of
thumb and not by measurement. Further out the voltage is ignored: `sbms_step` returns
`SBMS_COASTED`, and `sbms_init_from_rest` refuses with `SBMS_OUT_OF_MODEL`, as it does for
a rest voltage more than 0.1 V off the curve. Always check the status when starting.

Voltage outliers beyond 5 sigma are ignored too, until about 30 come in a row. Then the
band opens up. `coasted` counts the samples since the voltage was last used.

**Lost readings.** Keep calling `sbms_step` when a sensor is silent, with `NAN` in place of its
reading. Without a current the band grows by what may have flowed (`missing_current_c`, 1 C by
default) and closes again once readings return. After a pause of more than an hour, start again
from a rest.

| Cost on Cortex-M4F, `-Os` | |
|---|---|
| Code | 5.1 kB, plus the C maths library |
| Cell model in flash | 4.6 kB |
| RAM per cell | 412 bytes, no heap |
| Optional audit | 1.2 kB of code, 596 bytes of RAM per cell |
| Stack in `sbms_step` | 312 bytes, plus the maths library |
| Work per step | about 5,600 instructions, counted in QEMU |

The unit tests and a two-hour replay also pass on an emulated STM32F446RE
(`make board`), as the ELF files that a Nucleo-F446RE would run, and the replay
prints the same digits as on the host. The emulator runs the real instructions but
does not model how many cycles they take. Nothing here has run on a physical board
yet, and cycle time on real silicon has not been measured.

> [!WARNING]
> Do not use this estimate for safety. Over-voltage, under-voltage, over-current
> and temperature limits belong in dedicated protection hardware.

## Repeat the results

Needs a C compiler, Python 3.11 or later, and about 500 MB of disk space.

```sh
pip install -r requirements.txt
make test                 # unit tests and a check against an independent filter
make data benchmark       # fetch pinned data, fit, calibrate, test (about 5 minutes)
make tune                 # repeat the search behind the filter settings (1 minute)
make qemu                 # same tests and a replay on an emulated Cortex-M4
make board                # the same on an emulated STM32F446RE; downloads Renode into .renode
```

`make benchmark` rewrites `params/` and `results/`. On the same package versions
`git diff` should stay empty.

## Layout

```
core/       the estimator, the optional audit, and their unit tests
bench/      data loading, model fit, scenarios, calibration, scoring
params/     fitted cell models, as JSON and as a C header
firmware/   start-up code and replay for the emulated Cortex-M4 and STM32F446RE
results/    numbers and figure written by the benchmark
docs/       design and full results
```

## Data

The recordings are not part of this repository. They are used under CC BY 4.0:

- P. Kollmeyer, C. Vidal, M. Naguib, M. Skells. *LG 18650HG2 Li-ion Battery Data
  and Example Deep Neural Network xEV SOC Estimator Script*, v3.
  [doi:10.17632/cp3473x7xv.3](https://doi.org/10.17632/cp3473x7xv.3)
- P. Kollmeyer. *Panasonic 18650PF Li-ion Battery Data*, v1.
  [doi:10.17632/wykht8y7tg.1](https://doi.org/10.17632/wykht8y7tg.1)
- P. Kollmeyer, M. Skells. *Samsung INR21700 30T 3Ah Li-ion Battery Data*, v2.
  [doi:10.17632/9xyvy2njj3.2](https://doi.org/10.17632/9xyvy2njj3.2)

The fitted models in `params/` are derived from them. `make data` downloads from
public GitHub mirrors, pinned to a commit and verified by SHA-256.

## Not here yet

Cell balancing, protection logic, monitor-chip drivers, hardware files, and tests
on a real pack.

## Licence

[MIT](LICENSE) for the code. The recordings and the models fitted to them are covered by CC BY 4.0, see [Data](#data).

## Author

**Daksh Patel** · [LinkedIn](https://www.linkedin.com/in/daksh-patel-55b688180/)
