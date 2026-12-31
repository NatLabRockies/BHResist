import json
from dataclasses import asdict
from math import inf, nextafter
from pathlib import Path
from unittest.mock import patch

import pytest
from scp import get_fluid

from bhr.borehole import Borehole
from bhr.pipe import Pipe
from bhr.report import (
    CoaxialHydraulics,
    CoaxialNetwork,
    Network,
    ParallelDoubleUNetwork,
    SingleUNetwork,
    UTubeHydraulics,
)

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
        hydraulics = report.hydraulics
        assert data["hydraulics"]["pressure_loss_kpa"] == hydraulics.pressure_loss_kpa
        if filename == "coaxial.json":
            assert isinstance(hydraulics, CoaxialHydraulics)
            inner = bh._bh.inner_pipe
            assert hydraulics.inner_pipe_reynolds_number == inner.mdot_to_re(flow, temperature)
            assert hydraulics.annulus_reynolds_number == bh._bh.re_annulus(flow, temperature)
            assert hydraulics.inner_pipe_pressure_loss_kpa == inner.pressure_loss(flow, temperature) / 1000
            assert hydraulics.annulus_pressure_loss_kpa == bh._bh.pressure_loss_annulus(flow, temperature) / 1000
            assert (
                hydraulics.pressure_loss_kpa
                == hydraulics.inner_pipe_pressure_loss_kpa + hydraulics.annulus_pressure_loss_kpa
            )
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
            assert isinstance(hydraulics, UTubeHydraulics)
            geometry = inputs[inputs["borehole_type"]]
            circuit = Pipe(
                geometry["pipe_outer_diameter"],
                geometry["pipe_dimension_ratio"],
                2 * inputs["length"],
                geometry["pipe_conductivity"],
                fluid=fluid,
            )
            assert hydraulics.reynolds_number == circuit.mdot_to_re(circuit_flow, temperature)
            assert hydraulics.pressure_loss_kpa == circuit.pressure_loss(circuit_flow, temperature) / 1000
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


@pytest.mark.parametrize("boundary", ["uniform_heat_flux", "uniform_borehole_wall_temp"])
def test_single_u_reuses_pipe_and_multipole_calculations(boundary):
    inputs = json.loads((EXAMPLES / "single-u.json").read_text())
    bh = Borehole()
    bh.init_from_dict(inputs | {"boundary_condition": boundary})
    model = bh._bh
    for calculate in (bh.calc_bh_resist, bh.calc_resistance_report, model.calc_direct_coupling_resistance):
        with (
            patch.object(model, "calc_conv_resist", wraps=model.calc_conv_resist) as convection,
            patch.object(model, "calc_cond_resist", wraps=model.calc_cond_resist) as conduction,
            patch.object(model, "_multipole_factor", wraps=model._multipole_factor) as factor,
        ):
            calculate(0.5, 20)
            convection.assert_called_once_with(0.5, 20)
            conduction.assert_called_once_with()
            factor.assert_called_once()


@pytest.mark.parametrize(
    ("configuration", "boundary", "circuit_flow"),
    [
        ("PARALLEL", "uniform_heat_flux", 0.25),
        ("PARALLEL", "uniform_borehole_wall_temp", 0.25),
        ("SERIES", "uniform_borehole_wall_temp", 0.5),
    ],
)
def test_double_u_reuses_pipe_and_multipole_calculations(configuration, boundary, circuit_flow):
    inputs = json.loads((EXAMPLES / "double-u.json").read_text())
    inputs["double_u_tube"]["flow_configuration"] = configuration
    bh = Borehole()
    bh.init_from_dict(inputs | {"boundary_condition": boundary})
    model = bh._bh
    for calculate in (bh.calc_bh_resist, bh.calc_resistance_report):
        with (
            patch.object(model, "calc_conv_resist", wraps=model.calc_conv_resist) as convection,
            patch.object(model, "calc_cond_resist", wraps=model.calc_cond_resist) as conduction,
            patch.object(model, "_b1_from_pipe_resistance", wraps=model._b1_from_pipe_resistance) as b1,
        ):
            calculate(0.5, 20)
            convection.assert_called_once_with(circuit_flow, 20)
            conduction.assert_called_once_with()
            b1.assert_called_once_with(model.pipe_resist)


@pytest.mark.parametrize("boundary", ["uniform_heat_flux", "uniform_borehole_wall_temp"])
def test_coaxial_evaluates_each_passage_once(boundary):
    inputs = json.loads((EXAMPLES / "coaxial.json").read_text())
    bh = Borehole()
    bh.init_from_dict(inputs | {"boundary_condition": boundary})
    model = bh._bh
    pipe = model.inner_pipe
    for calculate, expected_branches in ((bh.calc_bh_resist, 0), (bh.calc_resistance_report, 1)):
        with (
            patch.object(pipe, "calc_conv_resist", wraps=pipe.calc_conv_resist) as inner,
            patch.object(model, "calc_conv_resist_annulus", wraps=model.calc_conv_resist_annulus) as annulus,
            patch.object(model, "calc_branches", wraps=model.calc_branches) as branches,
        ):
            calculate(0.5, 20)
            inner.assert_called_once_with(0.5, 20)
            annulus.assert_called_once_with(0.5, 20)
            assert branches.call_count == expected_branches


@pytest.mark.parametrize(
    ("boundary", "effective"),
    [("uniform_heat_flux", 0.1088916205510458), ("uniform_borehole_wall_temp", 0.1087549836246332)],
)
def test_single_u_report_continuous_at_unit_beta(boundary, effective):
    inputs = json.loads((EXAMPLES / "single-u.json").read_text())
    inputs["boundary_condition"] = boundary
    # The example reaches beta = 1 at this grout conductivity for 0.5 kg/s and 20 °C.
    k_g = 1.8752521120227976
    for conductivity in (nextafter(k_g, 0.0), k_g, nextafter(k_g, inf)):
        bh = Borehole()
        bh.init_from_dict(inputs | {"grout_conductivity": conductivity})
        report = bh.calc_resistance_report(0.5, 20)
        assert report.totals.local == pytest.approx(0.1005071344771769, abs=1e-12)
        assert report.network.internal == pytest.approx(0.4022180914892605, abs=1e-12)
        assert report.totals.effective == pytest.approx(effective, abs=1e-12)


@pytest.mark.parametrize(
    ("filename", "configuration", "network_type"),
    [
        ("double-u.json", None, ParallelDoubleUNetwork),
        ("double-u.json", "PARALLEL", ParallelDoubleUNetwork),
        ("coaxial.json", None, CoaxialNetwork),
    ],
)
def test_network_type_preserves_serialized_fields(filename, configuration, network_type):
    inputs = json.loads((EXAMPLES / filename).read_text())
    if configuration:
        inputs["double_u_tube"]["flow_configuration"] = configuration
    bh = Borehole()
    bh.init_from_dict(inputs)
    report = bh.calc_resistance_report(0.5, 20)

    assert isinstance(report.network, network_type)
    assert isinstance(report.network, Network)
    assert report.to_dict()["network"] == {
        "internal": report.network.internal,
        "flow_parameter": report.network.flow_parameter,
    }


def test_report_requires_initialized_borehole():
    with pytest.raises(TypeError, match="not initialized"):
        Borehole().calc_resistance_report(0.5, 20)


@pytest.mark.parametrize("filename", ["single-u.json", "double-u.json", "coaxial.json"])
def test_report_rejects_invalid_boundary(filename):
    borehole = Borehole()
    borehole.init_from_dict(json.loads((EXAMPLES / filename).read_text()))
    borehole._boundary_condition = None
    with pytest.raises(NotImplementedError, match="Boundary Condition"):
        borehole.calc_resistance_report(0.5, 20)


@pytest.mark.parametrize(
    ("filename", "circuit_flow"), [("single-u.json", 0.5), ("double-u.json", 0.25), ("coaxial.json", 0.5)]
)
def test_report_tracks_replacement_fluid(filename, circuit_flow):
    borehole = Borehole()
    borehole.init_from_dict(json.loads((EXAMPLES / filename).read_text()))
    initial = borehole.calc_resistance_report(0.5, 20)
    borehole.set_fluid(get_fluid("user_defined", viscosity=0.002, density=1050, specific_heat=3200, conductivity=0.42))
    updated = borehole.calc_resistance_report(0.5, 20)
    assert updated.network.flow_parameter == 200 / (circuit_flow * 3200)
    assert updated.totals.effective == borehole.calc_bh_resist(0.5, 20)
    assert updated.totals.local != initial.totals.local
    assert updated.network.internal != initial.network.internal
    assert initial.contributions.convection != updated.contributions.convection
    assert initial.hydraulics != updated.hydraulics
