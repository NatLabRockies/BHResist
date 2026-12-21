# BHResist web calculator

[Open the BHResist calculator](https://natlabrockies.github.io/BHResist/)

The static Angular app runs the repository's Python implementation in a Pyodide worker. A static server delivers the app, Python runtime, fonts and packages. Calculations and files stay in the browser.

## Run locally

Use Node.js 24.15 or later, pnpm 12 (pinned in `package.json`), and uv. From this directory run

```sh
pnpm install --frozen-lockfile
pnpm start
```

Open http://localhost:4200. Restart the development server after editing Python code. The build step stages Pyodide from pnpm, BHResist from this checkout, and SecondaryCoolantProps from the locked uv environment. Generated files in `public/runtime` are ignored by Git.

## Calculate

- Choose Single U-tube, Double U-tube or Coaxial to load the corresponding [example](../bhr/examples) at 20 °C and 0.5 kg/s. Selecting a type or pressing **Reset example** replaces the current inputs.
- Choose **SI** (default) or **IP** (inch-pound) above the calculator. The form, drawing and results convert together. The underlying inputs keep their full precision. Selecting another example retains the unit system.
- Edit the operating point, dimensions, conductivities or boundary condition. Shank spacing is the radial distance from the borehole center to a pipe center. Concentration is a percentage in both systems.
- Select **Pipe size** or enter a custom outside diameter. Inch pipe sizes (IPS) are nominal. For example, 1" IPS sets an outside diameter of 1.315 in (33.401 mm). Metric sizes specify the actual outside diameter. Both lists are available in either unit system. Changing size preserves the dimension ratio. Sizes that conflict with the current geometry are disabled. For coaxial boreholes, choose the inner and outer pipes independently.
- For **Double U-tube**, select **Parallel** (default) or **Series** under **Flow configuration**. Parallel splits the flow equally. Series sends the full flow through both U-tubes and requires a uniform borehole wall temperature. The calculator selects this boundary condition automatically and restores the previous setting when you switch back to parallel.
- In the series drawing, flow goes down A, up B, across the top to C, down C and up D. **Inlet arrangement** sets the relative positions of A and C. **Model details** shows both internal resistances used in the [series calculation](../docs/prog_usage.rst).
- Use the flow selector to enter total borehole flow. Changing unit systems preserves the choice of mass or volumetric flow. With volumetric flow selected, changing temperature, fluid or concentration updates the mass flow using the new fluid density. **Hydraulics** shows both flow rates.
- **Hydraulics** also shows density, dynamic viscosity, specific heat capacity, thermal conductivity and Prandtl number at the selected temperature. The freeze point depends on the fluid and its concentration. All six values come from SecondaryCoolantProps.
- Use **Input JSON** to paste, open or save a [CLI configuration](../docs/cli.rst). JSON always uses SI, including meters for lengths and a fraction for concentration. Temperature and flow stay in the form. For series, set `"flow_configuration": "SERIES"` inside `double_u_tube` and `"boundary_condition": "uniform_borehole_wall_temp"` at the top level.
- **Export report** saves the full CLI-compatible JSON report, including the configuration and operating point. To reuse a report as input, copy just its `configuration` object.

Use the up/down buttons or the keyboard arrow keys to adjust a value. Hover over a button to see its increment. Scrolling over a field leaves its value unchanged. You can type finer values directly. Arrows stop at the input limits, and the calculator flags invalid entries and disables report export until they are corrected.

| Input                           | SI increment                      | IP increment        |
| ------------------------------- | --------------------------------- | ------------------- |
| Temperature                     | 1 °C                              | 1 °F                |
| Concentration                   | 1 percentage point                | 1 percentage point  |
| Mass flow                       | 0.05 kg/s                         | 0.1 lbm/s           |
| Volumetric flow                 | 1 L/min, 0.05 L/s or 0.00005 m³/s | 0.5 US gpm          |
| Borehole diameter               | 5 mm                              | ¼ in                |
| Borehole length                 | 5 m                               | 10 ft               |
| Pipe diameter and shank spacing | 1 mm                              | 1/16 in             |
| Dimension ratio                 | 1                                 | 1                   |
| Thermal conductivity            | 0.05 W/(m·K)                      | 0.025 Btu/(h·ft·°F) |

## Display units

| Quantity                    | SI display    | IP display    |
| --------------------------- | ------------- | ------------- |
| Temperature                 | °C            | °F            |
| Diameter and shank spacing  | mm            | in            |
| Borehole length             | m             | ft            |
| Thermal conductivity        | W/(m·K)       | Btu/(h·ft·°F) |
| Density                     | kg/m³         | lbm/ft³       |
| Dynamic viscosity           | mPa·s         | lbm/(ft·h)    |
| Specific heat capacity      | J/(kg·K)      | Btu/(lbm·°F)  |
| Prandtl number              | Dimensionless | Dimensionless |
| Freeze point                | °C            | °F            |
| Thermal resistance          | m·K/W         | h·ft·°F/Btu   |
| Mass flow                   | kg/s          | lbm/s         |
| Volumetric flow             | L/min         | US gpm        |
| Straight-pipe pressure loss | kPa           | ft H₂O        |

The SI flow selector also accepts L/s, m³/s and US gpm. Pressure loss in feet of water uses a reference water density of 1000 kg/m³ and standard gravity, consistent with the [pipe diagrams](../notebooks/PipeDiagrams.ipynb).

## Test and publish

```sh
pnpm build
pnpm exec playwright install chromium
pnpm test
```

The browser tests serve the production build under a subdirectory and compare the reports to the local CLI. To use an installed Google Chrome instead, skip the Chromium installation and run `BROWSER_CHANNEL=chrome pnpm test`.

For a static preview, run `uv run --project .. python scripts/serve.py 8000 dist/bhresist/browser` and open http://127.0.0.1:8000/. The worker requires HTTP or HTTPS. The script serves JavaScript modules with the correct MIME type, which `python -m http.server` may not do on Windows.

Select **GitHub Actions** as the publishing source under **Settings → Pages** before the first deployment. The [Pages workflow](../.github/workflows/pages.yml) builds and tests pull requests that change `web/**`, `bhr/**`, `pyproject.toml`, `uv.lock` or the workflow itself. When a merge or direct push updates any of those paths on `main`, the workflow automatically publishes the calculator after the build and browser tests pass.

To republish manually, run **BHResist web** from **Actions** on `main`. Only `main` can deploy. The workflow publishes `web/dist/bhresist/browser` with a relative base URL that supports both project subpaths and root domains. See [GitHub Pages workflows](https://docs.github.com/en/pages/getting-started-with-github-pages/using-custom-workflows-with-github-pages).
