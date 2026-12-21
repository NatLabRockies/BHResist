"""Command-line interface for BHResist."""

import argparse
import json
import sys
from importlib.resources import files
from math import isfinite
from pathlib import Path

from bhr.borehole import Borehole, OperatingPointError
from bhr.config import load_config
from bhr.report import CoaxialHydraulics, ResistanceReport, SeriesDoubleUNetwork, SingleUNetwork


def export_examples(directory: Path) -> list[Path]:
    """Copy the packaged configurations, refusing to overwrite existing files."""
    examples = files("bhr").joinpath("examples")
    paths = [directory / name for name in ("single-u.json", "double-u.json", "coaxial.json")]
    directory.mkdir(parents=True, exist_ok=True)
    for path in paths:
        if path.exists() or path.is_symlink():
            raise FileExistsError(f"{path} already exists. Choose another directory.")
    for path in paths:
        with path.open("xb") as output:
            output.write(examples.joinpath(path.name).read_bytes())
    return paths


def _text_report(config: dict, report: ResistanceReport) -> str:
    kind = config["borehole_type"]
    title = {"single_u_tube": "Single U-tube", "double_u_tube": "Parallel double U-tube", "coaxial": "Coaxial"}[kind]
    flow = f"{report.mass_flow_rate_kg_s:g} kg/s total"
    series = isinstance(report.network, SeriesDoubleUNetwork)
    if kind == "double_u_tube":
        if series:
            title = "Series double U-tube"
        title += f", {config[kind]['pipe_inlet_arrangement'].lower()} inlets"
        flow += f", {report.circuit_mass_flow_rate_kg_s:g} kg/s per U-tube"
    boundary = {
        "uniform_heat_flux": "uniform heat flux",
        "uniform_borehole_wall_temp": "uniform borehole wall temperature",
    }[config["boundary_condition"]]
    fluid = config["fluid_type"].replace("_", " ")
    if fluid != "water":
        fluid = f"{config['fluid_concentration'] * 100:g}% {fluid}"
    lines = [
        f"{title}, {boundary}",
        f"{report.temperature_c:g} °C, {fluid}, {flow}",
        "",
        "Hydraulics (straight sections only)",
    ]

    def row(label: str, value: float | None, precision: int = 8) -> None:
        formatted = "undefined" if value is None else f"{value:.{precision}f}"
        lines.append(f"{label:<44} {formatted:>14}")

    hydraulics = report.hydraulics
    if isinstance(hydraulics, CoaxialHydraulics):
        row("  Inner pipe Reynolds number", hydraulics.inner_pipe_reynolds_number, 2)
        row("  Annulus Reynolds number", hydraulics.annulus_reynolds_number, 2)
        row("  Inner pipe pressure loss (kPa)", hydraulics.inner_pipe_pressure_loss_kpa, 5)
        row("  Annulus pressure loss (kPa)", hydraulics.annulus_pressure_loss_kpa, 5)
    else:
        row("  Reynolds number per U-tube", hydraulics.reynolds_number, 2)
    row("Total pressure loss (kPa)", hydraulics.pressure_loss_kpa, 5)

    lines.extend(["", f"Thermal resistance [{report.resistance_unit}]", ""])
    terms = report.contributions
    if report.per_leg:
        legs = 2 if kind == "single_u_tube" else 4
        basis = "4-leg equivalent" if series else f"{legs} legs in parallel"
        row(f"  Fluid convection, {basis}", terms.convection)
        row(f"  Pipe conduction, {basis}", terms.pipe_conduction)
    else:
        lines.append("Annulus to borehole wall")
        row("  Annulus outer surface convection", terms.convection)
        row("  Outer pipe conduction", terms.pipe_conduction)
    row("  Grout", terms.grout)
    row("Local borehole resistance (Rb)", report.totals.local)
    row("  Axial correction (Rb* - Rb)", terms.axial_correction)
    row("Effective borehole resistance (Rb*)", report.totals.effective)

    network = report.network
    if report.per_leg:
        lines.extend(["", "Per leg"])
        row("  Fluid convection", report.per_leg.convection)
        row("  Pipe conduction", report.per_leg.pipe_conduction)
        row("  Fluid to outer pipe wall (Rp)", report.per_leg.fluid_pipe)
        lines.extend(["", "Other model quantities"])
        row("  Internal resistance (Ra)", network.internal)
    if isinstance(network, SeriesDoubleUNetwork):
        other = "adjacent" if config[kind]["pipe_inlet_arrangement"] == "DIAGONAL" else "diagonal"
        row(f"  Internal resistance, {other} inlets", network.other_arrangement_internal)
    if report.coaxial:
        coax = report.coaxial
        lines.extend(["", "Inner fluid to annulus"])
        row("  Inner fluid convection", coax.inner_fluid_convection)
        row("  Inner pipe conduction", coax.inner_pipe_conduction)
        row("  Annulus inner surface convection", coax.annulus_inner_convection)
        row("Internal resistance (Ra)", network.internal)
        lines.extend(["", "Other model quantities"])
        row("  Annulus to outer pipe wall", coax.outer_fluid_pipe)
        row("  Both annulus convection terms", coax.annulus_convection_sum)
        row("  Series resistance (Ra + Rb)", coax.series)
    if isinstance(network, SingleUNetwork):
        row("  Direct coupling (R12)", network.direct_coupling)
        row("  Leg to borehole wall (2 Rb)", network.leg_to_wall)
    row("  Flow resistance parameter (Rv)", network.flow_parameter)
    return "\n".join(lines)


def _render(config: dict, report: ResistanceReport, output_format: str) -> str:
    data = report.to_dict()
    for group_name, group in data.items():
        if isinstance(group, dict):
            for name, value in group.items():
                if value is not None and not isfinite(value):
                    raise ArithmeticError(f"Nonfinite value in {group_name}.{name}")
    if isinstance(report.network, SingleUNetwork) and report.network.direct_coupling is None:
        print("Warning: direct coupling (R12) is undefined because 4 Rb equals Ra.", file=sys.stderr)
    if output_format == "json":
        return json.dumps({"schema_version": 1, "configuration": config, **data}, allow_nan=False, indent=2)
    return _text_report(config, report)


def main(argv: list[str] | None = None) -> int:
    """Run the installed bhresist command."""
    parser = argparse.ArgumentParser(
        prog="bhresist", description="Calculate borehole thermal resistance, Reynolds numbers and pressure loss."
    )
    commands = parser.add_subparsers(dest="command", required=True)
    report = commands.add_parser("report", help="Report thermal resistance and hydraulics for one operating point.")
    report.add_argument("config", metavar="CONFIG", help="Borehole JSON file, or - for standard input.")
    report.add_argument("--temperature", type=float, required=True, help="Mean fluid temperature (°C).")
    report.add_argument("--mass-flow-rate", type=float, required=True, help="Total borehole mass flow (kg/s).")
    report.add_argument("--format", choices=("text", "json"), default="text", help="Output format (default: text).")
    export = commands.add_parser("export-examples", help="Copy example JSON files without overwriting existing files.")
    export.add_argument("directory", type=Path, help="Destination directory, created if missing.")
    args = parser.parse_args(argv)

    try:
        if args.command == "export-examples":
            for path in export_examples(args.directory):
                print(path)
            return 0
        source = sys.stdin.read() if args.config == "-" else Path(args.config).read_text(encoding="utf-8")
        config = load_config(source)
    except (OSError, TypeError, ValueError, OverflowError) as exc:
        parser.error(str(exc))

    try:
        borehole = Borehole()
        borehole.init_from_dict(config)
        result = borehole.calc_resistance_report(args.mass_flow_rate, args.temperature)
        output = _render(config, result, args.format)
    except OperatingPointError as exc:
        report.error(str(exc))
    except (ArithmeticError, ValueError) as exc:
        print(f"bhresist: calculation failed: {exc}", file=sys.stderr)
        return 1
    print(output)
    return 0
