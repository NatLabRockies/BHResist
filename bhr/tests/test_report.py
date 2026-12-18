import json
from dataclasses import asdict
from pathlib import Path

import pytest
from scp import get_fluid

from bhr.borehole import Borehole
from bhr.report import SingleUNetwork

EXAMPLES = Path(__file__).parents[1] / "examples"


@pytest.mark.parametrize(
    ("filename", "arrangement", "uhf", "ubwt"),
    [
        ("single-u.json", None, 0.1177584334, 0.1176504483),
        ("double-u.json", "DIAGONAL", 0.0941169175, 0.0929435888),
        ("double-u.json", "ADJACENT", 0.0879232262, 0.0873151383),
        ("coaxial.json", None, 0.1373922376, 0.1433947567),
    ],
)
@pytest.mark.parametrize("boundary", ["uniform_heat_flux", "uniform_borehole_wall_temp"])
def test_report(filename, arrangement, uhf, ubwt, boundary):
    inputs = json.loads((EXAMPLES / filename).read_text())
    inputs["boundary_condition"] = boundary
    if arrangement:
        inputs["double_u_tube"]["pipe_inlet_arrangement"] = arrangement
    bh = Borehole()
    bh.init_from_dict(inputs)
    fluid = get_fluid(inputs["fluid_type"], concentration=inputs["fluid_concentration"])

    for flow, temperature in [(0.5, 20), (0.1, 5), (0.8, 30)]:
        report = bh.calc_resistance_report(flow, temperature)
        terms = report.contributions
        circuit_flow = flow / 2 if arrangement else flow
        assert report.temperature_c == temperature
        assert report.mass_flow_rate_kg_s == flow
        assert report.circuit_mass_flow_rate_kg_s == circuit_flow
        assert report.network.flow_parameter == pytest.approx(inputs["length"] / (fluid.cp(temperature) * circuit_flow))
        assert report.totals.effective == bh.calc_bh_resist(flow, temperature)
        if flow == 0.5:
            expected = uhf if boundary == "uniform_heat_flux" else ubwt
            assert report.totals.effective == pytest.approx(expected)
        assert sum(asdict(terms).values()) == pytest.approx(report.totals.effective)
        assert terms.grout + terms.convection + terms.pipe_conduction == pytest.approx(report.totals.local)

        data = report.to_dict()
        if filename == "coaxial.json":
            assert "per_leg" not in data
            coax = data["coaxial"]
            assert terms.convection == coax["annulus_outer_convection"]
            assert terms.pipe_conduction == coax["outer_pipe_conduction"] == bh.calc_pipe_cond_resist()
            assert coax["outer_fluid_pipe"] == bh.calc_fluid_pipe_resist(flow, temperature)
            assert coax["annulus_convection_sum"] == bh.calc_fluid_resist(flow, temperature)
            assert coax["outer_fluid_pipe"] + terms.grout == pytest.approx(report.totals.local)
            internal = coax["inner_fluid_convection"] + coax["inner_pipe_conduction"] + coax["annulus_inner_convection"]
            assert internal == pytest.approx(report.network.internal)
            assert coax["series"] == pytest.approx(internal + report.totals.local)
        else:
            assert "coaxial" not in data
            leg = report.per_leg
            legs = 4 if arrangement else 2
            assert leg.convection == bh.calc_fluid_resist(flow, temperature) == terms.convection * legs
            assert leg.pipe_conduction == bh.calc_pipe_cond_resist() == terms.pipe_conduction * legs
            assert leg.fluid_pipe == bh.calc_fluid_pipe_resist(flow, temperature)
            assert terms.grout == pytest.approx(report.totals.local - leg.fluid_pipe / legs)
            if arrangement:
                assert "direct_coupling" not in data["network"]
                assert report.network.internal == bh._bh.calc_internal_resist(circuit_flow, temperature)
            else:
                assert isinstance(report.network, SingleUNetwork)
                assert report.network.leg_to_wall == 2 * report.totals.local
                assert report.network.direct_coupling == bh._bh.calc_direct_coupling_resistance(flow, temperature)[0]
                assert report.network.internal == bh._bh.calc_total_internal_bh_resistance(flow, temperature)


def test_report_requires_initialized_borehole():
    with pytest.raises(TypeError, match="not initialized"):
        Borehole().calc_resistance_report(0.5, 20)


def test_report_tracks_replacement_fluid():
    borehole = Borehole()
    borehole.init_from_dict(json.loads((EXAMPLES / "single-u.json").read_text()))
    initial = borehole.calc_resistance_report(0.5, 20)
    borehole.set_fluid(get_fluid("user_defined", viscosity=0.002, density=1050, specific_heat=3200, conductivity=0.42))
    updated = borehole.calc_resistance_report(0.5, 20)
    assert updated.network.flow_parameter == 200 / (0.5 * 3200)
    assert initial.contributions.convection != updated.contributions.convection
