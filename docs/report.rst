Resistance reports
==================

:meth:`~bhr.borehole.Borehole.calc_resistance_report` returns an immutable
report at one mean fluid temperature (°C) and total mass flow rate (kg/s).
Resistances are in m·K/W and pressure losses are in kPa.
See :ref:`report-example` for a Python example and :ref:`json-report` for
the corresponding JSON fields.

.. autoclass:: bhr.report.ResistanceReport
   :members:

Resistance breakdown
--------------------

.. autoclass:: bhr.report.Contributions

.. autoclass:: bhr.report.Totals

   ``local`` is the resistance from the fluid to the borehole wall.
   ``effective`` includes the axial temperature correction.

.. autoclass:: bhr.report.PerLeg

   For U-tubes, ``fluid_pipe`` is the sum of convection and pipe conduction
   for one leg. See :ref:`resistance-components` for the borehole contribution.

.. autoclass:: bhr.report.CoaxialBranches
   :members: internal, local, outer_fluid_pipe, annulus_convection_sum, series
   :undoc-members:

   ``internal`` and ``local`` give the two branch resistances.
   ``outer_fluid_pipe`` excludes grout. ``annulus_convection_sum`` combines
   both annulus surfaces, and ``series`` is the sum of the two branches.

Hydraulics
----------

.. autoclass:: bhr.report.UTubeHydraulics

.. autoclass:: bhr.report.CoaxialHydraulics
   :members: pressure_loss_kpa
   :undoc-members:

   ``pressure_loss_kpa`` sums the inner pipe and annulus losses.

Thermal networks
----------------

.. autoclass:: bhr.report.Network

   All networks provide the internal resistance (``internal``) and the
   flow resistance parameter (``flow_parameter``).

.. autoclass:: bhr.report.SingleUNetwork
   :show-inheritance:

   ``direct_coupling`` is the resistance of the direct branch between legs.
   An open branch has value ``None``. ``leg_to_wall`` is twice the local
   borehole resistance.

.. autoclass:: bhr.report.ParallelDoubleUNetwork
   :show-inheritance:

.. autoclass:: bhr.report.SeriesDoubleUNetwork
   :show-inheritance:

.. autoclass:: bhr.report.CoaxialNetwork
   :show-inheritance:
