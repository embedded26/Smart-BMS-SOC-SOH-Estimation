# Security

[Report a vulnerability privately](https://github.com/embedded26/Smart-BMS-SOC-SOH-Estimation/security/advisories/new), not in a public issue. You get an answer within 5 working days. Useful reports are inputs that make
the estimator read or write out of bounds, loop without end, or return a number that is not finite with status `SBMS_OK`.
Include the model, the configuration and the samples that show it.

The estimator is not a safety function. See the warning in the [README](README.md#use-it).
