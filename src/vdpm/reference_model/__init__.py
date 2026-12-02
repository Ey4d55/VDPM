"""Independent reference vehicle model used to validate VDPM (manuscript Sec. 7).

It is deliberately *not* built from the VDPM equations. It is a quasi-steady-state
(QSS) lap-time simulation of a two-axle, four-wheel vehicle with

* load-sensitive tyres (friction coefficient falls linearly with wheel load),
* front/rear aerodynamic balance (separate front and rear downforce),
* lateral and longitudinal load transfer,
* a combined-slip friction ellipse on every tyre (braking/traction while cornering),
* a power-limited rear-wheel drive and four-wheel braking,
* rolling resistance and drag.

The formulation follows the published QSS method of Heilmeier, Geisslinger and
Betz (2019, doi:10.1109/EVER.2019.8813646) and uses that paper's open F1
parameter set; it was implemented independently here (no code was copied).
"""

from .lapsim import LapResult, QSSVehicle, nominal_f1_vehicle, simulate_lap, steady_state_vmax

__all__ = ["LapResult", "QSSVehicle", "nominal_f1_vehicle", "simulate_lap", "steady_state_vmax"]
