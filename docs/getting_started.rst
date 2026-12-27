Getting started
===============

Try a 200 m single U-tube borehole with 20% propylene glycol at a mean
fluid temperature of 20 °C and a total mass flow rate of 0.5 kg/s.

Web calculator
--------------

Open the `BHResist calculator <https://natlabrockies.github.io/BHResist/>`_
and select **Single U-tube**. Choose **Reset example** to restore the
example inputs. The effective resistance is about **0.11776 m·K/W** and the
straight-pipe pressure loss is **194.4 kPa**.

Switch between SI and inch-pound units or enter volumetric flow instead of
mass flow. Use **Input JSON** to save the configuration for the CLI.
Temperature and flow are set separately. **Export report** saves both the
inputs and the results.

Installation
------------

Use Python 3.10 or newer in a virtual environment. Install the published
package, or install from source to use changes that are not yet released.

Published package
~~~~~~~~~~~~~~~~~

Since version 0.5.0, the PyPI release includes every model, the detailed
resistance reports and the command-line interface (CLI).

.. code-block:: sh

   python -m pip install BHResist

.. _source-install:

Source installation
~~~~~~~~~~~~~~~~~~~

Install from source to work on BHResist or to use changes made after the
latest release.

.. code-block:: sh

   git clone https://github.com/NatLabRockies/BHResist.git
   cd BHResist
   python -m pip install .

First calculation
-----------------

To calculate resistance in Python, run the :ref:`single-example`. To get a
full report from the CLI, run these commands after installing from source.

.. code-block:: sh

   bhresist export-examples ./examples
   bhresist report examples/single-u.json --temperature 20 --mass-flow-rate 0.5

The CLI shows more decimal places than the calculator. You should see
**0.11775843 m·K/W** and **194.42729 kPa**. Edit the exported JSON to change
the geometry or fluid, then rerun only the report command. See :doc:`cli`
for the input fields and :doc:`methods` for how to interpret the results.
