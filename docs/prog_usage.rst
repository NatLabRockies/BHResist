Python usage
============

Use :class:`bhr.borehole.Borehole` as the public interface. Initialize one
supported borehole configuration, then call
:meth:`bhr.borehole.Borehole.calc_bh_resist` with the total borehole mass
flow rate and mean fluid temperature. The result is the effective borehole
resistance, :math:`R_b^*`, in m·K/W.

Effective resistance and resistance reports require a finite, positive mass
flow rate and a temperature within the fluid's property range, including
both endpoints. An invalid operating point raises ``OperatingPointError``,
a subclass of ``ValueError``. Pressure loss accepts zero flow and returns
zero. Negative or nonfinite flow rates raise ``ValueError``.

Reuse the initialized borehole when varying flow rate or temperature. To change
the fluid, call :meth:`~bhr.borehole.Borehole.set_fluid`. Reinitialize the
borehole when changing its geometry or the grout or soil conductivity of a
U-tube. BHResist precomputes terms that depend on these inputs during initialization.

The default boundary condition is ``"UNIFORM_HEAT_FLUX"``. Set
``boundary_condition="UNIFORM_BOREHOLE_WALL_TEMP"`` during initialization
to use the uniform borehole-wall-temperature formulation.

Use meters for lengths, W/(m·K) for conductivities and a fraction for fluid
concentration. For U-tubes, ``shank_space`` is the radial distance from the
borehole center to a pipe center. In a symmetric single U-tube, this is half
the center-to-center distance between legs.

Lengths, diameters and thermal conductivities must be finite and positive.
Pipe dimension ratios must be finite and greater than 2. U-tube legs may
touch each other or the borehole wall, but cannot overlap or extend outside
the borehole. Coaxial pipes must leave an open annulus and room for grout
between the outer pipe and the borehole wall.

These checks apply to direct constructors and dictionary inputs. If
initialization fails, an existing :class:`bhr.borehole.Borehole` keeps
its previous configuration.

See :doc:`getting_started` for installation options.

.. _single-example:

Single U-tube
-------------

.. code-block:: python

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
    print(f"{single_bhr.calc_bh_resist(mass_flow_rate, temperature):0.5f}")  # 0.11776

.. image:: images/single-u.webp
   :width: 600
   :alt: Cross-section of a single U-tube borehole

Parallel double U-tube
----------------------

.. code-block:: python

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

    mass_flow_rate = 0.5  # kg/s total (0.25 kg/s per U-tube)
    temperature = 20.0  # Celsius
    print(f"{double_bhr.calc_bh_resist(mass_flow_rate, temperature):0.5f}")  # 0.09294

The borehole model splits the total mass flow equally. The lower-level
Reynolds number methods on :class:`~bhr.double_u_borehole.DoubleUTube`
take the flow through one circuit. Pass half the total flow to
:meth:`~bhr.pipe.Pipe.mdot_to_re` (kg/s) or :meth:`~bhr.pipe.Pipe.vdot_to_re`
(m³/s). For example, at 20 L/min total, each U-tube carries 10 L/min.

.. image:: images/double-u_adjacent.webp
   :width: 600
   :alt: Cross-section of a double U-tube with adjacent inlet pipes

.. image:: images/double-u_diagonal.webp
   :width: 600
   :alt: Cross-section of a double U-tube with diagonal inlet pipes

.. _series-example:

Series double U-tube
--------------------

Use a :ref:`source installation <source-install>` and set
``flow_configuration="SERIES"``. Flow travels down A, up B, across the
top to C, then down C and up D. Series U-tubes require
``boundary_condition="UNIFORM_BOREHOLE_WALL_TEMP"``. The default uniform
heat flux condition raises ``NotImplementedError``.

.. code-block:: python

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
positions of the two down legs, A and C. The diagrams show the view from above.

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

See :ref:`series-method` for the derivation and validation limits.

Coaxial
-------

.. code-block:: python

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
    print(f"{coaxial_bhr.calc_bh_resist(mass_flow_rate, temperature):0.5f}")  # 0.13739

.. image:: images/coaxial.webp
   :width: 600
   :alt: Cross-section of a concentric coaxial borehole

.. _report-example:

Resistance breakdown
--------------------

Use a :ref:`source installation <source-install>` for detailed reports.
First export the example files from your working directory. Skip this
step if you already have ``examples/double-u.json``.

.. code-block:: sh

    bhresist export-examples ./examples

Run the following code from that same directory. The exported double
U-tube uses uniform heat flux, so its effective resistance differs from
the parallel example above, which uses a uniform borehole wall temperature.

.. code-block:: python

    import json
    from pathlib import Path

    from bhr.borehole import Borehole
    from bhr.report import ParallelDoubleUNetwork

    bh = Borehole()
    bh.init_from_dict(json.loads(Path("examples/double-u.json").read_text()))
    report = bh.calc_resistance_report(mass_flow_rate=0.5, temperature=20)
    print(isinstance(report.network, ParallelDoubleUNetwork))  # True for the example
    print(f"{report.hydraulics.pressure_loss_kpa:.2f} kPa")  # 59.32 kPa
    print(f"{report.totals.effective:.5f} m·K/W")  # 0.09412 m·K/W
    print(report.contributions.grout)
    print(report.network.internal)

The :class:`~bhr.report.ResistanceReport` includes ``per_leg`` for U-tubes
or ``coaxial`` for coaxial models. See :doc:`report` for the fields of each
network and :doc:`methods` for the resistance breakdown.

Call ``report.to_dict()`` to get the numerical report without the CLI's
configuration and schema version. The report requires a positive finite mass
flow and a temperature within the fluid's property range.

.. _fluid-selection:

Fluid selection
---------------

BHResist uses the public API from SecondaryCoolantProps 1.5 or newer. Select a
built-in fluid with the ``fluid_type`` and ``fluid_concentration`` initializer
arguments. The canonical keys are ``"water"``, ``"ethyl_alcohol"``,
``"ethylene_glycol"``, ``"methyl_alcohol"``, and ``"propylene_glycol"``.
Compact uppercase names accepted by earlier BHResist versions remain supported.

Use a concentration fraction between 0 and 0.6 inclusive. For example, pass
``0.20`` for a 20% mixture. For water, omit ``fluid_concentration`` or set
it to zero. Invalid concentrations raise ``ValueError`` before BHResist
constructs the fluid.

SecondaryCoolantProps can also construct a user-defined fluid. Viscosity,
specific heat, density, and conductivity are required. Each may be a constant
or a callable that accepts temperature in Celsius. Pass the resulting
object as ``fluid`` and omit ``fluid_type`` and ``fluid_concentration``.

.. code-block:: python

    from scp import get_fluid

    from bhr.borehole import Borehole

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

    print(custom_bhr.calc_bh_resist(0.5, 20))

    # Change the fluid without rebuilding the geometry.
    custom_bhr.set_fluid(get_fluid("water"))
    print(custom_bhr.calc_bh_resist(0.5, 20))

For a coaxial model, ``set_fluid`` updates the model and both internal pipe
objects to use the same fluid instance.
