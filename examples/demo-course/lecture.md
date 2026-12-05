# Demo course: First-order RC circuits

Synthetic teaching material authored for this repository. This is not a university lecture or an official exam resource.

## Learning objectives

Recognize a first-order RC response, identify its initial and final voltage, calculate its time constant, and solve charging and discharging questions.

## Model and assumptions

Use an ideal resistor R in series with a constant source Vs and an ideal capacitor C. The capacitor voltage is vC(t). The current i(t) is positive from the source through R into the capacitor. Assume R and C are positive constants and switching occurs at t = 0.

The model is C * dvC/dt = (Vs - vC) / R. Capacitor voltage is continuous at switching: vC(0+) = vC(0-) = V0.

The time constant is tau = R * C, measured in seconds when R is in ohms and C is in farads.

For a constant final source voltage Vf = Vs, the general response is vC(t) = Vf + (V0 - Vf) * exp(-t / tau), for t >= 0.

The initial voltage is V0; as t approaches infinity, vC(t) approaches Vf. The final voltage is a limit, not a finite-time equality when V0 differs from Vf.

## Charging from zero

When V0 = 0 and Vf = Vs, the response is vC(t) = Vs * (1 - exp(-t / tau)).

At t = tau, the voltage is approximately 63.2% of Vs. To reach a fraction alpha of Vs, with 0 < alpha < 1, use t = -tau * ln(1 - alpha).

## Discharging to zero

When the source is set to zero after the capacitor is charged, Vf = 0 and vC(t) = V0 * exp(-t / tau).

For 0 < Vtarget < V0, the discharge time to Vtarget is t = tau * ln(V0 / Vtarget).

## Current and stored energy

With the stated sign convention, i(t) = (Vs - vC(t)) / R. A negative current during discharge flows out of the capacitor, opposite to the positive direction.

The energy stored in the capacitor is E(t) = 0.5 * C * vC(t)^2, measured in joules.

During source-free discharge through the resistor, the energy dissipated from time 0 to t is E(0) - E(t).

## Worked lecture example

An initially uncharged capacitor is charged from a 5 V constant source through a 2.0 kohm resistor. The capacitance is 100 microfarads. Find vC at t = 0.20 s.

Convert R = 2000 ohms and C = 0.000100 F. Therefore tau = 0.20 s and vC(0.20) = 5 * (1 - exp(-1)) = 3.1606 V, approximately 3.16 V.

Check: 3.16 V lies between the initial 0 V and the final 5 V, and equals approximately 63.2% of the source voltage.
