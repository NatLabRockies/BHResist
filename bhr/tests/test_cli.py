import json
import re
import sys
from io import StringIO
from math import sqrt
from pathlib import Path

import pytest
from scp import get_fluid

from bhr.borehole import Borehole
from bhr.cli import main
from bhr.config import load_config
from bhr.single_u_borehole import SingleUBorehole

EXAMPLES = Path(__file__).parents[1] / "examples"
POINT = ["--temperature", "20", "--mass-flow-rate", "0.5"]


def test_export_and_run_examples(tmp_path, capsys):
    directory = tmp_path / "new" / "examples"
    assert main(["export-examples", str(directory)]) == 0
    paths = [directory / name for name in ("single-u.json", "double-u.json", "coaxial.json")]
    assert capsys.readouterr().out.splitlines() == [str(path) for path in paths]
    for path in paths:
        assert path.read_bytes() == (EXAMPLES / path.name).read_bytes()
        config = json.loads(path.read_text())
        assert main(["report", str(path), *POINT, "--format", "json"]) == 0
        captured = capsys.readouterr()
        assert not captured.err
        data = json.loads(captured.out)
        assert data["configuration"] == config
        assert data["resistance_unit"] == "m·K/W"
        assert data["schema_version"] == 1
        assert data["temperature_c"] == 20
        assert data["mass_flow_rate_kg_s"] == 0.5
        assert sum(data["contributions"].values()) == pytest.approx(data["totals"]["effective"])
        assert main(["report", str(path), *POINT]) == 0
        text = capsys.readouterr().out
        assert f"{data['totals']['effective']:.8f}" in text
        assert "Effective borehole resistance" in text
        if path.name == "double-u.json":
            assert "0.25 kg/s per U-tube" in text
            assert "diagonal inlets" in text
            assert "Fluid convection, 4 legs in parallel" in text
            assert "Pipe conduction, 4 legs in parallel" in text
        elif path.name == "single-u.json":
            assert "Direct coupling" in text
        else:
            assert "Annulus to borehole wall" in text
            assert "Inner fluid to annulus" in text


@pytest.mark.parametrize(
    ("filename", "expected"),
    [
        ("single-u", {"reynolds_number": 11977.52, "pressure_loss_kpa": 194.42729}),
        ("double-u", {"reynolds_number": 5988.76, "pressure_loss_kpa": 59.31559}),
        (
            "coaxial",
            {
                "inner_pipe_reynolds_number": 6388.01,
                "annulus_reynolds_number": 1952.78,
                "inner_pipe_pressure_loss_kpa": 5.02074,
                "annulus_pressure_loss_kpa": 1.13363,
                "pressure_loss_kpa": 6.15437,
            },
        ),
    ],
)
def test_hydraulic_output(filename, expected, capsys):
    args = ["report", str(EXAMPLES / f"{filename}.json"), *POINT]
    assert main([*args, "--format", "json"]) == 0
    hydraulics = json.loads(capsys.readouterr().out)["hydraulics"]
    assert hydraulics.keys() == expected.keys()
    for name, value in expected.items():
        assert round(hydraulics[name], 5 if name.endswith("_kpa") else 2) == value
    assert main(args) == 0
    text = " ".join(capsys.readouterr().out.split())
    assert f"Total pressure loss (kPa) {hydraulics['pressure_loss_kpa']:.5f}" in text
    if filename == "coaxial":
        for passage in ("inner pipe", "annulus"):
            key = passage.replace(" ", "_")
            assert f"{passage.capitalize()} Reynolds number {hydraulics[key + '_reynolds_number']:.2f}" in text
            assert f"{passage.capitalize()} pressure loss (kPa) {hydraulics[key + '_pressure_loss_kpa']:.5f}" in text
    else:
        assert f"Reynolds number per U-tube {hydraulics['reynolds_number']:.2f}" in text


def test_export_refuses_collision_before_writing(tmp_path, capsys):
    existing = tmp_path / "coaxial.json"
    existing.write_text("local edits")
    with pytest.raises(SystemExit) as error:
        main(["export-examples", str(tmp_path)])
    assert error.value.code == 2
    assert "already exists" in capsys.readouterr().err
    assert existing.read_text() == "local edits"
    assert list(tmp_path.iterdir()) == [existing]


def test_stdin_defaults(monkeypatch, capsys):
    source = json.loads((EXAMPLES / "double-u.json").read_text())
    source.pop("boundary_condition")
    source.pop("fluid_concentration")
    source["fluid_type"] = "WATER"
    source["double_u_tube"]["pipe_inlet_arrangement"] = "adjacent"
    monkeypatch.setattr(sys, "stdin", StringIO(json.dumps(source)))
    assert main(["report", "-", *POINT, "--format", "json"]) == 0
    config = json.loads(capsys.readouterr().out)["configuration"]
    assert config["boundary_condition"] == "uniform_heat_flux"
    assert config["fluid_type"] == "water"
    assert config["fluid_concentration"] == 0
    assert config["double_u_tube"]["pipe_inlet_arrangement"] == "ADJACENT"


@pytest.mark.parametrize("command", [[], ["export-examples"], ["report"]])
def test_help(command, capsys):
    with pytest.raises(SystemExit) as error:
        main([*command, "--help"])
    assert error.value.code == 0
    assert "bhresist" in capsys.readouterr().out


@pytest.mark.parametrize(
    ("filename", "field", "value"),
    [
        ("single-u", "borehole_type", "other"),
        ("single-u", "boundary_condition", "other"),
        ("single-u", "fluid_type", "user_defined"),
        ("single-u", "fluid_type", "water"),
        ("single-u", "fluid_concentration", 20),
        ("single-u", "fluid_concentration", True),
        ("single-u", "soil_conductivity", False),
        ("single-u", "grout_conductivity", 0),
        ("single-u", "length", float("nan")),
        ("single-u", "coaxial", {}),
        ("single-u", "single_u_tube", []),
        ("single-u", "single_u_tube.pipe_dimension_ratio", 2),
        ("single-u", "single_u_tube.shank_space", 0.01),
        ("double-u", "double_u_tube.shank_space", 0.02),
        ("double-u", "double_u_tube.shank_space", 0.1),
        ("double-u", "double_u_tube.pipe_inlet_arrangement", "unknown"),
        ("coaxial", "coaxial.outer_pipe_outer_diameter", 0.2),
        ("coaxial", "coaxial.inner_pipe_outer_diameter", 0.11),
    ],
)
def test_invalid_config(filename, field, value, monkeypatch, capsys):
    source = json.loads((EXAMPLES / f"{filename}.json").read_text())
    parent, _, key = field.rpartition(".")
    target = source[parent] if parent else source
    target[key] = value
    monkeypatch.setattr(sys, "stdin", StringIO(json.dumps(source)))
    with pytest.raises(SystemExit) as error:
        main(["report", "-", *POINT])
    assert error.value.code == 2
    captured = capsys.readouterr()
    assert not captured.out
    assert ("fluid_concentration" if value == "water" else key) in captured.err


@pytest.mark.parametrize(
    ("filename", "spacing"),
    [("single-u", 0.020), ("single-u", 0.055), ("double-u", 0.040 / sqrt(2)), ("double-u", 0.055)],
)
def test_report_at_pipe_contact(filename, spacing, monkeypatch, capsys):
    config = json.loads((EXAMPLES / f"{filename}.json").read_text())
    config["borehole_diameter"] = 0.150
    config[config["borehole_type"]].update(pipe_outer_diameter=0.040, shank_space=spacing)
    monkeypatch.setattr(sys, "stdin", StringIO(json.dumps(config)))
    assert main(["report", "-", *POINT, "--format", "json"]) == 0
    result = json.loads(capsys.readouterr().out)
    bh = Borehole()
    bh.init_from_dict(config)
    assert result["totals"]["effective"] == pytest.approx(bh.calc_bh_resist(0.5, 20))


def test_closed_annulus_is_input_error(monkeypatch, capsys):
    config = json.loads((EXAMPLES / "coaxial.json").read_text())
    # A 68 mm DR-17 pipe has a 60 mm ID, even if floating-point arithmetic rounds it up.
    config["coaxial"].update(
        outer_pipe_outer_diameter=0.068, outer_pipe_dimension_ratio=17, inner_pipe_outer_diameter=0.060
    )
    monkeypatch.setattr(sys, "stdin", StringIO(json.dumps(config)))
    with pytest.raises(SystemExit) as error:
        main(["report", "-", *POINT])
    assert error.value.code == 2
    captured = capsys.readouterr()
    assert not captured.out
    assert "inner_pipe_outer_diameter must be smaller than outer_pipe_inner_diameter (0.06 m)" in captured.err
    assert "open annulus" in captured.err
    assert "shank_space" not in captured.err


def test_config_requires_json_objects():
    with pytest.raises(TypeError, match="Configuration must be a JSON object"):
        load_config("[]")
    config = json.loads((EXAMPLES / "single-u.json").read_text())
    config["single_u_tube"] = []
    with pytest.raises(TypeError, match="single_u_tube must be a JSON object"):
        load_config(json.dumps(config))


@pytest.mark.parametrize(
    ("source", "message"),
    [
        ("{", "line 1"),
        ("[]", "JSON object"),
        ('{"a": 0, "a": 0}', "Duplicate field"),
        ('{"borehole_type":"coaxial"}', "Missing field"),
    ],
)
def test_bad_json(source, message, monkeypatch, capsys):
    monkeypatch.setattr(sys, "stdin", StringIO(source))
    with pytest.raises(SystemExit) as error:
        main(["report", "-", *POINT])
    assert error.value.code == 2
    assert message in capsys.readouterr().err


@pytest.mark.parametrize(
    ("flag", "value"),
    [("--mass-flow-rate", "0"), ("--mass-flow-rate", "inf"), ("--temperature", "nan"), ("--temperature", "-100")],
)
def test_invalid_operating_point(flag, value, capsys):
    with pytest.raises(SystemExit) as error:
        main(["report", str(EXAMPLES / "single-u.json"), *POINT, flag, value])
    assert error.value.code == 2
    captured = capsys.readouterr()
    assert not captured.out
    assert flag.removeprefix("--").replace("-", " ") in captured.err


def test_reported_temperature_limits_are_accepted(tmp_path, capsys):
    config = json.loads((EXAMPLES / "single-u.json").read_text())
    config.update(fluid_type="ethyl_alcohol", fluid_concentration=0.2)
    path = tmp_path / "alcohol.json"
    path.write_text(json.dumps(config), encoding="utf-8")
    args = ["report", str(path), "--mass-flow-rate", "0.5", "--temperature"]
    with pytest.raises(SystemExit) as error:
        main([*args, "-20"])
    assert error.value.code == 2
    limits = re.search(r"between (\S+) and (\S+) °C", capsys.readouterr().err)
    assert limits
    fluid = get_fluid("ethyl_alcohol", concentration=0.2)
    assert tuple(map(float, limits.groups())) == (fluid.t_min, fluid.t_max)
    for limit in limits.groups():
        assert main([*args, limit]) == 0


def test_text_wall_temperature(monkeypatch, capsys):
    config = json.loads((EXAMPLES / "double-u.json").read_text())
    config["boundary_condition"] = "UNIFORM_BOREHOLE_WALL_TEMP"
    config["double_u_tube"]["pipe_inlet_arrangement"] = "ADJACENT"
    monkeypatch.setattr(sys, "stdin", StringIO(json.dumps(config)))
    assert main(["report", "-", *POINT]) == 0
    text = capsys.readouterr().out
    assert "adjacent inlets, uniform borehole wall temperature" in text
    assert "0.08731514" in text


def test_undefined_coupling(monkeypatch, capsys):
    monkeypatch.setattr(SingleUBorehole, "calc_local_bh_resistance", lambda *_: 0.1)
    monkeypatch.setattr(SingleUBorehole, "calc_total_internal_bh_resistance", lambda *_: 0.4)
    assert main(["report", str(EXAMPLES / "single-u.json"), *POINT, "--format", "json"]) == 0
    captured = capsys.readouterr()
    assert "undefined" in captured.err
    data = json.loads(captured.out)
    assert data["network"]["direct_coupling"] is None
    assert data["totals"]["effective"] > 0


@pytest.mark.parametrize("output_format", ["text", "json"])
def test_calculation_failure(monkeypatch, capsys, output_format):
    monkeypatch.setattr(Borehole, "calc_bh_resist", lambda *_: float("inf"))
    assert main(["report", str(EXAMPLES / "coaxial.json"), *POINT, "--format", output_format]) == 1
    captured = capsys.readouterr()
    assert not captured.out
    assert "calculation failed" in captured.err


def _series_config(arrangement="ADJACENT"):
    config = json.loads((EXAMPLES / "double-u.json").read_text())
    config["boundary_condition"] = "uniform_borehole_wall_temp"
    config["double_u_tube"].update(pipe_inlet_arrangement=arrangement, flow_configuration="series")
    return config


@pytest.mark.parametrize(("arrangement", "other"), [("ADJACENT", "diagonal"), ("DIAGONAL", "adjacent")])
def test_series_report(arrangement, other, monkeypatch, capsys):
    config = _series_config(arrangement)
    monkeypatch.setattr(sys, "stdin", StringIO(json.dumps(config)))
    assert main(["report", "-", *POINT, "--format", "json"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert data["configuration"]["double_u_tube"]["flow_configuration"] == "SERIES"
    assert data["circuit_mass_flow_rate_kg_s"] == 0.5
    bh = Borehole()
    bh.init_from_dict(config)
    assert data["totals"]["effective"] == bh.calc_bh_resist(0.5, 20)
    assert data["hydraulics"]["pressure_loss_kpa"] == bh.calc_pressure_loss(0.5, 20) / 1000
    assert data["network"]["other_arrangement_internal"] > 0

    monkeypatch.setattr(sys, "stdin", StringIO(json.dumps(config)))
    assert main(["report", "-", *POINT]) == 0
    text = capsys.readouterr().out
    assert text.startswith(f"Series double U-tube, {arrangement.lower()} inlets, uniform borehole wall temperature")
    assert "0.5 kg/s total, 0.5 kg/s per U-tube" in text
    assert "legs in parallel" not in text
    for label, key in (("Fluid convection", "convection"), ("Pipe conduction", "pipe_conduction")):
        expected = data["per_leg"][key] / 4
        assert f"{label}, 4-leg equivalent {expected:.8f}" in " ".join(text.split())
    assert f"Internal resistance, {other} inlets" in text
    assert f"{data['network']['other_arrangement_internal']:.8f}" in text


def test_explicit_parallel_matches_default(monkeypatch, capsys):
    config = json.loads((EXAMPLES / "double-u.json").read_text())
    assert main(["report", str(EXAMPLES / "double-u.json"), *POINT, "--format", "json"]) == 0
    default = json.loads(capsys.readouterr().out)
    config["double_u_tube"]["flow_configuration"] = "parallel"
    monkeypatch.setattr(sys, "stdin", StringIO(json.dumps(config)))
    assert main(["report", "-", *POINT, "--format", "json"]) == 0
    explicit = json.loads(capsys.readouterr().out)
    assert explicit.pop("configuration")["double_u_tube"].pop("flow_configuration") == "PARALLEL"
    default.pop("configuration")
    assert explicit == default
    assert "other_arrangement_internal" not in explicit["network"]


@pytest.mark.parametrize(
    ("change", "message"),
    [
        ({"double_u_tube.flow_configuration": "cascade"}, "flow_configuration must be PARALLEL or SERIES"),
        ({"boundary_condition": "uniform_heat_flux"}, "require boundary_condition uniform_borehole_wall_temp"),
        ({"double_u_tube.flow_rate": 1}, "Unknown field: double_u_tube.flow_rate"),
    ],
)
def test_invalid_series_config(change, message, monkeypatch, capsys):
    config = _series_config()
    for field, value in change.items():
        parent, _, key = field.rpartition(".")
        (config[parent] if parent else config)[key] = value
    monkeypatch.setattr(sys, "stdin", StringIO(json.dumps(config)))
    with pytest.raises(SystemExit) as error:
        main(["report", "-", *POINT])
    assert error.value.code == 2
    captured = capsys.readouterr()
    assert not captured.out
    assert message in captured.err


def test_flow_configuration_only_for_double_u():
    config = json.loads((EXAMPLES / "single-u.json").read_text())
    config["single_u_tube"]["flow_configuration"] = "SERIES"
    with pytest.raises(ValueError, match=re.escape("Unknown field: single_u_tube.flow_configuration")):
        load_config(json.dumps(config))
