# Smart BMS: SOC and SOH Estimation for Power-Tool Batteries

> [!IMPORTANT]
> **Status: design outline.** This repository contains only this README. No source code, trained model, battery data, schematics or test results are published here yet, so nothing below can be built or run from this repository. The text describes the intended design.

A design for a battery management system for lithium-ion power-tool packs. It would use **machine-learning models** to estimate **State of Charge (SOC)** and **State of Health (SOH)**, together with cell monitoring and balancing.

## Overview

Coulomb counting and voltage look-up tables drift under the high, pulsed currents typical of power tools. The idea is to combine sensor data (cell voltage, pack current, temperature) with ML regression models, test whether that gives more stable SOC and SOH estimates, and use them in protection and cell-balancing decisions. No estimation error has been published yet.

```
Cell voltages ─┐
Pack current ──┼──▶ Feature extraction ──▶ ML model (SOC / SOH) ──▶ Protection + balancing logic ──▶ Status / logs
Temperature ───┘
```

## Planned features

- Per-cell voltage, pack current and temperature measurement
- ML-based SOC and SOH estimation, to be compared against coulomb counting
- Over-voltage, under-voltage, over-current and over-temperature protection
- Passive cell balancing
- Data logging for training and validation

## Planned tech stack

- **Firmware:** Embedded C on a microcontroller
- **Modelling:** Python (NumPy, pandas, scikit-learn)
- **Hardware:** cell-monitor front end, current sensing, temperature sensors, balancing circuit

## Planned repository structure

None of these folders exist yet.

```
├── firmware/      # MCU firmware: measurement, protection, balancing
├── ml/            # data preparation, model training and evaluation
├── data/          # sample charge/discharge logs
├── hardware/      # schematics and block diagram
└── docs/          # design notes
```

## What is needed first

1. A simulation on a public battery dataset, with the dataset named.
2. A coulomb-counting baseline and the estimation error of both methods.
3. Firmware and hardware files, once the model shows a measured benefit.

Setup instructions will be added with the source.

## Author

**Daksh Patel** · [LinkedIn](https://www.linkedin.com/in/daksh-patel-55b688180/)
