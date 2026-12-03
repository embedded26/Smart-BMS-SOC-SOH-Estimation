# Smart BMS: SOC and SOH Estimation for Power-Tool Batteries

A battery management system for lithium-ion power-tool packs that uses **machine-learning models** to estimate **State of Charge (SOC)** and **State of Health (SOH)**, together with cell monitoring and balancing.

## Overview

Coulomb counting and voltage look-up tables drift under the high, pulsed currents typical of power tools. This project combines sensor data (cell voltage, pack current, temperature) with ML regression models to produce more stable SOC and SOH estimates, and uses them to drive protection and cell-balancing decisions.

```
Cell voltages ─┐
Pack current ──┼──▶ Feature extraction ──▶ ML model (SOC / SOH) ──▶ Protection + balancing logic ──▶ Status / logs
Temperature ───┘
```

## Features

- Per-cell voltage, pack current and temperature measurement
- ML-based SOC and SOH estimation, compared against coulomb counting
- Over-voltage, under-voltage, over-current and over-temperature protection
- Passive cell balancing
- Data logging for training and validation

## Tech stack

- **Firmware:** Embedded C on a microcontroller
- **Modelling:** Python (NumPy, pandas, scikit-learn)
- **Hardware:** cell-monitor front end, current sensing, temperature sensors, balancing circuit

## Repository structure

```
├── firmware/      # MCU firmware: measurement, protection, balancing
├── ml/            # data preparation, model training and evaluation
├── data/          # sample charge/discharge logs
├── hardware/      # schematics and block diagram
└── docs/          # design notes
```

## Getting started

1. Collect charge and discharge logs with `firmware/` logging enabled.
2. Prepare features and train models with the notebooks/scripts in `ml/`.
3. Export model coefficients and integrate them into `firmware/`.

## Author

**Daksh Patel** · [LinkedIn](https://www.linkedin.com/in/daksh-patel-55b688180/)
