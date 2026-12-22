Pipes and U-tubes
=================

Use the flow through **one pipe** for the Reynolds number and straight-pipe
pressure loss methods. See :ref:`hydraulics` for the flow in each circuit.

.. autoclass:: bhr.pipe.Pipe
   :members:
   :undoc-members:

.. autoclass:: bhr.u_tube.UTube
   :show-inheritance:

   A U-tube has two straight legs. The input length is the active borehole
   length in meters. The straight pipe length is twice that value.

.. autoclass:: bhr.enums.DoubleUPipeInletArrangement
   :members:
   :undoc-members:

   The inlet arrangement specifies the relative positions of the two
   downward legs. See :ref:`series-example` for both layouts.
