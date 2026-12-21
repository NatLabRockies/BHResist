Command-line resistance reports
===============================

Install BHResist to get the ``bhresist`` command, or use ``uv run bhresist``
from a source checkout. Start with an example and edit its JSON to match
your borehole.

.. code-block:: console

   $ bhresist export-examples ./examples
   examples/single-u.json
   examples/double-u.json
   examples/coaxial.json
   $ bhresist report examples/double-u.json --temperature 20 --mass-flow-rate 0.5
   Parallel double U-tube, diagonal inlets, uniform heat flux
   20 °C, 20% propylene glycol, 0.5 kg/s total, 0.25 kg/s per U-tube

   Hydraulics (straight sections only)
     Reynolds number per U-tube                        5988.76
   Total pressure loss (kPa)                          59.31559

   Thermal resistance [m·K/W]

     Fluid convection, 4 legs in parallel           0.00245804
     Pipe conduction, 4 legs in parallel            0.01996108
     Grout                                          0.05020508
   Local borehole resistance (Rb)                   0.07262420
     Axial correction (Rb* - Rb)                    0.02149272
   Effective borehole resistance (Rb*)              0.09411692

   Per leg
     Fluid convection                               0.00983214
     Pipe conduction                                0.07984433
     Fluid to outer pipe wall (Rp)                  0.08967647

   Other model quantities
     Internal resistance (Ra)                       0.31381711
     Flow resistance parameter (Rv)                 0.20116835

The export command creates missing directories. If any example filename
already exists, choose another directory to preserve your edits.

Operating point
---------------

Both flags are required. Supply the mean fluid temperature in °C with
``--temperature`` and the total borehole mass flow in kg/s with
``--mass-flow-rate``. Use a positive flow and a temperature within the selected
fluid's property range. For parallel double U-tubes, BHResist assigns half
the flow to each circuit; in series, each U-tube carries the full flow. Both
passages of a coaxial borehole carry the full flow.

Use ``--format json`` for full precision. Pass ``-`` as the configuration path
to read from standard input. For example, in a POSIX shell run

.. code-block:: sh

   bhresist report - --temperature 5 --mass-flow-rate 0.2 --format json < examples/coaxial.json > report.json

Reynolds numbers and pressure loss
----------------------------------

The report gives dimensionless Reynolds numbers and frictional pressure loss
in kilopascals for the full borehole flow path. It excludes bends, fittings and
headers. A U-tube includes both straight legs. For identical U-tubes in
parallel, the pressure drop across the borehole equals the drop across one
circuit at half the total flow. U-tubes in series each carry the total flow,
and their pressure drops add.

For a coaxial borehole, the inner pipe and annulus each span the active length.
Their pressure losses add. The reported annular Reynolds number uses the
hydraulic diameter and mean annular velocity. For the friction factor only,
BHResist applies the concentric-annulus correction in
`KSC-STD-Z-0017 Rev. A, equations 7–9 <https://standards.nasa.gov/sites/default/files/standards/KSC/A/0/KSC-STD-Z-0017_RevA_Final.pdf#page=37>`_.
This gives the fully developed laminar solution. The model estimates
transitional and turbulent losses by evaluating the smooth-pipe friction
factor at the corrected Reynolds number.

Configuration files
-------------------

Use one JSON object with a geometry block matching ``borehole_type``. The
same object works with :meth:`bhr.borehole.Borehole.init_from_dict`.
The CLI rejects unknown, duplicate and missing required fields.

* Give active length, diameters and shank space in metres and conductivities
  in W/(m·K). Each dimension ratio is outside diameter divided by wall
  thickness and must exceed 2.
* Choose ``water``, ``propylene_glycol``, ``ethylene_glycol``, ``ethyl_alcohol``
  or ``methyl_alcohol``. Use the :doc:`Python API <prog_usage>` for custom fluids.
  The optional ``fluid_concentration`` is a fraction between 0 and 0.6 and
  defaults to 0. Water requires 0.
* Set ``boundary_condition`` to ``uniform_heat_flux`` (default) or
  ``uniform_borehole_wall_temp``.

Single U-tube
~~~~~~~~~~~~~

``shank_space`` measures the distance from the borehole centre to a pipe centre,
half the distance between the two leg centres.
:download:`Download single-u.json <../bhr/examples/single-u.json>`.

.. literalinclude:: ../bhr/examples/single-u.json
   :language: json

Double U-tube
~~~~~~~~~~~~~

Use the radial shank space for each pipe. Set ``pipe_inlet_arrangement`` to
``DIAGONAL`` or ``ADJACENT``.
:download:`Download double-u.json <../bhr/examples/double-u.json>`.

.. literalinclude:: ../bhr/examples/double-u.json
   :language: json

The U-tubes are in parallel unless ``double_u_tube`` includes the optional
``flow_configuration`` field set to ``SERIES`` (``PARALLEL`` is the default).
Series U-tubes require ``uniform_borehole_wall_temp``. For series,
``pipe_inlet_arrangement`` gives the positions of the two downward legs;
:doc:`prog_usage` shows both layouts. With ``flow_configuration`` set to
``SERIES``, ``pipe_inlet_arrangement`` set to ``ADJACENT`` and
``uniform_borehole_wall_temp``, the example above gives

.. code-block:: text

   Series double U-tube, adjacent inlets, uniform borehole wall temperature
   20 °C, 20% propylene glycol, 0.5 kg/s total, 0.5 kg/s per U-tube

   Hydraulics (straight sections only)
     Reynolds number per U-tube                       11977.52
   Total pressure loss (kPa)                         388.85457

   Thermal resistance [m·K/W]

     Fluid convection, 4-leg equivalent             0.00125672
     Pipe conduction, 4-leg equivalent              0.01996108
   ...
   Effective borehole resistance (Rb*)              0.09005031
   ...
   Other model quantities
     Internal resistance (Ra)                       0.42976924
     Internal resistance, diagonal inlets           0.30389565
     Flow resistance parameter (Rv)                 0.10058417

The 4-leg equivalent is each leg's thermal resistance divided by four.
This describes the contribution to local borehole resistance. The full
fluid flow still passes through all four legs in sequence.

Coaxial
~~~~~~~

The inner pipe must fit inside the outer pipe with room for annular flow.
The outer pipe must leave space for grout.
:download:`Download coaxial.json <../bhr/examples/coaxial.json>`.

.. literalinclude:: ../bhr/examples/coaxial.json
   :language: json

Reading the JSON report
-----------------------

Schema version 1 includes ``schema_version``, the resolved ``configuration``,
``temperature_c``, ``mass_flow_rate_kg_s``, ``circuit_mass_flow_rate_kg_s`` and
``resistance_unit`` (m·K/W).

``hydraulics``
    ``pressure_loss_kpa`` is the total pressure loss for every configuration.
    U-tubes include ``reynolds_number`` for one circuit. Coaxial reports include
    ``inner_pipe_reynolds_number``, ``annulus_reynolds_number``,
    ``inner_pipe_pressure_loss_kpa`` and ``annulus_pressure_loss_kpa``.

``contributions`` and ``totals``
    Add ``convection``, ``pipe_conduction`` and ``grout`` to obtain
    ``totals.local`` (Rb). Adding ``axial_correction`` gives
    ``totals.effective`` (Rb*). Only these four contributions are additive.

``network``
    ``internal`` (Ra) describes heat exchange between the two flow paths.
    ``flow_parameter`` (Rv) is active length divided by circuit mass flow
    and specific heat. Single U-tubes also include ``leg_to_wall`` (2 Rb)
    and ``direct_coupling`` (R12). This network branch can be negative.
    If 4 Rb equals Ra, R12 is undefined and reported as ``null`` with a warning.
    Series double U-tubes evaluate Ra and Rv at the total flow and also include
    ``other_arrangement_internal``, Ra for the other inlet arrangement, which
    sets the heat passing between the two U-tubes.

``per_leg`` (U-tubes)
    ``convection`` and ``pipe_conduction`` sum to ``fluid_pipe`` (Rp).
    Divide each leg value by two for single U-tubes or four for double
    U-tubes to obtain its contribution at the borehole scale.

``coaxial`` (coaxial boreholes)
    ``inner_fluid_convection``, ``inner_pipe_conduction`` and
    ``annulus_inner_convection`` sum to Ra. The sum of
    ``annulus_outer_convection`` and ``outer_pipe_conduction`` is
    ``outer_fluid_pipe``. Adding grout to this subtotal gives Rb.
    ``annulus_convection_sum`` combines the two annular surfaces, and
    ``series`` is Ra + Rb.

The command writes results to standard output and diagnostics to standard
error. Exit codes are 0 for success, 2 for usage, input or export errors,
and 1 for calculation failures.
