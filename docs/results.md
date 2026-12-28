# Results

Generated numbers are in `results/`. This page explains them. "Lab" uses the
recordings as they are and starts from a known full charge. "Field" starts at a
random point between 95 % and 50 % SOC with these random errors (one standard
deviation, cut at three): starting SOC 10 %, capacity 5 %, current offset 30 mA,
current gain 0.5 %, voltage offset 3 mV, plus sensor noise.

## Who saw which data

| Step | LG trips |
|---|---|
| Fit cell model and voltage-error table | Mixed 1, 2, plus HPPC and C/20 |
| Choose filter settings, for this filter and for the tuned EKF | Mixed 3, 4 |
| Calibrate the band (20 trips, field scenario) | Mixed 5 to 8 |
| Report | UDDS, HWFET, LA92, US06 (22 trips) |

The settings were committed before the test trips were scored, and were not
changed afterwards. The LG set has no usable Mixed 5 to 8 trips at 40 °C, no HWFET
at 25 °C and no LA92 at 10 °C, because those files are cut short or missing.

"Band" is the mean half-width. "Inside" counts a trip only if the true SOC never
leaves the band. The bracket is a 95 % bootstrap interval over trips.

## LG cell, lab (22 trips, 440 runs)

| Method | SOC RMSE | Trips fully inside +/-2 sigma | Calibrated band | Trips fully inside band | Capacity error before / after |
|---|---|---|---|---|---|
| This estimator | 0.97 % | 77 % | ±2.4 % | 91 % (81–98) | 5.1 / 1.4 % |
| EKF, noise tuned by search | 0.98 % | 62 % | ±3.4 % | 85 % (71–96) | 5.1 / 2.1 % |
| EKF, textbook noise | 1.19 % | 0 % | ±7.8 % | 100 % (100–100) | 5.1 / 4.2 % |
| Coulomb counting | 2.81 % | – | – | – | 5.1 / – % |

## LG cell, field (22 trips, 440 runs)

| Method | SOC RMSE | Trips fully inside +/-2 sigma | Calibrated band | Trips fully inside band | Capacity error before / after |
|---|---|---|---|---|---|
| This estimator | 2.76 % | 77 % | ±6.4 % | 86 % (76–93) | 5.2 / 3.8 % |
| EKF, noise tuned by search | 2.80 % | 55 % | ±8.8 % | 86 % (77–94) | 5.2 / 4.1 % |
| EKF, textbook noise | 4.74 % | 0 % | ±31.7 % | 89 % (85–93) | 5.2 / 14.2 % |
| Coulomb counting | 10.38 % | – | – | – | 5.2 / – % |

## Panasonic cell with the LG calibration, lab (22 trips, 440 runs)

| Method | SOC RMSE | Trips fully inside +/-2 sigma | Calibrated band | Trips fully inside band | Capacity error before / after |
|---|---|---|---|---|---|
| This estimator | 1.12 % | 66 % | ±2.1 % | 73 % (57–87) | 5.3 / 2.4 % |
| EKF, noise tuned by search | 0.84 % | 62 % | ±2.6 % | 85 % (68–97) | 5.3 / 1.9 % |
| EKF, textbook noise | 1.11 % | 0 % | ±13.2 % | 95 % (86–100) | 5.3 / 3.0 % |
| Coulomb counting | 2.52 % | – | – | – | 5.3 / – % |

## Panasonic cell with the LG calibration, field (22 trips, 440 runs)

| Method | SOC RMSE | Trips fully inside +/-2 sigma | Calibrated band | Trips fully inside band | Capacity error before / after |
|---|---|---|---|---|---|
| This estimator | 3.03 % | 68 % | ±5.7 % | 74 % (59–88) | 4.9 / 4.1 % |
| EKF, noise tuned by search | 2.86 % | 68 % | ±7.6 % | 90 % (80–97) | 4.9 / 5.1 % |
| EKF, textbook noise | 3.29 % | 1 % | ±56.8 % | 95 % (86–100) | 4.9 / 16.2 % |
| Coulomb counting | 9.92 % | – | – | – | 4.9 / – % |

## Reading the tables

* **Accuracy is a tie** between this filter and the tuned EKF. To get there the EKF
  needs a voltage noise of 0.25 V, over ten times the real error. This filter uses
  the measured voltage error directly.
* **The band is narrower at equal coverage on the LG cell**: 6.4 against 8.8 points
  in the field scenario.
* **Coverage is 86 % where the target is 90 %.** The bootstrap interval includes
  90 %, but the shortfall has a visible cause: 40 °C, where there were no
  calibration trips.
* **Capacity** starts 5 % off. One trip with good sensors brings it to 1.4 %. With
  field sensors one partial trip only reaches 3.8 %.

## By temperature, LG field scenario

| Campaign | Trips | SOC RMSE | Band | Inside |
|---|---|---|---|---|
| 25 °C | 3 | 1.3 % | ±2.6 % | 88 % |
| 40 °C | 4 | 0.8 % | ±2.1 % | 65 % |
| 10 °C | 3 | 1.8 % | ±4.4 % | 95 % |
| 0 °C | 4 | 2.4 % | ±5.9 % | 92 % |
| -10 °C | 4 | 3.3 % | ±8.6 % | 86 % |
| -20 °C | 4 | 4.5 % | ±13.3 % | 91 % |

## Second cell

The Panasonic test keeps every filter setting and the LG calibration, and refits
only the cell model. Coverage drops to about 74 %, while the tuned EKF with its
wider band keeps 85 to 90 % and is slightly more accurate. Some drop is expected: conformal
calibration promises coverage for trips like the calibration trips, and another
cell is not that.

Calibrating on the Panasonic trips themselves, leaving one out at a time:

| Scenario | Method | Band | Inside |
|---|---|---|---|
| lab | This estimator | ±3.8 % | 91 % (79–99) |
| lab | EKF, tuned | ±4.5 % | 91 % (80–100) |
| field | This estimator | ±10.1 % | 91 % (78–99) |
| field | EKF, tuned | ±8.5 % | 93 % (82–99) |

In the field scenario the tuned EKF ends up narrower on this cell. So the width
advantage is shown for one cell, not in general.

Two weaknesses of this second test: the cell has a single C/20 capacity
measurement for all three temperatures, so its reference SOC is less certain, and
its model fits poorly at 0 °C (96 mV held-out error, against 16 mV at 25 °C).

## Limits

* Reference SOC is `1 + Ah / Q`, with `Q` from a C/20 test in the same campaign. At
  -20 °C part of the drop in `Q` is slow kinetics rather than lost capacity.
* The cell model misses by 10 mV at 25 °C and 42 mV at -20 °C on held-out trips.
  Better cold behaviour needs a better cell model, not a better filter.
* 22 test trips are few. The coverage intervals above are wide for that reason.
* All trips come from two cells. Cell-to-cell spread has not been tested.
* Capacity is estimated within one trip. Tracking it over months, where the same
  model error repeats on every trip, is not solved here.
