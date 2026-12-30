# Contributing

1. Create a branch, make the change, and add a test that fails without it.
2. Run `make test lint sanitize coverage`. With the Arm tools and QEMU installed, also run `make arm qemu board`.
3. Update the README, `docs/` and `CHANGELOG.md` if behaviour or numbers change.
4. Open a pull request. `main` accepts it only when both CI jobs pass.

## Rules for the core

- C99, no heap, no recursion, no global state, and no loop whose length depends on unchecked input.
- Use `float`, and avoid silent conversion to `double`. The compiler flags in the Makefile reject it.
- Every output is finite or comes with a status that says why it is not usable.

## Changes that move the results

The published numbers belong to the pinned package versions in `requirements.txt`. If a change affects the estimator, the
fit or the calibration, run `make data benchmark` and commit the new `params/` and `results/` together with the change.
Do not tune on the Samsung 30T data: it is the test that nothing else has seen.

## Releases

1. Name the "Unreleased" section of `CHANGELOG.md` after the version, with the date.
2. Write `docs/releases/vX.Y.Z.md`: what is new, how to upgrade, known limits.
3. Start the `Release` workflow on `main` without a version. That is a rehearsal and publishes nothing.
4. Start it again with the version. The workflow builds and checks everything and leaves a draft release.
5. Read the draft and publish it. That creates the tag `vX.Y.Z`.
