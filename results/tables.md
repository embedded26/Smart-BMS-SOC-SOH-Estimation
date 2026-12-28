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
