# Design: a battery estimator that knows how wrong it can be

Written before the code. Where measurement later contradicted this page, the
change is recorded under [Revisions](#revisions) instead of being edited away.

## Problem

A battery-management system reports state of charge (SOC) as one number. The
firmware that consumes it (cut-off, power limits, "minutes left") needs to know
how far off that number can be. An extended Kalman filter (EKF) does carry a
variance, but in practice it is far too small, for a structural reason:

* the filter assumes voltage-model error is **white noise**, so every sample
  counts as fresh evidence and the variance falls roughly as 1/n;
* the real error is mostly **systematic**. It comes from an OCV curve that is
  a few millivolts off at this SOC, a current sensor with an offset, a capacity
  that has faded. A cell resting for an hour gives 3600 samples of the *same*
  error, not 3600 independent ones.

## Requirements

| # | Requirement | How it is checked |
|---|---|---|
| R1 | SOC estimate with an interval whose coverage is measured on trips never used for fitting | benchmark, held-out trips |
| R2 | The interval says *why* it is wide: a variance budget by cause that sums exactly to the total | unit test on the identity |
| R3 | Capacity (SOH) is estimated with its own uncertainty | benchmark, wrong capacity prior |
| R4 | C99, single precision, no heap, no global state, bounded time per step | static checks, Cortex-M build |
| R5 | One implementation. The benchmark drives the same C code that ships | Python calls the C library |
| R6 | Anyone can repeat the numbers from pinned public data | one command, checksums |

## Prior work, and what is different here

* Model-based SOC filters on small microcontrollers are well covered, for
  example an adaptive EKF on an STM32 ([arXiv:2504.05936](https://arxiv.org/abs/2504.05936)).
  Open-source C implementations of coulomb counting plus EKF also exist.
* Mendoza et al. ([J. Energy Storage 11, 2017](https://pure.psu.edu/en/publications/on-the-relative-contributions-of-bias-and-noise-to-lithium-ion-ba/))
  showed experimentally that SOC error is dominated by bias rather than noise.
  That is the premise of this design.
* Field estimation with SOC and SOH bands from Gaussian processes exists for
  offline use ([arXiv:2609.04487](https://arxiv.org/abs/2609.04487)).
* Conformal prediction has been applied to forecasting SOH
  ([arXiv:2610.41696](https://arxiv.org/abs/2610.41696)).

None of the building blocks below is new. The Schmidt ("consider") filter dates
from the 1960s and split conformal prediction is standard. What a short search
did not turn up is this combination: a consider filter whose covariance is
**stored by cause**, a voltage-model error that is **correlated in SOC instead of
time**, and a calibration step that covers **whole trips** rather than single
samples, in code small enough for a microcontroller. The search was a few hours,
not a systematic review, so treat this as "not found", not "first".

## Estimator

Current is positive when charging. State `x = [z, v1, v2, rho, kappa]`:

* `z` SOC, `v1`/`v2` polarisation voltages of two RC branches
* `rho` log of a common resistance multiplier (tracks ageing and self-heating)
* `kappa = Q_nominal / Q`, inverse relative capacity. SOC is linear in it.

```
z'  = z + kappa * I * dt / Q_nominal
v1' = a1*v1 + (1-a1) * exp(rho) * R1(z,T) * g(I),   g(I) = I0(T) * asinh(I / I0(T))
v2' = a2*v2 + (1-a2) * exp(rho) * R2(z,T) * I
V   = OCV(z,T) + exp(rho)*R0(z,T)*I + v1 + v2 + b + noise
```

`g` is the inverse Butler-Volmer shape. It matters below 0 °C, where resistance
falls visibly as current rises.

### Errors that are considered, not estimated

`b` (voltage-model error), current-sensor offset and current-sensor gain cannot
be separated reliably from SOC and capacity using terminal voltage alone. The
filter does not pretend otherwise. They get no state estimate, but their effect
on every state is carried in the covariance and in the gain.

`b = sigma_b(z,T) * beta`, where `beta` has unit variance and decorrelates with
**charge moved**, not with time: `phi = exp(-|dz| / L)`. The error of an OCV
table is a function of SOC, so resting gives no new information about it. This
one choice is what stops the interval collapsing.

### Covariance stored by cause

With one shared gain `K`, the error is a linear sum of independent causes, so
the covariance is a sum of separately propagated parts:

| Cause | Storage | Why |
|---|---|---|
| initial SOC, capacity prior, current offset, current gain | one 5-vector each | one random constant each, so rank 1 |
| voltage model | 5x5 plus a 5-vector cross term | correlated process |
| sensor and process noise | 5x5 | white |

The sum is exact by construction. It costs one more 5x5 update than a plain EKF.

## Calibration

The filter's sigma is still a modelling claim. Split conformal calibration turns
it into a measured one. The score of a calibration trip is

`s = max over the trip of |z_est - z_ref| / sigma_z`

and the reported interval is `z_est +/- q * sigma_z`, with `q` the
`ceil((n+1)(1-alpha))`-th smallest score. Using the maximum makes a **trip** the
unit, so the strong correlation between samples of one trip does no harm, and
the statement is the one a user cares about: "for 90 % of trips the true SOC
never leaves the band".

The guarantee needs calibration and future trips to be exchangeable. A new cell
type, or an aged cell, is not. The benchmark therefore also reports coverage
where that assumption is broken.

## Self-correcting band

Written after the first results (coverage 86 % on the LG test trips, 74 % on the
Panasonic cell) and before the third cell was scored.

The calibration above assumes the next trip resembles the calibration trips. A new
cell breaks that, and nothing inside a trip can reveal it. A full charge can:

1. Between two full charges the net charge is zero. What the counter shows instead
   is sensor offset times time.
2. A ten-minute rest near empty gives the SOC from the OCV curve, where the curve is
   steep. With the charge used, that gives the capacity.
3. With both known, the SOC during the trip follows in hindsight, and the trip's
   largest error in sigmas `s` can be computed from a log of 32 points.

The band then follows the quantile of `s` online:

`log q <- max(log q0, log q + step * (miss - 0.10))`, with `miss = 1` if `s > q`.

This is the adaptive conformal rule of
[Gibbs and Candès](https://arxiv.org/abs/2106.00170) applied to the quantile itself,
as in later work on [online conformal
prediction](https://arxiv.org/abs/2402.01139). The rule is not new. The part designed here is
the audit that feeds it.

Choices, all made on LG mixed cycles 3 to 8, with six cell models: the right one, and
five made wrong on purpose (resistance +40 % and -30 %, temperature off by 10 °C both
ways, OCV bent by 30 mV):

| Choice | Reason |
|---|---|
| A single full charge is not used as the reference | With 5 % capacity error and a 30 mA offset the hindsight SOC is off by 4 %, as much as the estimate |
| Rests below about 0 °C are ignored | After ten minutes the capacity is within 2.2 % above 0 °C, but 4 % off at -10 °C and 14 % at -20 °C. The last good capacity is kept |
| A rest voltage more than 0.1 V off the OCV curve is ignored | A loose sense wire reads 0 V, which would pass for an empty cell and give a wrong capacity |
| No verdict after 49 days or more | The millisecond counter ends there |
| The audit's own error is subtracted in quadrature | Otherwise a good cell would widen its band for no reason. The amount comes from the calibration trips |
| The band never goes below the fleet's `q0` | Without this floor, warm trips narrowed the band and the cold trips after them were missed |
| Step 0.2 | Larger steps repaired wrong models faster but cost width on the right one |

Learning the offset and capacity for the *estimate* was tried too and dropped: it changed
the field error from 3.16 to 3.05 %, because the error is mostly voltage model and start.

What to expect: more coverage on a wrong model, paid for with width, and nothing on
the first trips. If the OCV table itself is wrong, the audit inherits the error.

**Test, fixed before running it.** Samsung INR21700-30T, 60 trips (everything except
mixed cycles 1 and 2, which fit the cell model), in recorded order from 40 to -20 °C,
20 simulated products with their own constant sensor errors, LG calibration. Reported:
fixed band, self-correcting band, and a fixed band made equally wide, since simply
being wider also raises coverage. Before this point only the recordings' quality,
capacities and cell-model fit had been looked at. The LG and Panasonic trips are
shown as well, but they had been seen.

## Data and split

| Role | Tests used |
|---|---|
| Fit the cell model | HPPC, C/20, mixed cycles 1 and 2 |
| Set `sigma_b` | mixed cycles 1 and 2, cross-fitted |
| Choose filter settings | mixed cycles 3 and 4 (see revision 5) |
| Calibrate `q` | mixed cycles 5 to 8 |
| Report | UDDS, HWFET, LA92, US06. Run only after the rest is frozen |

Primary cell: LG 18650HG2 (3 Ah, a common power-tool cell), -20 to 40 °C,
[10.17632/cp3473x7xv.3](https://doi.org/10.17632/cp3473x7xv.3), CC BY 4.0.
Second cell: Panasonic 18650PF,
[10.17632/wykht8y7tg.1](https://doi.org/10.17632/wykht8y7tg.1), CC BY 4.0.
Third cell: Samsung INR21700-30T,
[10.17632/9xyvy2njj3.2](https://doi.org/10.17632/9xyvy2njj3.2), CC BY 4.0.
None is committed here. A script fetches pinned copies.

**Reference SOC** is `1 + Ah/Q`, with `Q` the C/20 discharge capacity measured in
the same temperature campaign. The LG cell loses about 10 % of C/20 capacity
across the campaigns (2.78 to 2.49 Ah), so using one fixed `Q`, as is common,
would put an error of several percent into the reference itself.

## Not in scope

Balancing, protection and cell-monitor drivers. Safety cut-offs must stay in
hardware and never depend on this estimate.

## Revisions

The first five were made on the fitting and tuning trips, before the test trips were
scored.

1. **Fast model error added.** With only an SOC-correlated voltage error, short
   mismatches under load were read as evidence about capacity, and capacity ran
   away. Per-sample noise now grows with load (`load_error`).
2. **Unknown polarisation at switch-on.** Starting mid-use with zero polarisation
   made the field error several times larger. `prior_current_a` tells the filter
   whether the cell was resting.
3. **A way back from a bad start.** If the smoothed surprise stays above 9 (three
   sigma), the SOC variance is reopened. It never fired on the reported trips and
   is there for gross faults.
4. **Temperature scaling inside a campaign.** Self-heating of 5 °C matters at
   -20 °C, so resistances are fitted with an Arrhenius factor and exported on a
   5 °C grid.
5. **A separate tuning set.** Tuning on the fitting trips favoured an EKF with
   inflated noise. Tuning on trips the cell model had not seen reversed that. The
   baseline EKF is tuned the same way on the same trips.

Made after the Samsung trips were scored:

6. **Damaged recordings are left out.** Two files at 40 °C have rows that run backwards in
   time and one has a gap in the driving. No setting was changed.
7. **The self-correcting band missed its goal** (76 % against 90 %), and simple widening
   did better at equal width. It stays as an optional module, because it can report that
   a calibration does not fit. See [results](results.md#self-correcting-band).
8. **Bad voltage samples.** The way back in revision 3 could be triggered by a single
   sample: two readings of 1.0 V moved a rested cell from 57 % to 0 %. A sample beyond 5 sigma
   is now ignored and counts for at most 25 in the average, so about 30 in a row are needed.
   A voltage that no state of charge can explain is always ignored. The baseline EKFs run
   without this gate, as before. No figure in the tables changed.
9. **Limits of the cell model.** The voltage error is widened more than 5 °C outside the
   temperature table, and voltage is not used more than 15 °C outside. The widening is a
   rule of thumb. No data exists there to check it.
10. **Lost current readings.** A sample without a usable current used to be dropped, time and
   all. After 20 minutes of a silent sensor at C/2 the band was still 6 % wide, 15 % away from
   the truth, and did not come back within 20 more minutes of good readings. The time is now
   counted, and the band grows by the charge a current of `missing_current_c` could have moved
   (1 C by default, one sigma). The filter treats it as a sensor offset of unknown size, so all
   gaps add up as if they had the same sign. That is too wide for many short gaps and never too
   narrow for a long one. A sample without a usable temperature is counted at the last known
   temperature, and its voltage is not used. No recording has such gaps, so no figure in the
   tables changed.
