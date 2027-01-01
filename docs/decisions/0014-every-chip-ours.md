# Decision 0014: nothing is installed until every chip runs our program

Date: 2027-01-01 · Status: **accepted** by the owner. Since then [decision 0016](0016-test-release-and-the-app.md) allows our main program on the owner's wheel again, for testing

## What was decided

The owner wants a wheel that runs our code only, and chose to hold 0.1.2 until the motor, radio, rim and pedals have programs of ours too,
knowing that this means no install for a long time and that the radio might not be possible. So:

- No install of 0.1.2 is offered or asked for. The [install guide](../install-guide.md) stays, for later.
- The [v1 target](../v1-target.md) grows by four programs. Order and state are in [every chip](../every-chip.md).
- Everything about the motor stays in simulation until the gate in [safety](../safety.md#path-out-of-these-prohibitions-roadmap-gates) is met. This decision doesn't touch it.

## What "every chip" can't include

- **The loaders**, one small program per chip, which start the main one and are the only way back to stock. We never replace them.
- **The screen's own system**, made by DWIN. Our pictures and pages run on it.

## Code from others

Our radio driver follows the public [iSLER](https://github.com/cnlohr/ch32fun) project (MIT license, commit `d9e1565f`), because WCH publishes no
description of its radio, only a closed library. The register values are theirs. The license is kept beside the code in `openfw/air/`. Nothing of WCH's or the
wheel maker's is in it. The alternatives were the closed library, which would not be ours, or keeping stock's radio program.
