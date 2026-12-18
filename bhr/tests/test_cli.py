import json
import sys
from io import StringIO
from pathlib import Path

import pytest

from bhr.borehole import Borehole
from bhr.cli import main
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
        elif path.name == "single-u.json":
            assert "Direct coupling" in text
        else:
            assert "Annulus to borehole wall" in text
            assert "Inner fluid to annulus" in text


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
