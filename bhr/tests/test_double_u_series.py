"""Double U-tubes with the two U-tubes connected in series."""

from dataclasses import asdict

import pytest
from scp import get_fluid

from bhr.borehole import Borehole
from bhr.double_u_borehole import DoubleUTube
from bhr.enums import DoubleUFlowConfiguration, DoubleUPipeInletArrangement
from bhr.report import SeriesDoubleUNetwork

# GHEDesigner's demonstration pipe: 42.16 mm outside and 34.04 mm inside diameter, 18.56 mm between pipe walls
# across the borehole center (GHEDesigner shank spacing), so 30.36 mm from the borehole center to each pipe center.
PIPE_OUTER_DIAMETER = 0.04216
PIPE_INNER_DIAMETER = 0.03404
SHANK_SPACE = 0.01856 / 2 + PIPE_OUTER_DIAMETER / 2
DIMENSION_RATIO = PIPE_OUTER_DIAMETER / ((PIPE_OUTER_DIAMETER - PIPE_INNER_DIAMETER) / 2)


def double_u(borehole_radius, length, fluid, arrangement="ADJACENT", **kwargs):
    return DoubleUTube(
        2 * borehole_radius,
        PIPE_OUTER_DIAMETER,
        DIMENSION_RATIO,
        length,
        SHANK_SPACE,
        0.4,
        arrangement,
        1.0,
        2.0,
        fluid=fluid,
        **kwargs,
    )


def series_borehole(arrangement="ADJACENT", boundary_condition="UNIFORM_BOREHOLE_WALL_TEMP"):
    bh = Borehole()
    bh.init_double_u_borehole(
        borehole_diameter=0.14,
        pipe_outer_diameter=PIPE_OUTER_DIAMETER,
        pipe_dimension_ratio=DIMENSION_RATIO,
        length=120,
        shank_space=SHANK_SPACE,
        pipe_conductivity=0.4,
        pipe_inlet_arrangement=arrangement,
        grout_conductivity=1.0,
        soil_conductivity=2.0,
        fluid_type="propylene_glycol",
        fluid_concentration=0.3,
        boundary_condition=boundary_condition,
        flow_configuration="SERIES",
    )
    return bh


# Columns: fluid, concentration, mean fluid temperature (°C), total mass flow (kg/s), borehole radius (m),
# length (m), inlet arrangement, BHResist series Rb*, pygfunction 2.3.1 series Rb* (K/(W/m)).
# The pygfunction reference uses MultipleUTube(nPipes=2, config="series", J=1) with GHEDesigner's pipe
# positions (place_pipes), the same soil, grout and pipe properties, and BHResist's fluid-to-pipe resistance at
# the total flow, so only the effective resistance models differ. The remaining difference, about 1e-6, comes
# from the explicit first-order multipole formulas of Claesson and Javed (2019).
PYGFUNCTION_CASES = [
    # Turbulent water in a long borehole: Re 8,200 per leg in parallel, 16,400 in series.
    ("water", 0.0, 15.0, 0.5, 0.07, 200.0, "ADJACENT", 0.12264105029034665, 0.1226413),
    ("water", 0.0, 15.0, 0.3, 0.09, 60.0, "ADJACENT", 0.14995380205559813, 0.1499540),
    # 30% propylene glycol: laminar at half flow (Re 1,700) but transitional at the total flow (Re 3,400).
    ("propylene_glycol", 0.3, 10.0, 0.4, 0.07, 100.0, "ADJACENT", 0.11684310207385681, 0.1168432),
    # Laminar at both flows (Re 630 and 1,260).
    ("propylene_glycol", 0.3, 10.0, 0.15, 0.09, 200.0, "ADJACENT", 0.3073966330643982, 0.3073965),
    # Down legs diagonally opposite: pygfunction positions W, E (down) and S, N (up).
    ("propylene_glycol", 0.3, 10.0, 0.5, 0.07, 150.0, "DIAGONAL", 0.11735487002898166, 0.1173550),
]


@pytest.mark.parametrize(
    ("fluid_name", "concentration", "temperature", "flow", "radius", "length", "arrangement", "pinned", "reference"),
    PYGFUNCTION_CASES,
)
def test_series_effective_resistance_matches_pygfunction(
    fluid_name, concentration, temperature, flow, radius, length, arrangement, pinned, reference
):
    fluid = get_fluid(fluid_name, concentration=concentration)
    bh = double_u(radius, length, fluid, arrangement, flow_configuration="SERIES")
    resistance = bh.calc_effective_bh_resistance_ubwt(flow, temperature)
    assert resistance == pytest.approx(pinned, rel=1e-9)
    assert resistance == pytest.approx(reference, rel=1e-5)


def _matmul(a, b):
    return [[sum(a[i][k] * b[k][j] for k in range(len(b))) for j in range(len(b[0]))] for i in range(len(a))]


def _expm(a):
    """Matrix exponential by scaling and squaring a Taylor series."""
    squarings = 0
    while max(sum(abs(x) for x in row) for row in a) > 0.5:
        a = [[x / 2 for x in row] for row in a]
        squarings += 1
    result = [[float(i == j) for j in range(len(a))] for i in range(len(a))]
    term = result
    for k in range(1, 20):
        term = [[x / k for x in row] for row in _matmul(term, a)]
        result = [[r + t for r, t in zip(rows, terms, strict=True)] for rows, terms in zip(result, term, strict=True)]
    for _ in range(squarings):
        result = _matmul(result, result)
    return result


def four_leg_series_resistance(bh, flow, temperature):
    """Solve the four-leg network of Claesson and Javed (2019), Fig. 3, along the depth by matrix exponential."""
    rb = bh.calc_bh_resist_local(flow, temperature)
    ra_adjacent = bh.calc_internal_resist(flow, temperature, DoubleUPipeInletArrangement.ADJACENT)
    ra_diagonal = bh.calc_internal_resist(flow, temperature, DoubleUPipeInletArrangement.DIAGONAL)
    # Claesson and Javed (2019), Eq. 26
    r1b = 4 * rb
    r12 = 1 / (1 / (2 * ra_diagonal) - 1 / (16 * rb))
    r13 = 1 / (1 / ra_adjacent - 1 / (2 * ra_diagonal) - 1 / (16 * rb))

    # Legs sit at quarter turns 0-3; legs two quarter turns apart are diagonal. The series path visits
    # A (down), B (up), C (down) and D (up).
    adjacent = bh.pipe_inlet_arrangement == DoubleUPipeInletArrangement.ADJACENT
    positions = (0, 2, 1, 3) if adjacent else (0, 1, 2, 3)
    direction = (1, -1, 1, -1)
    capacity_rate = flow * bh.fluid.cp(temperature)
    a = [[0.0] * 4 for _ in range(4)]
    for i in range(4):
        scale = direction[i] * capacity_rate
        for j in range(4):
            if i != j:
                a[i][j] = 1 / (scale * (r13 if abs(positions[i] - positions[j]) == 2 else r12))
                a[i][i] -= a[i][j]
        a[i][i] -= 1 / (scale * r1b)
    e = _expm([[x * bh.bh_length for x in row] for row in a])

    # Temperatures above the wall temperature at the top: A = 1 (inlet), B = C = x (crossover), D = y (outlet).
    # At the bottom, B equals A and D equals C.
    first = [e[1][k] - e[0][k] for k in range(4)]
    second = [e[3][k] - e[2][k] for k in range(4)]
    a11, a12, b1 = first[1] + first[2], first[3], -first[0]
    a21, a22, b2 = second[1] + second[2], second[3], -second[0]
    outlet = (a11 * b2 - a21 * b1) / (a11 * a22 - a12 * a21)
    return bh.bh_length * (1 + outlet) / (2 * capacity_rate * (1 - outlet))


@pytest.mark.parametrize("arrangement", ["ADJACENT", "DIAGONAL"])
@pytest.mark.parametrize(
    ("fluid_name", "concentration", "flow", "length"),
    [
        ("water", 0.0, 0.5, 60.0),
        ("water", 0.0, 0.2, 300.0),
        ("water", 0.0, 0.02, 200.0),
        ("propylene_glycol", 0.3, 0.4, 150.0),
        ("propylene_glycol", 0.3, 0.1, 100.0),
    ],
)
def test_series_closed_form_matches_four_leg_network(fluid_name, concentration, flow, length, arrangement):
    for radius in (0.07, 0.09):
        bh = double_u(
            radius, length, get_fluid(fluid_name, concentration=concentration), arrangement, flow_configuration="SERIES"
        )
        expected = four_leg_series_resistance(bh, flow, 10)
        assert bh.calc_effective_bh_resistance_ubwt(flow, 10) == pytest.approx(expected, rel=1e-9)


def test_series_effective_resistance_limits():
    bh = double_u(0.07, 150, get_fluid("water"), flow_configuration="SERIES")
    # At very high flow the axial terms vanish and Rb* approaches the local resistance.
    assert bh.calc_effective_bh_resistance_ubwt(1e3, 15) == pytest.approx(bh.calc_bh_resist_local(1e3, 15), rel=1e-4)
    # Heat passing between the U-tubes makes series exceed parallel at the same per-leg flow in a long borehole.
    parallel = double_u(0.07, 150, get_fluid("water"))
    assert bh.calc_effective_bh_resistance_ubwt(0.3, 15) > parallel.calc_effective_bh_resistance_ubwt(0.6, 15)


def test_flow_configuration_defaults_to_parallel():
    fluid = get_fluid("propylene_glycol", concentration=0.3)
    default = double_u(0.07, 100, fluid)
    assert default.flow_configuration == DoubleUFlowConfiguration.PARALLEL
    for spelling in ("PARALLEL", "parallel"):
        explicit = double_u(0.07, 100, fluid, flow_configuration=spelling)
        for flow in (0.15, 0.4, 0.8):
            assert explicit.u_tube_mass_flow(flow) == default.u_tube_mass_flow(flow) == flow / 2
            for method in (
                "calc_effective_bh_resistance_uhf",
                "calc_effective_bh_resistance_ubwt",
                "calc_borehole_pressure_loss",
            ):
                assert getattr(explicit, method)(flow, 10) == getattr(default, method)(flow, 10)


def test_flow_configuration_validation():
    fluid = get_fluid("water")
    assert double_u(0.07, 100, fluid, flow_configuration="series").flow_configuration == DoubleUFlowConfiguration.SERIES
    for value in ("cascade", "", None):
        with pytest.raises(ValueError, match=r"flow_configuration.*PARALLEL, SERIES"):
            double_u(0.07, 100, fluid, flow_configuration=value)


def test_internal_resistance_for_either_arrangement():
    fluid = get_fluid("water")
    for arrangement in DoubleUPipeInletArrangement:
        own = double_u(0.07, 100, fluid, arrangement.name).calc_internal_resist(0.4, 15)
        for other in ("ADJACENT", "DIAGONAL"):
            assert double_u(0.07, 100, fluid, other).calc_internal_resist(0.4, 15, arrangement) == own


def test_series_uniform_heat_flux_not_implemented():
    bh = double_u(0.07, 100, get_fluid("water"), flow_configuration="SERIES")
    with pytest.raises(NotImplementedError, match="uniform borehole wall temperature"):
        bh.calc_effective_bh_resistance_uhf(0.5, 15)

    borehole = Borehole()
    with pytest.raises(NotImplementedError, match="UNIFORM_BOREHOLE_WALL_TEMP"):
        borehole.init_double_u_borehole(
            0.14,
            PIPE_OUTER_DIAMETER,
            DIMENSION_RATIO,
            100,
            SHANK_SPACE,
            0.4,
            "ADJACENT",
            1.0,
            2.0,
            "water",
            flow_configuration="SERIES",
        )
    assert borehole._bh is None
    assert borehole._bh_type is None


@pytest.mark.parametrize(
    ("fluid_name", "concentration", "temperature", "flow", "ratio"),
    [
        # Laminar in both configurations: f = 64/Re makes the loss proportional to flow,
        # so twice the flow through twice the pipe costs four times the pressure.
        ("propylene_glycol", 0.3, 10.0, 0.15, 4.0),
        # Turbulent in both
        ("water", 0.0, 15.0, 0.5, 6.6126),
        # Laminar in parallel, transitional in series
        ("propylene_glycol", 0.3, 10.0, 0.4, 8.2965),
    ],
)
def test_series_pressure_loss(fluid_name, concentration, temperature, flow, ratio):
    fluid = get_fluid(fluid_name, concentration=concentration)
    series = double_u(0.07, 127.57, fluid, flow_configuration="SERIES")
    parallel = double_u(0.07, 127.57, fluid)
    # Each U-tube spans both legs; in series the total flow passes through two of them.
    assert series.calc_borehole_pressure_loss(flow, temperature) == 2 * series.pressure_loss(flow, temperature)
    assert parallel.calc_borehole_pressure_loss(flow, temperature) == parallel.pressure_loss(flow / 2, temperature)
    assert series.calc_borehole_pressure_loss(flow, temperature) / parallel.calc_borehole_pressure_loss(
        flow, temperature
    ) == pytest.approx(ratio, abs=5e-5)


def test_borehole_series_uses_total_flow_in_every_leg():
    bh = series_borehole()
    model = bh._bh
    flow, temperature = 0.4, 10
    assert model.u_tube_mass_flow(flow) == flow
    assert bh.calc_bh_resist(flow, temperature) == model.calc_effective_bh_resistance_ubwt(flow, temperature)
    assert bh.calc_fluid_resist(flow, temperature) == model.calc_conv_resist(flow, temperature)
    assert bh.calc_fluid_pipe_resist(flow, temperature) == model.calc_fluid_pipe_resist(flow, temperature)
    assert bh.calc_pressure_loss(flow, temperature) == 2 * model.pressure_loss(flow, temperature)


def test_borehole_series_from_dict():
    inputs = {
        "borehole_type": "double_u_tube",
        "boundary_condition": "uniform_borehole_wall_temp",
        "borehole_diameter": 0.14,
        "length": 120,
        "grout_conductivity": 1.0,
        "soil_conductivity": 2.0,
        "fluid_type": "propylene_glycol",
        "fluid_concentration": 0.3,
        "double_u_tube": {
            "pipe_outer_diameter": PIPE_OUTER_DIAMETER,
            "pipe_dimension_ratio": DIMENSION_RATIO,
            "pipe_conductivity": 0.4,
            "shank_space": SHANK_SPACE,
            "pipe_inlet_arrangement": "DIAGONAL",
            "flow_configuration": "series",
        },
    }
    from_dict = Borehole()
    from_dict.init_from_dict(inputs)
    assert from_dict._bh.flow_configuration == DoubleUFlowConfiguration.SERIES
    assert from_dict.calc_bh_resist(0.4, 10) == series_borehole("DIAGONAL").calc_bh_resist(0.4, 10)


def _pressure_loss_models():
    single = Borehole()
    single.init_single_u_borehole(0.14, 0.042, 11, 100, 0.03, 0.4, 1.2, 2.5, "water")
    parallel = Borehole()
    parallel.init_double_u_borehole(0.14, 0.032, 11, 100, 0.03, 0.4, "ADJACENT", 1.2, 2.5, "water")
    coaxial = Borehole()
    coaxial.init_coaxial_borehole(0.127, 0.114, 17, 0.4, 0.06, 11, 0.4, 200, 1.6, 2.0, "water")
    return single, parallel, series_borehole(), coaxial


@pytest.mark.parametrize("flow", [-0.1, float("-inf"), float("inf"), float("nan")])
def test_borehole_pressure_loss_rejects_invalid_flow(flow):
    for bh in _pressure_loss_models():
        with pytest.raises(ValueError, match="finite and nonnegative"):
            bh.calc_pressure_loss(flow, 20)
        if isinstance(bh._bh, DoubleUTube):
            with pytest.raises(ValueError, match="finite and nonnegative"):
                bh._bh.calc_borehole_pressure_loss(flow, 20)


def test_borehole_pressure_loss_for_every_type():
    single, parallel, series, coaxial = _pressure_loss_models()
    assert single.calc_pressure_loss(0.5, 20) == single._bh.pressure_loss(0.5, 20)
    assert parallel.calc_pressure_loss(0.5, 20) == parallel._bh.pressure_loss(0.25, 20)
    assert series.calc_pressure_loss(0.5, 20) == 2 * series._bh.pressure_loss(0.5, 20)

    expected = coaxial._bh.inner_pipe.pressure_loss(0.5, 20) + coaxial._bh.pressure_loss_annulus(0.5, 20)
    assert coaxial.calc_pressure_loss(0.5, 20) == expected
    assert coaxial.calc_pressure_loss(0.5, 20) == pytest.approx(
        coaxial.calc_resistance_report(0.5, 20).hydraulics.pressure_loss_kpa * 1000
    )
    for bh in (single, parallel, series, coaxial):
        assert bh.calc_pressure_loss(0, 20) == 0

    with pytest.raises(NotImplementedError, match="None not implemented"):
        Borehole().calc_pressure_loss(0.5, 20)


@pytest.mark.parametrize(("arrangement", "other"), [("ADJACENT", "DIAGONAL"), ("DIAGONAL", "ADJACENT")])
def test_series_report(arrangement, other):
    bh = series_borehole(arrangement)
    model = bh._bh
    flow, temperature = 0.4, 10
    report = bh.calc_resistance_report(flow, temperature)
    terms = report.contributions

    assert report.circuit_mass_flow_rate_kg_s == flow
    assert report.hydraulics.reynolds_number == model.mdot_to_re(flow, temperature)
    assert report.hydraulics.pressure_loss_kpa == bh.calc_pressure_loss(flow, temperature) / 1000
    assert report.totals.effective == bh.calc_bh_resist(flow, temperature)
    assert report.totals.local == model.calc_bh_resist_local(flow, temperature)
    assert sum(asdict(terms).values()) == pytest.approx(report.totals.effective)
    assert report.per_leg.fluid_pipe == bh.calc_fluid_pipe_resist(flow, temperature)
    assert terms.convection * 4 == bh.calc_fluid_resist(flow, temperature)

    network = report.network
    assert isinstance(network, SeriesDoubleUNetwork)
    assert network.flow_parameter == 120 / (flow * model.fluid.cp(temperature))
    assert network.internal == model.calc_internal_resist(flow, temperature)
    expected_other = model.calc_internal_resist(flow, temperature, DoubleUPipeInletArrangement[other])
    assert network.other_arrangement_internal == expected_other
    assert report.to_dict()["network"]["other_arrangement_internal"] == expected_other
