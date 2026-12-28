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

The settings came from a random search, 500 tries for this filter and 200 for the EKF, on
the same trips and objective, and were then rounded by hand. `make tune` repeats it with
fresh random draws and writes `results/tuning.json`. Of those tries one beats this filter's
committed settings, by 3 % on the combined error and width score, and none beats the
EKF's. The settings were left alone.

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
* **Coverage is 86 % where the target is 90 %.** The bootstrap interval is 76 to 93 %, so
  22 trips cannot tell the two apart. The lowest group is 40 °C, where there were no
  calibration trips.
* **Capacity** starts 5 % off. One trip with good sensors brings it to 1.4 %. With
  field sensors one partial trip only reaches 3.8 %.
* All of this holds for the LG cell. Read the third cell below before relying on it.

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
cell is not that. The third cell below shows the same, more strongly.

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

## Third cell: the untouched test

The Samsung INR21700-30T was scored once, after everything else was committed. The
LG calibration did **not** carry over.

Lab (57 trips, 1140 runs):

| Method | SOC RMSE | Trips fully inside +/-2 sigma | Calibrated band | Trips fully inside band | Capacity error before / after |
|---|---|---|---|---|---|
| This estimator | 1.62 % | 42 % | ±2.8 % | 59 % (47–70) | 4.9 / 2.5 % |
| EKF, noise tuned by search | 1.70 % | 49 % | ±4.0 % | 85 % (76–92) | 4.9 / 1.3 % |
| EKF, textbook noise | 1.92 % | 0 % | ±10.6 % | 91 % (82–97) | 4.9 / 3.2 % |
| Coulomb counting | 3.10 % | – | – | – | 4.9 / – % |

Field (57 trips, 1140 runs):

| Method | SOC RMSE | Trips fully inside +/-2 sigma | Calibrated band | Trips fully inside band | Capacity error before / after |
|---|---|---|---|---|---|
| This estimator | 2.53 % | 39 % | ±4.3 % | 59 % (50–68) | 4.9 / 4.2 % |
| EKF, noise tuned by search | 2.59 % | 52 % | ±6.1 % | 88 % (81–94) | 4.9 / 4.5 % |
| EKF, textbook noise | 3.03 % | 0 % | ±20.0 % | 88 % (81–94) | 4.9 / 11.8 % |
| Coulomb counting | 9.79 % | – | – | – | 4.9 / – % |

* **Only 59 % of trips stay inside this estimator's band.** The tuned EKF, with a band
  that is wider by half, keeps 85 to 88 %. Accuracy is again a tie.
* The misses are at 25 °C and below, worst at 0 and -10 °C (42 and 41 % inside). At
  40 °C 95 % are inside.
* A likely reason, not proven: these trips are much harder, with peaks near 12C against
  5C on the LG cell. The voltage-error table comes from two fitting trips, and this
  filter trusts it. The tuned EKF assumes a far larger error and is protected by that.

Calibrated on the Samsung trips themselves, leaving one out at a time, both work:

| Scenario | Method | Band | Inside |
|---|---|---|---|
| lab | This estimator | ±3.9 % | 91 % (84–97) |
| lab | EKF, tuned | ±4.7 % | 92 % (85–97) |
| field | This estimator | ±6.2 % | 91 % (85–96) |
| field | EKF, tuned | ±6.6 % | 91 % (85–96) |

**Changed after the first scoring.** Two 40 °C trips showed impossible errors. In both
files a block of rows runs backwards in time. A check for that and for missing driving
now removes mixed cycles 3, 4 and 5 at 40 °C. It does not remove any other test trip. With
all 60 trips the figures were 58 % for this estimator and 86 % for the tuned EKF
(field), so the conclusion is the same. Nothing else was changed.

## Self-correcting band

After every full charge the pack works out what the SOC had been, checks its own band
and moves it by one step ([design](design.md#self-correcting-band)). Trips run in recorded order for 20
simulated products, each with constant sensor errors.

Samsung (untouched before this run):

| Method | Part | Fixed band | Self-correcting band |
|---|---|---|---|
| This estimator | all | 57 % (47–66), ±4.3 % | 76 % (67–83), ±5.9 % |
| This estimator | first half | 67 % (54–78), ±2.9 % | 74 % (65–84), ±3.1 % |
| This estimator | second half | 48 % (35–61), ±5.6 % | 77 % (64–89), ±8.6 % |
| This estimator | fixed, but as wide as the self-correcting one | 89 % (82–94), ±5.9 % | |
| EKF, noise tuned by search | all | 88 % (81–94), ±6.1 % | 94 % (89–98), ±7.8 % |
| EKF, noise tuned by search | first half | 97 % (94–100), ±4.8 % | 98 % (95–100), ±4.9 % |
| EKF, noise tuned by search | second half | 79 % (66–90), ±7.3 % | 91 % (81–99), ±10.7 % |
| EKF, noise tuned by search | fixed, but as wide as the self-correcting one | 95 % (90–99), ±7.8 % | |

Panasonic (seen before):

| Method | Part | Fixed band | Self-correcting band |
|---|---|---|---|
| This estimator | all | 73 % (57–88), ±5.7 % | 78 % (62–90), ±6.2 % |
| This estimator | first half | 80 % (54–99), ±4.4 % | 81 % (54–100), ±4.7 % |
| This estimator | second half | 67 % (47–85), ±6.9 % | 75 % (57–89), ±7.8 % |
| This estimator | fixed, but as wide as the self-correcting one | 78 % (62–90), ±6.2 % | |
| EKF, noise tuned by search | all | 92 % (82–98), ±7.6 % | 95 % (86–100), ±9.7 % |
| EKF, noise tuned by search | first half | 90 % (71–100), ±6.3 % | 90 % (72–100), ±7.2 % |
| EKF, noise tuned by search | second half | 94 % (90–98), ±8.9 % | 100 % (99–100), ±12.1 % |
| EKF, noise tuned by search | fixed, but as wide as the self-correcting one | 95 % (85–100), ±9.7 % | |

LG test trips (seen before):

| Method | Part | Fixed band | Self-correcting band |
|---|---|---|---|
| This estimator | all | 86 % (77–94), ±6.4 % | 87 % (78–94), ±6.6 % |
| This estimator | first half | 83 % (64–96), ±3.0 % | 83 % (64–96), ±3.0 % |
| This estimator | second half | 90 % (85–95), ±9.8 % | 92 % (87–96), ±10.1 % |
| This estimator | fixed, but as wide as the self-correcting one | 87 % (78–94), ±6.6 % | |
| EKF, noise tuned by search | all | 85 % (75–93), ±8.8 % | 89 % (80–95), ±9.5 % |
| EKF, noise tuned by search | first half | 82 % (67–96), ±4.8 % | 88 % (76–98), ±5.1 % |
| EKF, noise tuned by search | second half | 87 % (74–96), ±12.8 % | 89 % (77–97), ±13.9 % |
| EKF, noise tuned by search | fixed, but as wide as the self-correcting one | 91 % (84–96), ±9.5 % | |

* On the new cell it raises coverage from 57 to 76 %. The target is 90 %, and it is
  still 77 % in the second half, so **it does not solve the problem**.
* **A fixed band of the same average width would have covered 89 %.** The correction adds
  width in the wrong place: it learns on cold trips after the misses, and ends at 100 % at
  -20 °C while 0 °C stays at 44 %. The one thing it does that a fixed band cannot is
  find roughly how much width is needed without being told.
* It also helps the tuned EKF (88 to 94 %), where again plain widening is as good.
* On the LG cell it changes little, as intended.

The practical answer remains to calibrate on the cell that will be used. The audit is
useful as an alarm: a pack whose band keeps growing has the wrong cell model.

## Limits

* Reference SOC is `1 + Ah / Q`, with `Q` from a C/20 test in the same campaign. At
  -20 °C part of the drop in `Q` is slow kinetics rather than lost capacity.
* The cell model misses by 10 mV at 25 °C and 42 mV at -20 °C on held-out trips.
  Better cold behaviour needs a better cell model, not a better filter.
* 22 LG test trips are few. The coverage intervals above are wide for that reason.
* All trips come from three cells, one of each type. Cell-to-cell spread has not been tested.
* Capacity is estimated within one trip. Tracking it over months, where the same
  model error repeats on every trip, is not solved here.
