Calculation methods
===================

BHResist uses first-order closed-form multipole approximations for grouted
U-tubes and a one-dimensional resistance network for coaxial boreholes.
See :doc:`references` for the underlying models.

.. _resistance-components:

Resistance components
---------------------

The effective borehole resistance :math:`R_b^*` relates the difference
between mean fluid and borehole wall temperatures to the heat transfer
rate per unit borehole length. Resistances are in m·K/W.

* **Local resistance** :math:`R_b` describes heat transfer from the fluid
  to the borehole wall at a given depth. It is the sum of the convection,
  pipe conduction and grout contributions in the report.
* **Axial temperature correction** :math:`R_b^* - R_b` accounts for the
  temperature variation along the borehole and heat exchange between
  flow paths. Add it to the local resistance to obtain :math:`R_b^*`.
* **Internal resistance** :math:`R_a` describes heat exchange between
  flow paths. It affects the axial correction. Adding it separately
  would double count its effect.
* **Flow resistance parameter** :math:`R_v = H / (\dot m c_p)` uses the
  active length, mass flow through one circuit and fluid specific heat.

U-tubes
~~~~~~~

For one leg, convection and pipe conduction sum to the fluid-to-outer-pipe-wall
resistance :math:`R_p`. Divide the leg values by two for a single U-tube or
four for a double U-tube to obtain their contributions to :math:`R_b`.
The grout contribution is the remainder. This division applies to both
parallel and series double U-tubes.

In the single U-tube network the direct branch between the two legs has
resistance :math:`R_{12} = 4 R_a R_b / (4 R_b - R_a)`. It can be negative
even when the total internal resistance is positive. At :math:`R_a = 4 R_b`
the branch is open. Python returns ``None`` for the report field
``network.direct_coupling``, the CLI emits JSON ``null`` and the calculator
displays ∞.

Coaxial boreholes
~~~~~~~~~~~~~~~~~

The path from the annulus to the borehole wall includes convection at the
annulus outer surface, outer pipe conduction and grout. These terms form
:math:`R_b`. Convection in the inner pipe, conduction through its wall and
convection at the annulus inner surface form :math:`R_a`. The inner pipe
therefore affects effective resistance through the axial correction.

Convection in transitional flow
-------------------------------

BHResist interpolates the Nusselt number between the laminar and turbulent
correlations over Re = 2,000–4,000 in circular pipes and Re = 2,300–10,000
at both surfaces of a coaxial annulus. A single cubic Hermite polynomial
matches the Nusselt number and its derivative with respect to Reynolds
number at each end. This keeps the convection resistance and its slope
continuous at fixed fluid properties.

The laminar slope is zero. At the turbulent end, the circular pipe model
uses the derivative of the Gnielinski correlation, including the variation
of the Petukhov friction factor with Reynolds number. The annulus model
uses the Dittus–Boelter derivative :math:`0.8\,\mathrm{Nu}/\mathrm{Re}`
at both surfaces. The interpolation is a modeling choice and has not been
calibrated against measurements.

Boundary conditions
-------------------

**Uniform heat flux** (default) assumes the same heat transfer rate per
unit length over the depth. **Uniform borehole wall temperature** assumes
a constant wall temperature and allows heat flux to vary with depth.
Only the latter is supported for series double U-tubes.

.. _hydraulics:

Flow and pressure loss
----------------------

Supply the total borehole mass flow to :class:`~bhr.borehole.Borehole`.
The model includes straight pipe sections only. It excludes U-bends,
crossovers, fittings and headers.

* **Single U-tube** — Both legs carry the full flow. Their losses add.
* **Parallel double U-tube** — Each U-tube carries half the total flow.
  The borehole pressure loss equals the loss across one circuit at that flow.
* **Series double U-tube** — All four legs carry the full flow. Their losses add.
* **Coaxial** — The inner pipe and annulus each carry the full flow over
  the active length. Their pressure losses add.

The reported annular Reynolds number uses the
hydraulic diameter and mean annular velocity. For the friction factor only,
BHResist applies the concentric-annulus correction in
`KSC-STD-Z-0017 Rev. A, equations 7–9 <https://standards.nasa.gov/sites/default/files/standards/KSC/A/0/KSC-STD-Z-0017_RevA_Final.pdf#page=37>`_.
This gives the fully developed laminar solution. The model estimates
transitional and turbulent losses by evaluating the smooth-pipe friction
factor at the corrected Reynolds number.

:meth:`~bhr.borehole.Borehole.calc_pressure_loss` returns Pa. The CLI and
the Python report field ``hydraulics.pressure_loss_kpa`` use kPa.

Smooth-pipe friction factor
---------------------------

:meth:`~bhr.pipe.Pipe.friction_factor` returns the Darcy friction factor for a positive,
finite Reynolds number. It uses :math:`64/\mathrm{Re}` through Re = 2,000 and
the Petukhov correlation from Re = 4,000 upward.

Between Re = 2,300 and 3,700 the friction factor follows a straight line.
At Re = 3,000 it equals the average of the friction factors at 2,000 and
4,000. Its slope is 1.518 times the slope between those two endpoints.
Cubic Hermite interpolation over Re = 2,000–2,300 and 3,700–4,000 matches
both the value and slope at each join. These transition parameters are
modeling choices and have not been calibrated against measurements.

For example, a 100 m single U-tube has 200 m of straight pipe. This example
calculates pressure loss per metre of borehole at 10 L/min and 15 °C,
excluding the bend and fittings.

.. code-block:: python

    from bhr.pipe import Pipe

    pipe = Pipe(0.033401, 11, 200, 0.4, "propylene_glycol", 0.25)
    loss_per_m = pipe.pressure_loss_v_dot(10 / 60000, 15) / 100
    print(f"{loss_per_m:.2f} Pa/m")  # 104.48 Pa/m

.. _series-method:

Series double U-tube validation and limits
------------------------------------------

See :ref:`series-example` for the two supported leg layouts.

The effective resistance comes from the thermal network of Claesson and Javed
(2019), Equations 25-26, solved along the depth for the series flow path. It
reduces to a closed form in ``R_b``, ``R_a^a`` and ``R_a^d``, documented in
:meth:`bhr.double_u_borehole.DoubleUTube.calc_effective_bh_resistance_ubwt`.
It was checked against pygfunction 2.3.1 with the same fluid-to-pipe
resistance, for GHEDesigner's demonstration borehole (42.16 mm pipes,
18.56 mm between opposite pipe walls, borehole radius 70 and 90 mm, grout
conductivity 1 W/(m·K), soil 2 W/(m·K)) with water, propylene glycol and
lengths from 60 to 200 m. It agrees with multipole order 1 to within 0.001%
and with multipole order 2 to within 0.5%.

In these comparisons, both first-order double U-tube models predicted
lower resistance than the second-order model. This can underestimate
the length needed for a design. The difference increased with higher
grout conductivity, closer leg spacing and higher fluid-to-pipe resistance.

For touching legs in laminar propylene glycol flow, the difference reached
1.5–1.8% at a grout conductivity of 2.5 W/(m·K) and 2.5–3.8% at 4 W/(m·K).
For turbulent water flow at 2.5 W/(m·K), it was about 0.2%.
