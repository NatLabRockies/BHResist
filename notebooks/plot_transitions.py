# /// script
# requires-python = ">=3.12"
# dependencies = ["matplotlib==3.11.2", "pygfunction==2.3.1", "SecondaryCoolantProps==1.6"]
# ///
"""Run `uv run --script notebooks/plot_transitions.py` to rebuild the figures and data."""

import json
import subprocess
import sys
from math import pi
from pathlib import Path
from tempfile import TemporaryDirectory

import matplotlib as mpl
import matplotlib.pyplot as plt
import numpy as np
import pygfunction as gt
from matplotlib.backends.backend_pdf import PdfPages
from matplotlib.lines import Line2D
from matplotlib.patches import Patch
from matplotlib.ticker import MaxNLocator, StrMethodFormatter
from scp import get_fluid

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "build" / "transition-plots"
BASE = "73e69008357786f0096a70bf4bf3256c939cd70c"
TEMP = 20.0
CASES = {"single-u": (2000, 4000), "coaxial": (2300, 10000)}
EXTENTS = {"single-u": (1500, 4500), "coaxial": (1500, 11000)}
ZOOMS = {"single-u": (12, 1), "coaxial": (75, 24)}
EPS = 1e-6


def grid(name):
    """Include both one-sided limits, even for jumps smaller than the plotting step."""
    start, end = EXTENTS[name]
    points = [np.linspace(start, end, 951)]
    for edge, width in zip(CASES[name], ZOOMS[name], strict=True):
        points.append(np.linspace(edge - width, edge + width, 81))
    for edge in {*CASES[name], 2300, 4000}:
        points.append([edge - EPS, edge, edge + EPS])
    return np.unique(np.concatenate(points))


def inputs(name):
    config = json.loads((ROOT / "bhr" / "examples" / f"{name}.json").read_text())
    # Match pygfunction's one-segment effective borehole resistance.
    config["boundary_condition"] = "uniform_borehole_wall_temp"
    return config


def sample_bhr():
    from bhr.borehole import Borehole  # noqa: PLC0415 - select the source tree before importing

    result = {}
    for name in CASES:
        borehole = Borehole()
        borehole.init_from_dict(inputs(name))
        coax = name == "coaxial"
        model = borehole._bh
        re_per_kg_s = (model.re_annulus if coax else model.mdot_to_re)(1.0, TEMP)
        rows = []
        for re in grid(name):
            flow = float(re / re_per_kg_s)
            report = borehole.calc_resistance_report(flow, TEMP)
            hydraulics = report.hydraulics
            pressure = hydraulics.pressure_loss_kpa
            channel = hydraulics.annulus_pressure_loss_kpa if coax else pressure
            film = report.coaxial.annulus_outer_convection if coax else report.per_leg.convection
            rows.append((flow, pressure, channel, report.totals.effective, film))
        result[name] = rows
    return result


def sample_before():
    # Import the original package from a zip in a separate interpreter. This leaves
    # the checkout intact and isolates the two versions of the same Python modules.
    with TemporaryDirectory() as tmp:
        archive = Path(tmp) / "before.zip"
        subprocess.run(  # noqa: S603 - fixed git command and revision
            ["git", "archive", "--format=zip", "-o", archive, BASE, "bhr"],  # noqa: S607
            cwd=ROOT,
            check=True,
        )
        return json.loads(subprocess.check_output([sys.executable, __file__, "--sample", archive]))  # noqa: S603


def sample_pygfunction(name, flows):
    cfg = inputs(name)
    fluid = get_fluid(cfg["fluid_type"], concentration=cfg["fluid_concentration"])
    mu, rho, k, cp = (prop(TEMP) for prop in (fluid.mu, fluid.rho, fluid.k, fluid.cp))
    properties = mu, rho, k, cp, 0.0  # smooth pipe
    length = cfg["length"]
    bore = gt.boreholes.Borehole(length, 0.0, cfg["borehole_diameter"] / 2, 0.0, 0.0)
    ground = bore, cfg["soil_conductivity"], cfg["grout_conductivity"]
    pipe = cfg[cfg["borehole_type"]]
    coax = name == "coaxial"

    def radii(prefix):
        outer = pipe[prefix + "pipe_outer_diameter"] / 2
        inner = outer * (1 - 2 / pipe[prefix + "pipe_dimension_ratio"])
        wall = gt.pipes.conduction_thermal_resistance_circular_pipe(inner, outer, pipe[prefix + "pipe_conductivity"])
        return inner, outer, wall

    ri, ro, wall = radii("inner_" if coax else "")
    if coax:
        outer_ri, outer_ro, outer_wall = radii("outer_")
    else:
        offset = pipe["shank_space"]
        positions = [(-offset, 0.0), (offset, 0.0)]

    rows = []
    for flow in flows:
        h = gt.pipes.convective_heat_transfer_coefficient_circular_pipe(flow, ri, *properties)
        film = 1 / (2 * pi * ri * h)
        # Bypass the 2.3.1 approximate cache for nearly identical R_fp at the zoom points.
        gt.pipes._thermal_resistances_dict["pos"] = None
        if coax:
            hi, ho = gt.pipes.convective_heat_transfer_coefficient_concentric_annulus(flow, ro, outer_ri, *properties)
            internal = film + wall + 1 / (2 * pi * ro * hi)
            film = 1 / (2 * pi * outer_ri * ho)
            model = gt.pipes.Coaxial(
                (0.0, 0.0),
                np.array([ri, outer_ri]),
                np.array([ro, outer_ro]),
                *ground,
                internal,
                film + outer_wall,
                J=1,
            )
            # pygfunction has no annulus pressure model.
            pressure = np.nan
            re = 4 * flow / (pi * mu * 2 * (ro + outer_ri))
        else:
            model = gt.pipes.SingleUTube(positions, ri, ro, *ground, film + wall, J=1)
            factor = gt.pipes.fluid_friction_factor_circular_pipe(flow, ri, mu, rho, 0.0)
            velocity = flow / (rho * pi * ri**2)
            pressure = factor * (2 * length / (2 * ri)) * rho * velocity**2 / 2 / 1000
            re = 4 * flow / (pi * mu * 2 * ri)
        effective = model.effective_borehole_thermal_resistance(flow, cp)
        rows.append((re, pressure, effective, film))
    return np.asarray(rows).T


def compare():
    before, after = sample_before(), sample_bhr()
    data = {}
    for name in CASES:
        old = np.asarray(before[name]).T
        new = np.asarray(after[name]).T
        np.testing.assert_allclose(old[:3], new[:3], rtol=1e-13, atol=0)
        x = grid(name)
        ref = sample_pygfunction(name, new[0])
        np.testing.assert_allclose(x, ref[0], rtol=1e-13)
        values = {"re": x, "flow_kg_s": new[0]}
        for label, series in (("before", old), ("after", new)):
            values[f"{label}_pressure_kPa"] = series[1]
            if name == "coaxial":
                values[f"{label}_annulus_kPa"] = series[2]
            values[f"{label}_effective_mK_W"] = series[3]
            values[f"{label}_film_mK_W"] = series[4]
        if name == "single-u":
            values["pygfunction_pressure_kPa"] = ref[1]
        values["pygfunction_effective_mK_W"] = ref[2]
        values["pygfunction_film_mK_W"] = ref[3]
        table = np.column_stack(list(values.values()))
        assert np.isfinite(table).all()
        np.savetxt(OUTPUT / f"{name}.csv", table, header=",".join(values), delimiter=",", comments="", fmt="%.15g")
        data[name] = values
        print(f"{name} • {len(x)} samples • max pressure difference {np.max(np.abs(old[1] - new[1])):.2g} kPa")
    return data


INK, GRAY, SHADE = "#172F42", "#485F70", "#E9F3F6"
TEAL, RUST, VIOLET = "#00756F", "#C04C10", "#6545A1"
STYLES = {
    "after": {"color": TEAL, "lw": 2.6},
    "before": {"color": RUST, "lw": 1.9, "ls": (0, (4.0, 2.3))},
    "pygfunction": {"color": VIOLET, "lw": 2.1, "ls": (0, (0.9, 2.4)), "dash_capstyle": "round"},
}
TITLES = {"single-u": "Single U-tube", "coaxial": "Coaxial borehole"}
X_LABEL = {"single-u": "Pipe Reynolds number", "coaxial": "Annulus Reynolds number"}
TICKS = {"single-u": [1500, 2000, 2500, 3000, 3500, 4000, 4500], "coaxial": [2300, 4000, 6000, 8000, 10000]}
RB = r"Effective resistance $R_b^*$ (m·K/W)"
DP = "Pressure loss (kPa)"


def page(title, subtitle, keys, band, notes):
    fig, axes = plt.subplots(2, 2, figsize=(12.5, 8.6))
    fig.subplots_adjust(left=0.104, bottom=0.16, right=0.968, top=0.784, hspace=0.51, wspace=0.30)
    fig.text(0.045, 0.933, title, fontsize=21, weight="bold")
    fig.text(0.045, 0.892, subtitle, fontsize=11.5, color=GRAY)
    handles = [Line2D([], [], label=label, **STYLES[key]) for key, label in keys.items()]
    if band:
        handles.append(Patch(facecolor=SHADE, label=band))
    fig.legend(
        handles=handles,
        loc="center left",
        bbox_to_anchor=(0.035, 0.847),
        frameon=False,
        handlelength=3.0,
        ncols=len(handles),
        columnspacing=2.2,
        fontsize=10.5,
    )
    for ax in axes.flat:
        ax.set_axisbelow(True)
        ax.grid(axis="y", color="#D3DEE4", linewidth=0.75)
        ax.tick_params(length=0, pad=6)
        ax.yaxis.set_major_locator(MaxNLocator(5))
        ax.xaxis.set_major_formatter(StrMethodFormatter("{x:,.0f}"))
        ax.margins(y=0.1)
    for y, line in zip((0.064, 0.032), notes, strict=True):
        fig.text(0.045, y, line, color=GRAY, fontsize=10)
    return fig, axes


def panel(ax, title, ylabel, xlim, ticks, span=None):
    ax.set_title(title, loc="left", pad=10, weight="bold", fontsize=12)
    ax.set_ylabel(ylabel, labelpad=8)
    ax.set_xticks(ticks)
    ax.set_xlim(xlim)
    if span:
        ax.axvspan(*span, color=SHADE, lw=0, zorder=-2)
        for bound in span:
            ax.axvline(bound, color="#A3BBC8", lw=0.9, zorder=-1)


def draw(ax, x, y, key, breaks=(), *, slope=False):
    """Split at true discontinuities so neither lines nor finite differences bridge a step."""
    groups = np.split(np.arange(x.size), np.searchsorted(x, breaks))
    for group in groups:
        keep = group[~np.isin(x[group], breaks)]
        xs, ys = x[keep], y[keep]
        if slope:
            ys = np.diff(ys) / np.diff(xs) * 1000
            xs = (xs[1:] + xs[:-1]) / 2
        ax.plot(xs, ys, **STYLES[key])
    if not slope:
        for edge in breaks:
            i = np.searchsorted(x, edge)
            if ax.get_xlim()[0] < edge < ax.get_xlim()[1]:
                color = STYLES[key]["color"]
                ax.plot([edge, edge], y[[i - 1, i + 1]], color=color, lw=1.1, ls=":")
                for j, fill in ((i - 1, "white"), (i + 1, color)):
                    ax.plot(edge, y[j], "o", ms=5, color=color, mfc=fill, zorder=4)


FULL_KEY = {"before": f"Before · main {BASE[:7]}", "after": "After · C¹ patch", "pygfunction": "pygfunction 2.3.1"}
PRESSURE_KEY = {"after": "BHResist · before and after", "pygfunction": "From pygfunction friction factor"}
SETUP = "200 m boreholes   /   20% propylene glycol at 20 °C   /   Smooth pipes   /   Uniform borehole wall temperature"


def overview(data):
    fig, axes = page(
        "Borehole resistance and pressure loss through transition",
        SETUP,
        FULL_KEY,
        "BHResist thermal transition",
        (
            "Pressure loss is unchanged. The U-tube reference uses Darcy-Weisbach with pygfunction's friction factor.",
            "Coaxial loss includes both channels. pygfunction has no annulus pressure model. Fittings are excluded.",
        ),
    )
    for col, (name, d) in enumerate(data.items()):
        top, bottom = axes[:, col]
        x = d["re"]
        low, high = CASES[name]
        title = f"{TITLES[name]}   /   Re {low:,} to {high:,}"
        panel(top, title, RB, EXTENTS[name], TICKS[name], CASES[name])
        for key in STYLES:
            draw(top, x, d[f"{key}_effective_mK_W"], key, CASES[name] if key == "before" else ())
        panel(bottom, TITLES[name] + "   /   total pressure loss", DP, EXTENTS[name], TICKS[name])
        bottom.set_xlabel(X_LABEL[name], labelpad=6)
        draw(bottom, x, d["after_pressure_kPa"], "after")
        bottom.set_ylim(bottom=0)
        if name == "single-u":
            ref = d["pygfunction_pressure_kPa"]
            draw(bottom, x, ref, "pygfunction", [2300])
            i = np.searchsorted(x, 2300)
            step = ref[i + 1] - ref[i - 1]
            bottom.annotate(
                f"pygfunction\n+{step:.2f} kPa at Re 2,300",
                xy=(2300, ref[i + 1]),
                xytext=(1680, 26),
                color=VIOLET,
                arrowprops={"arrowstyle": "->", "color": VIOLET},
            )
        else:
            bottom.text(0.05, 0.74, "BHResist only\nBefore and after coincide", transform=bottom.transAxes, color=TEAL)
            i = np.searchsorted(x, low)
            drop_center = d["before_effective_mK_W"][[i - 1, i + 1]].mean()
            top.annotate(
                "Previous drop at Re 2,300",
                xy=(low, drop_center),
                xytext=(3950, 0.154),
                color=RUST,
                arrowprops={"arrowstyle": "->", "color": RUST},
            )
    return fig


def closeups(data):
    fig, axes = page(
        "The patch removes all four jumps in effective resistance",
        "Each panel magnifies one BHResist boundary. The vertical scales differ to reveal the smaller steps.",
        {k: FULL_KEY[k] for k in ("before", "after")},
        "Inside the transition",
        ("Open and filled circles mark the old left and right limits. Drops are relative to the left limit.", SETUP),
    )
    for row, (name, d) in enumerate(data.items()):
        x = d["re"]
        for col, edge in enumerate(CASES[name]):
            ax = axes[row, col]
            width = ZOOMS[name][col]
            xlim = (edge - width, edge + width)
            ticks = np.linspace(*xlim, 5)
            panel(ax, f"{TITLES[name]}   /   Re {edge:,}", RB, xlim, ticks, CASES[name])
            if width == 1:
                ax.xaxis.set_major_formatter(StrMethodFormatter("{x:,.1f}"))
            elif width == 75:
                ax.set_xticks([2250, 2300, 2350])
            ax.set_xlabel(X_LABEL[name], labelpad=5)
            ax.yaxis.set_major_formatter(StrMethodFormatter("{x:.5f}" if col == 0 else "{x:.6f}"))
            mask = (x >= xlim[0]) & (x <= xlim[1])
            old, new = d["before_effective_mK_W"][mask], d["after_effective_mK_W"][mask]
            draw(ax, x[mask], new, "after")
            draw(ax, x[mask], old, "before", [edge])
            i = np.searchsorted(x[mask], edge)
            drop = (1 - old[i + 1] / old[i - 1]) * 100
            ax.text(0.04, 0.09, f"Old drop   {drop:.3g}%", transform=ax.transAxes, color=RUST, weight="bold")
    return fig


def convection(data):
    fig, axes = page(
        "Convection resistance and its slope",
        "The C¹ patch matches the slope at both ends. pygfunction transitions from Re 2,300 to 4,000.",
        FULL_KEY,
        "BHResist thermal transition",
        (
            "The coaxial curve shows heat transfer from the annular fluid to the outer pipe.",
            "Slopes use adjacent samples. Lines stop at jumps and corners, where the derivative is undefined.",
        ),
    )
    for col, (name, d) in enumerate(data.items()):
        label = ("Single U-tube   /   one leg", "Coaxial annulus   /   outer wall")[col]
        for row, ax in enumerate(axes[:, col]):
            ylabel = ("Convection (m·K/W)", "Slope (m·K/W per 1,000 Re)")[row]
            panel(
                ax,
                label if not row else "Change in convection resistance",
                ylabel,
                EXTENTS[name],
                TICKS[name],
                CASES[name],
            )
            for key in STYLES:
                edges = CASES[name] if key == "before" else ()
                if row and key == "pygfunction":
                    edges = (2300, 4000)
                draw(ax, d["re"], d[f"{key}_film_mK_W"], key, edges, slope=bool(row))
        axes[1, col].set_xlabel(X_LABEL[name], labelpad=6)
    return fig


def hydraulics(data):
    from bhr.coaxial_borehole import _annulus_reynolds_factor  # noqa: PLC0415

    cfg = inputs("coaxial")["coaxial"]
    diameter = cfg["outer_pipe_outer_diameter"] * (1 - 2 / cfg["outer_pipe_dimension_ratio"])
    factor = _annulus_reynolds_factor(cfg["inner_pipe_outer_diameter"], diameter)
    fig, axes = page(
        "Pressure loss through the friction transition",
        "The pressure calculation already uses smooth joins. Both BHResist versions give the same values and slopes.",
        PRESSURE_KEY,
        "BHResist friction transition",
        (
            f"The annulus friction factor uses {factor:.4f} times the Reynolds number based on hydraulic diameter.",
            "The U-tube reference uses Darcy-Weisbach. Its slope is undefined at the friction factor jump at Re 2,300.",
        ),
    )
    for col, (name, d) in enumerate(data.items()):
        scale = (1.0, factor)[col]
        limits = (2000 / scale, 4000 / scale)
        xlim = (1500, 4500) if col == 0 else (2200, 6800)
        ticks = TICKS[name] if col == 0 else [2500, 3000, 4000, 5000, 6000, 6500]
        field = ("after_pressure_kPa", "after_annulus_kPa")[col]
        title = ("Single U-tube   /   400 m of straight pipe", "Coaxial   /   200 m of annulus only")[col]
        x = d["re"]
        mask = (x >= xlim[0]) & (x <= xlim[1])
        for row, ax in enumerate(axes[:, col]):
            panel(
                ax,
                title if not row else "Change in pressure loss",
                DP if not row else "Slope (kPa per 1,000 Re)",
                xlim,
                ticks,
                limits,
            )
            draw(ax, x[mask], d[field][mask], "after", slope=bool(row))
            if not col:
                draw(ax, x, d["pygfunction_pressure_kPa"], "pygfunction", [2300], slope=bool(row))
            ax.set_ylim(bottom=0)
        axes[0, col].text(
            0.27, 0.84, f"Re {limits[0]:,.0f} to {limits[1]:,.0f}", color=TEAL, transform=axes[0, col].transAxes
        )
        axes[1, col].set_xlabel(X_LABEL[name], labelpad=6)
    return fig


def render(data):
    mpl.rcParams.update(
        {
            "font.size": 10,
            "text.color": INK,
            "axes.labelcolor": INK,
            "axes.titlecolor": INK,
            "xtick.color": GRAY,
            "ytick.color": GRAY,
            "axes.edgecolor": "#9CB1BC",
            "axes.spines.top": False,
            "axes.spines.right": False,
            "pdf.fonttype": 42,
            "path.simplify": False,
        }
    )
    with PdfPages(OUTPUT / "transitions.pdf") as pdf:
        for make_figure in (overview, closeups, convection, hydraulics):
            fig = make_figure(data)
            pdf.savefig(fig)
            fig.savefig(OUTPUT / f"{make_figure.__name__}.png", dpi=160)
            plt.close(fig)


if __name__ == "__main__":
    if sys.argv[1:2] == ["--sample"]:
        sys.path.insert(0, sys.argv[2])
        print(json.dumps(sample_bhr()))
    else:
        sys.path.insert(0, str(ROOT))
        OUTPUT.mkdir(parents=True, exist_ok=True)
        render(compare())
