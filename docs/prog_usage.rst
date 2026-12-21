Preferred Programmatic Usage
============================

Use :class:`bhr.borehole.Borehole` as the public interface. Initialize one
supported borehole configuration, then call
:meth:`bhr.borehole.Borehole.calc_bh_resist` with the total borehole mass
flow rate and mean fluid temperature. The result is the effective borehole
resistance, :math:`R_b^*`, in K/(W/m).

The default boundary condition is ``"UNIFORM_HEAT_FLUX"``. Set
``boundary_condition="UNIFORM_BOREHOLE_WALL_TEMP"`` during initialization
to use the uniform borehole-wall-temperature formulation.

For both U-tube configurations, ``shank_space`` is the radial distance from
the borehole center to a pipe center. For a symmetric single U-tube, it is half
the center-to-center distance between the two pipe legs. For a parallel double
U-tube, the public mass-flow argument is the combined flow through both
U-tubes; BHResist assigns half to each U-tube. In a series double U-tube, every
leg carries the total flow.

Resistance breakdown
--------------------

For the same breakdown as the :doc:`command-line report <cli>`, load an
exported configuration or use any of the initializers below.

.. code-block:: python

    import json
    from pathlib import Path

    from bhr.borehole import Borehole
    from bhr.report import ParallelDoubleUNetwork

    bh = Borehole()
    bh.init_from_dict(json.loads(Path("examples/double-u.json").read_text()))
    report = bh.calc_resistance_report(mass_flow_rate=0.5, temperature=20)
    print(isinstance(report.network, ParallelDoubleUNetwork))  # True for the example
    print(report.hydraulics.pressure_loss_kpa)
    print(report.totals.effective)
    print(report.contributions.grout)
    print(report.network.internal)

The result includes ``per_leg`` for U-tubes or ``coaxial`` for coaxial models.
The four network classes in ``bhr.report`` are
``SingleUNetwork``, ``ParallelDoubleUNetwork``, ``SeriesDoubleUNetwork`` and
``CoaxialNetwork``. Each inherits ``internal`` and ``flow_parameter`` from ``Network``.

Call ``report.to_dict()`` to get the numerical report without the CLI's
configuration and schema version. The report requires a positive finite mass
flow and a temperature within the fluid's property range.

Fluid selection
---------------

BHResist uses the public API from SecondaryCoolantProps 1.5 or newer. Select a
built-in fluid with the ``fluid_type`` and ``fluid_concentration`` initializer
arguments. The canonical keys are ``"water"``, ``"ethyl_alcohol"``,
``"ethylene_glycol"``, ``"methyl_alcohol"``, and ``"propylene_glycol"``.
Compact uppercase names accepted by earlier BHResist versions remain supported.

SecondaryCoolantProps can also construct a user-defined fluid. Viscosity,
specific heat, density, and conductivity are required. Each may be a constant
or a callable that accepts temperature in Celsius::

    from scp import get_fluid

    custom_fluid = get_fluid(
        "user_defined",
        name="BoreholeFluid",
        viscosity=lambda temp: 0.003 - 1.0e-5 * temp,  # Pa-s
        specific_heat=3200.0,  # J/(kg-K)
        density=lambda temp: 1050.0 - 0.4 * temp,  # kg/m3
        conductivity=0.42,  # W/(m-K)
        freeze_point=-12.0,
        t_min=-20.0,
        t_max=80.0,
    )

Pass the resulting object through the ``fluid`` argument and omit
``fluid_type`` and ``fluid_concentration``::

    custom_bhr = Borehole()
    custom_bhr.init_single_u_borehole(
        borehole_diameter=0.127,
        pipe_outer_diameter=0.032,
        pipe_dimension_ratio=11,
        length=200,
        shank_space=0.032,
        pipe_conductivity=0.4,
        grout_conductivity=1.6,
        soil_conductivity=2.0,
        fluid=custom_fluid,
    )

An initialized model can adopt another SecondaryCoolantProps fluid without
rebuilding its geometry::

    replacement_fluid = get_fluid("water")
    custom_bhr.set_fluid(replacement_fluid)

For a coaxial model, ``set_fluid`` updates the model and both internal pipe
objects to use the same fluid instance.

Single U-tube
-------------

::

    from bhr.borehole import Borehole

    single_bhr = Borehole()
    single_bhr.init_single_u_borehole(
        borehole_diameter=0.127,
        pipe_outer_diameter=0.032,
        pipe_dimension_ratio=11,
        length=200,
        shank_space=0.032,
        pipe_conductivity=0.4,
        grout_conductivity=1.6,
        soil_conductivity=2.0,
        fluid_type="propylene_glycol",
        fluid_concentration=0.2,
    )

    mass_flow_rate = 0.5  # kg/s
    temperature = 20.0  # Celsius
    print(f"{single_bhr.calc_bh_resist(mass_flow_rate, temperature):0.5f}")

.. image:: images/single-u.webp
   :width: 600
   :alt: Cross-section of a single U-tube borehole

Parallel double U-tube
----------------------

::

    from bhr.borehole import Borehole

    double_bhr = Borehole()
    double_bhr.init_double_u_borehole(
        borehole_diameter=0.127,
        pipe_outer_diameter=0.032,
        pipe_dimension_ratio=11,
        length=200,
        shank_space=0.032,
        pipe_conductivity=0.4,
        pipe_inlet_arrangement="DIAGONAL",
        grout_conductivity=1.6,
        soil_conductivity=2.0,
        fluid_type="propylene_glycol",
        fluid_concentration=0.2,
        boundary_condition="UNIFORM_BOREHOLE_WALL_TEMP",
    )

    mass_flow_rate = 0.5  # kg/s total; 0.25 kg/s per U-tube
    temperature = 20.0  # Celsius
    print(f"{double_bhr.calc_bh_resist(mass_flow_rate, temperature):0.5f}")

``Borehole.calc_bh_resist`` takes the total borehole mass flow. The Reynolds
number methods on ``DoubleUTube`` take the flow through one circuit.
For two identical parallel circuits, pass half the total flow to
``mdot_to_re`` (kg/s) or ``vdot_to_re`` (m³/s). For example, at 20 L/min
total, each U-tube carries 10 L/min.

.. image:: images/double-u_adjacent.webp
   :width: 600
   :alt: Cross-section of a double U-tube with adjacent inlet pipes

.. image:: images/double-u_diagonal.webp
   :width: 600
   :alt: Cross-section of a double U-tube with diagonal inlet pipes

Series double U-tube
--------------------

Pass ``flow_configuration="SERIES"`` to connect the two U-tubes in series. The
total flow then passes through the four legs in sequence: down leg A, U-bend,
up leg B, crossover at the top, down leg C, U-bend, up leg D. Series U-tubes
require ``boundary_condition="UNIFORM_BOREHOLE_WALL_TEMP"``; the uniform heat
flux formulation raises ``NotImplementedError``.

::

    from bhr.borehole import Borehole

    series_bhr = Borehole()
    series_bhr.init_double_u_borehole(
        borehole_diameter=0.127,
        pipe_outer_diameter=0.032,
        pipe_dimension_ratio=11,
        length=200,
        shank_space=0.032,
        pipe_conductivity=0.4,
        pipe_inlet_arrangement="ADJACENT",
        grout_conductivity=1.6,
        soil_conductivity=2.0,
        fluid_type="propylene_glycol",
        fluid_concentration=0.2,
        boundary_condition="UNIFORM_BOREHOLE_WALL_TEMP",
        flow_configuration="SERIES",
    )

    mass_flow_rate = 0.5  # kg/s through every leg
    temperature = 20.0  # Celsius
    print(f"{series_bhr.calc_bh_resist(mass_flow_rate, temperature):0.5f}")  # 0.09005
    print(f"{series_bhr.calc_pressure_loss(mass_flow_rate, temperature):0.0f} Pa")  # 388855 Pa

The leg layout changes the result, so ``pipe_inlet_arrangement`` gives the
positions of the two down legs, A and C. Seen from above:

.. code-block:: text

   ADJACENT                         DIAGONAL

          D (up)                           D (up)
   A (down)    B (up)               A (down)    C (down)
          C (down)                         B (up)

With ``"ADJACENT"``, each U-tube joins diagonally opposite legs and the
crossover joins adjacent legs B and C. This is the leg order of pygfunction's
``MultipleUTube(config="series")`` with GHEDesigner's pipe positions. With
``"DIAGONAL"``, each U-tube joins adjacent legs. A third layout, with the
crossover between diagonally opposite legs, is not modeled.

Every leg carries the total flow, so ``calc_fluid_resist`` and
``calc_fluid_pipe_resist`` evaluate one leg at the total flow, and Reynolds
numbers use the total flow. ``calc_pressure_loss`` returns twice the
straight-pipe loss of one U-tube at that flow.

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

Like the parallel model, which is also first order, it falls below multipole
order 2, which is unconservative for sizing. The gap grows with grout
conductivity, with legs close together and with fluid-to-pipe resistance, so
it is largest in laminar flow. With touching legs in laminar propylene glycol
it reached about 1.5-1.8% at a grout conductivity of 2.5 W/(m·K) and
2.5-3.8% at 4 W/(m·K), for series and parallel alike, against about 0.2%
for turbulent water at 2.5 W/(m·K).

Coaxial
-------

::

    from bhr.borehole import Borehole

    coaxial_bhr = Borehole()
    coaxial_bhr.init_coaxial_borehole(
        borehole_diameter=0.127,
        outer_pipe_outer_diameter=0.114,
        outer_pipe_dimension_ratio=17,
        outer_pipe_conductivity=0.4,
        inner_pipe_outer_diameter=0.06,
        inner_pipe_dimension_ratio=11,
        inner_pipe_conductivity=0.4,
        length=200,
        grout_conductivity=1.6,
        soil_conductivity=2.0,
        fluid_type="propylene_glycol",
        fluid_concentration=0.2,
    )

    mass_flow_rate = 0.5  # kg/s
    temperature = 20.0  # Celsius
    print(f"{coaxial_bhr.calc_bh_resist(mass_flow_rate, temperature):0.5f}")

.. image:: images/coaxial.webp
   :width: 600
   :alt: Cross-section of a concentric coaxial borehole

Smooth-pipe friction factor
---------------------------

``Pipe.friction_factor(re)`` returns the Darcy friction factor for a positive,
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
excluding the bend and fittings::

    from bhr.pipe import Pipe

    pipe = Pipe(0.033401, 11, 200, 0.4, "propylene_glycol", 0.25)
    loss_per_m = pipe.pressure_loss_v_dot(10 / 60000, 15) / 100
    print(f"{loss_per_m:.2f} Pa/m")  # 104.48 Pa/m

.. toctree::
   :maxdepth: 2
