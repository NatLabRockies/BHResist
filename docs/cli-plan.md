# Proposed BHResist resistance report

Run one borehole configuration at one operating point. Keep geometry, materials,
fluid and boundary condition in a reusable JSON file. Pass mean fluid temperature
and total borehole mass flow on the command line so a sweep can reuse the file.

```sh
bhresist report double-u.json --temperature 20 --mass-flow-rate 0.5
bhresist report double-u.json --temperature 20 --mass-flow-rate 0.5 --format json
```

## Inputs

| Argument | Contract |
| --- | --- |
| `CONFIG` | Required JSON file, or `-` to read from standard input |
| `--temperature` | Required mean fluid temperature in °C |
| `--mass-flow-rate` | Required total mass flow through one borehole in kg/s |
| `--format` | `text` by default, or `json` for scripts |

Use the dictionary layout accepted by [Borehole.init_from_dict](../bhr/borehole.py).
For example, save the following as `double-u.json`.

```json
{
  "borehole_type": "double_u_tube",
  "borehole_diameter": 0.127,
  "length": 200,
  "grout_conductivity": 1.6,
  "soil_conductivity": 2.0,
  "fluid_type": "propylene_glycol",
  "fluid_concentration": 0.2,
  "boundary_condition": "uniform_heat_flux",
  "double_u_tube": {
    "pipe_outer_diameter": 0.032,
    "pipe_dimension_ratio": 11,
    "pipe_conductivity": 0.4,
    "shank_space": 0.032,
    "pipe_inlet_arrangement": "DIAGONAL"
  }
}
```

Lengths are in metres, conductivities in W/(m·K) and concentration is a fraction
that defaults to zero. Use the built-in fluids supported by BHResist in the
first release. Python fluid objects and callables stay in the Python API.
Use `uniform_heat_flux` by default or select `uniform_borehole_wall_temp`.

Require exactly one geometry block matching `borehole_type`.

- `single_u_tube` uses the four pipe and spacing fields above. Shank space is
  the radial distance from the borehole centre to a pipe centre.
- `double_u_tube` also requires `pipe_inlet_arrangement` of `ADJACENT` or
  `DIAGONAL`. Divide total flow equally between the two parallel U-tubes.
- `coaxial` uses `inner_pipe_outer_diameter`, `inner_pipe_dimension_ratio`,
  `inner_pipe_conductivity` and the corresponding three `outer_pipe_*` fields.
  Both passages carry the full flow.

## Example text report

These values come from the current Python models with SecondaryCoolantProps 1.5.
The indentation separates the terms that add up to the effective resistance
from the per-leg and internal values used in the calculation.

```text
Parallel double U-tube, diagonal inlets, uniform heat flux
20 °C, 20% propylene glycol, 0.5 kg/s total, 0.25 kg/s per U-tube
Thermal resistance [m·K/W]

  Fluid convection, 4 legs in parallel       0.00245804
  Pipe conduction, 4 legs in parallel        0.01996108
  Grout                                     0.05020508
Local borehole resistance (Rb)              0.07262420
  Axial correction (Rb* - Rb)               0.02149272
Effective borehole resistance (Rb*)          0.09411692

Per leg
  Fluid convection                          0.00983214
  Pipe conduction                           0.07984433
  Fluid to outer pipe wall (Rp)             0.08967647

Other model quantities
  Internal resistance (Ra, diagonal)        0.31381711
  Flow resistance parameter (Rv)            0.20116835
```

## JSON contract and calculation rules

Emit one JSON object with `schema_version: 1`, the resolved `configuration`
including defaults, `temperature_c`, `mass_flow_rate_kg_s`,
`circuit_mass_flow_rate_kg_s`, `resistance_unit: "m·K/W"` and the groups below.
Preserve full numeric precision. Omit groups that do not apply to the model.

| Group | Fields | Meaning |
| --- | --- | --- |
| `contributions` | `convection`, `pipe_conduction`, `grout`, `axial_correction` | The four additive terms of effective resistance |
| `totals` | `local`, `effective` | Rb is the sum of the first three contributions. Rb* includes the axial correction. |
| `network` | `internal`, `flow_parameter` | Ra and Rv, where Rv = active length / (circuit mass flow × specific heat) |
| `per_leg` | `convection`, `pipe_conduction`, `fluid_pipe` | U-tubes only. The first two sum to Rp for one leg. |
| `coaxial` | `inner_fluid_convection`, `inner_pipe_conduction`, `annulus_inner_convection`, `annulus_outer_convection`, `outer_pipe_conduction`, `outer_fluid_pipe`, `annulus_convection_sum`, `series` | Coaxial branch terms and subtotals |

Use the selected boundary condition to calculate Rb* through the existing
model. Define the axial correction as Rb* − Rb under either boundary condition.
Only sum the fields in `contributions`. Ra controls heat exchange between flow
paths and is already accounted for in the effective calculation.

- **U-tubes.** Divide each per-leg term by the number of legs (2 or 4) for
  its borehole contribution. Derive grout as Rb − Rp / leg count using values
  from this operating point. For double U-tubes, use the arrangement-specific
  Ra and pass half the total flow to the component methods. The public effective
  calculation always receives total flow.
- **Single U-tube.** Also report `network.direct_coupling` (R12) and
  `network.leg_to_wall` (2 Rb). R12 can be negative. If its denominator is
  zero, return `null` and a warning while preserving the valid totals.
- **Coaxial.** Show the two branches explicitly in text. Ra equals inner fluid
  convection + inner pipe conduction + convection at the inner annulus surface.
  Rb equals convection at the outer annulus surface + outer pipe conduction +
  grout. The first two terms of Rb give `outer_fluid_pipe`. Report the sum of
  both annular convection terms for comparison with `calc_fluid_resist()`, and
  Ra + Rb as `series`. Keep both subtotals out of the additive breakdown.

## Implementation and verification

1. Add `Borehole.calc_resistance_report(mass_flow_rate, temperature)` returning
   a typed result. Keep the model-specific calculations in the library. Reuse
   existing equations and extract a shared coaxial branch calculation so both
   the report and existing methods use the same values. Preserve scalar APIs.
2. Register `bhresist = "bhr.cli:main"` under `[project.scripts]` in
   `pyproject.toml`. Use standard-library `argparse` and `json`. Validate inputs,
   call `init_from_dict`, request the report and render either format. Keep
   private model access and resistance formulas out of the CLI.
3. Reject nonfinite numbers, nonpositive flow, invalid fluid ranges, impossible
   geometry, nonpositive lengths or conductivities, dimension ratios ≤ 2,
   and missing or unknown fields. Name the offending field in errors. Write
   diagnostics to stderr and only complete reports to stdout. Return 0 on
   success, 2 for input or usage errors and 1 for calculation failures.
4. Test all three geometries, both double-U arrangements and both boundary
   conditions. Check Rb* against `calc_bh_resist`, verify every branch sum,
   and repeat with changed temperature and flow on the same instance to catch
   stale values. Test files, stdin, help, both formats, errors and exit codes.
   Maintain the existing 100% coverage requirement.
5. Add runnable configurations and a CLI usage page to the Sphinx docs. Verify
   the installed console command with the example above and link it from the README.
