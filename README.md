# BHResist

BHResist is a pure Python library for calculating the effective thermal resistance of grouted borehole heat exchangers. It models single U-tubes, double U-tubes in parallel or series, and coaxial boreholes.

**[Open the web calculator](https://natlabrockies.github.io/BHResist/)** · [Documentation](https://bhresist.readthedocs.io/) · [Example inputs](https://github.com/NatLabRockies/BHResist/tree/main/bhr/examples)

Start with a built-in example or load your own JSON file in the calculator. Change the geometry, fluid, temperature, or flow rate in SI or IP units to see how they affect thermal resistance, Reynolds number, and pressure loss.

## Python

Install the library from PyPI with Python 3.10 or newer.

```sh
python -m pip install BHResist
```

The following example calculates the effective resistance of a 200 m single U-tube borehole carrying 20% propylene glycol at a mean fluid temperature of 20 °C and a total flow of 0.5 kg/s.

```python
from bhr.borehole import Borehole

bh = Borehole()
bh.init_single_u_borehole(
    borehole_diameter=0.127,
    length=200,
    pipe_outer_diameter=0.032,
    pipe_dimension_ratio=11,
    shank_space=0.032,  # Distance from borehole center to pipe center
    pipe_conductivity=0.4,
    grout_conductivity=1.6,
    soil_conductivity=2.0,
    fluid_type="propylene_glycol",
    fluid_concentration=0.20,
)
rb_star = bh.calc_bh_resist(mass_flow_rate=0.5, temperature=20)
print(f"{rb_star:.5f} m·K/W")  # 0.11776 m·K/W
```

Use meters for lengths, W/(m·K) for conductivities, and a fraction for fluid concentration. The [Python guide](https://github.com/NatLabRockies/BHResist/blob/main/docs/prog_usage.rst) includes examples for each configuration and shows how to define custom fluid properties.

## Command line

The command-line interface and series double U-tube model were added after the PyPI release `0.4.0`. To use either, install from source.

```sh
git clone https://github.com/NatLabRockies/BHResist.git
cd BHResist
python -m pip install .
```

Export editable JSON files and run the same single U-tube example.

```sh
bhresist export-examples ./examples
bhresist report examples/single-u.json --temperature 20 --mass-flow-rate 0.5
```

The report breaks down the effective resistance (**0.11776 m·K/W**) and gives the Reynolds number (**11,978**) and pressure loss (**194.43 kPa**). Pressure loss covers the straight pipe sections only, excluding bends, fittings, and headers.

Add `--format json` to print the full-precision results as JSON. See the [command-line guide](https://github.com/NatLabRockies/BHResist/blob/main/docs/cli.rst) for input fields, units, and output options.

## Model assumptions

- **Thermal resistance.** U-tube models use first-order closed-form multipole approximations. The coaxial model uses a one-dimensional resistance network.
- **Flow rate.** Supply the total borehole flow. Parallel U-tubes split it equally. In series, each U-tube carries the full flow. In a coaxial borehole, the inner pipe and annulus each carry the full flow.
- **Boundary conditions.** The default is uniform heat flux. All models support uniform borehole wall temperature, which is required for series double U-tubes.

## Citation

Mitchell, Matt, Adams, Sonja, Lee, Edwin, and Swindler, Alexander. BHResist [SWR-25-57]. Computer Software. https://github.com/NatLabRockies/BHResist. USDOE Office of Energy Efficiency and Renewable Energy (EERE), Renewable Power Office. Geothermal Technologies Office. 04 Apr. 2025. Web. doi:10.11578/dc.20250421.3.

## References

Hellström, G. 1991. "Ground Heat Storage: Thermal Analyses of Duct Storage Systems." PhD dissertation. Department of Mathematical Physics, University of Lund, Sweden.

Grundmann, R.M. 2016. "Improved design methods for ground heat exchangers." Master’s thesis, Oklahoma State University.

Javed, S. and J.D. Spitler. 2016. "Calculation of borehole thermal resistance." In _Advances in Ground-Source Heat Pump Systems_. Ed. S.J. Rees. Woodhead Publishing. https://doi.org/10.1016/B978-0-08-100311-4.00003-0

Javed, S., and J.D. Spitler. 2017. "Accuracy of borehole thermal resistance calculation methods for grouted single U-tube ground heat exchangers." _Applied Energy,_ 187:790-806. https://doi.org/10.1016/j.apenergy.2016.11.079

Claesson, J., and S. Javed. 2019. "Explicit multipole formulas and thermal network models for calculating thermal resistances of double U-pipe borehole heat exchangers." _Science and Technology for the Built Environment,_ 25(8) pp. 980–992. https://doi.org/10.1080/23744731.2019.1620565
