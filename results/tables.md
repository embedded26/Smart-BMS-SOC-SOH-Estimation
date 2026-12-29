### lg_test, lab (22 trips, 440 runs)

| Method | SOC RMSE | Trips fully inside +/-2 sigma | Calibrated band | Trips fully inside band | Capacity error before / after |
|---|---|---|---|---|---|
| This estimator | 0.97 % | 77 % | ±2.4 % | 91 % (81–98) | 5.1 / 1.4 % |
| EKF, noise tuned by search | 0.98 % | 62 % | ±3.4 % | 85 % (71–96) | 5.1 / 2.1 % |
| EKF, textbook noise | 1.19 % | 0 % | ±7.8 % | 100 % (100–100) | 5.1 / 4.2 % |
| Coulomb counting | 2.81 % | – | – | – | 5.1 / – % |

### lg_test, field (22 trips, 440 runs)

| Method | SOC RMSE | Trips fully inside +/-2 sigma | Calibrated band | Trips fully inside band | Capacity error before / after |
|---|---|---|---|---|---|
| This estimator | 2.76 % | 77 % | ±6.4 % | 86 % (76–93) | 5.2 / 3.8 % |
| EKF, noise tuned by search | 2.80 % | 55 % | ±8.8 % | 86 % (77–94) | 5.2 / 4.1 % |
| EKF, textbook noise | 4.74 % | 0 % | ±31.7 % | 89 % (85–93) | 5.2 / 14.2 % |
| Coulomb counting | 10.38 % | – | – | – | 5.2 / – % |

### panasonic_transfer, lab (22 trips, 440 runs)

| Method | SOC RMSE | Trips fully inside +/-2 sigma | Calibrated band | Trips fully inside band | Capacity error before / after |
|---|---|---|---|---|---|
| This estimator | 1.12 % | 66 % | ±2.1 % | 73 % (57–87) | 5.3 / 2.4 % |
| EKF, noise tuned by search | 0.84 % | 62 % | ±2.6 % | 85 % (68–97) | 5.3 / 1.9 % |
| EKF, textbook noise | 1.11 % | 0 % | ±13.2 % | 95 % (86–100) | 5.3 / 3.0 % |
| Coulomb counting | 2.52 % | – | – | – | 5.3 / – % |

### panasonic_transfer, field (22 trips, 440 runs)

| Method | SOC RMSE | Trips fully inside +/-2 sigma | Calibrated band | Trips fully inside band | Capacity error before / after |
|---|---|---|---|---|---|
| This estimator | 3.03 % | 68 % | ±5.7 % | 74 % (59–88) | 4.9 / 4.1 % |
| EKF, noise tuned by search | 2.86 % | 68 % | ±7.6 % | 90 % (80–97) | 4.9 / 5.1 % |
| EKF, textbook noise | 3.29 % | 1 % | ±56.8 % | 95 % (86–100) | 4.9 / 16.2 % |
| Coulomb counting | 9.92 % | – | – | – | 4.9 / – % |

### samsung_transfer, lab (57 trips, 1140 runs)

| Method | SOC RMSE | Trips fully inside +/-2 sigma | Calibrated band | Trips fully inside band | Capacity error before / after |
|---|---|---|---|---|---|
| This estimator | 1.62 % | 42 % | ±2.8 % | 59 % (47–70) | 4.9 / 2.5 % |
| EKF, noise tuned by search | 1.70 % | 49 % | ±4.0 % | 85 % (76–92) | 4.9 / 1.3 % |
| EKF, textbook noise | 1.92 % | 0 % | ±10.6 % | 91 % (82–97) | 4.9 / 3.2 % |
| Coulomb counting | 3.10 % | – | – | – | 4.9 / – % |

### samsung_transfer, field (57 trips, 1140 runs)

| Method | SOC RMSE | Trips fully inside +/-2 sigma | Calibrated band | Trips fully inside band | Capacity error before / after |
|---|---|---|---|---|---|
| This estimator | 2.53 % | 39 % | ±4.3 % | 59 % (50–68) | 4.9 / 4.2 % |
| EKF, noise tuned by search | 2.59 % | 52 % | ±6.1 % | 88 % (81–94) | 4.9 / 4.5 % |
| EKF, textbook noise | 3.03 % | 0 % | ±20.0 % | 88 % (81–94) | 4.9 / 11.8 % |
| Coulomb counting | 9.79 % | – | – | – | 4.9 / – % |

### lg_test, product life (22 trips, 20 products)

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

### panasonic_transfer, product life (22 trips, 20 products)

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

### samsung_transfer, product life (57 trips, 20 products)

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
