"""Construction must reject invalid physical inputs before any model calculations."""

import json
from math import inf, nan
from pathlib import Path

import pytest

from bhr.borehole import Borehole
from bhr.config import load_config
from bhr.pipe import Pipe
from bhr.u_tube import UTube

EXAMPLES = Path(__file__).parents[1] / "examples"


@pytest.mark.parametrize("example", ["single-u", "double-u", "coaxial"])
@pytest.mark.parametrize("field", ["length", "grout_conductivity", "soil_conductivity"])
@pytest.mark.parametrize("value", [0, -1, nan, inf, -inf, True])
def test_invalid_borehole_properties(example, field, value):
    inputs = json.loads((EXAMPLES / f"{example}.json").read_text())
    inputs[field] = value
    with pytest.raises(ValueError, match=field):
        Borehole().init_from_dict(inputs)
    with pytest.raises(ValueError, match=field):
        load_config(json.dumps(inputs))


@pytest.mark.parametrize(
    ("example", "field", "value"),
    [
        ("single-u", "borehole_diameter", nan),
        ("single-u", "shank_space", 0.0159),  # Pipe radius is 16 mm.
        ("single-u", "shank_space", 0.0476),  # Borehole radius is 63.5 mm.
        ("single-u", "shank_space", inf),
        ("single-u", "pipe_dimension_ratio", 2),
        ("double-u", "pipe_conductivity", 0),
        ("double-u", "pipe_dimension_ratio", inf),
        ("coaxial", "borehole_diameter", nan),
        ("coaxial", "outer_pipe_outer_diameter", 0.127),  # No grout.
        ("coaxial", "outer_pipe_outer_diameter", 0.128),
        ("coaxial", "inner_pipe_dimension_ratio", 1.5),
        ("coaxial", "outer_pipe_dimension_ratio", 0),
        ("coaxial", "inner_pipe_conductivity", -1),
        ("coaxial", "outer_pipe_conductivity", nan),
    ],
)
def test_invalid_borehole_geometry(example, field, value):
    inputs = json.loads((EXAMPLES / f"{example}.json").read_text())
    target = inputs if field in inputs else inputs[inputs["borehole_type"]]
    target[field] = value
    with pytest.raises(ValueError, match=field):
        Borehole().init_from_dict(inputs)
    with pytest.raises(ValueError, match=field):
        load_config(json.dumps(inputs))


@pytest.mark.parametrize("field", ["pipe_outer_diameter", "pipe_length", "pipe_conductivity", "pipe_dimension_ratio"])
@pytest.mark.parametrize("value", [0, -1, nan, inf, True, "1"])
def test_invalid_pipe_properties(field, value):
    inputs = {"pipe_outer_diameter": 0.032, "pipe_length": 100, "pipe_conductivity": 0.4, "pipe_dimension_ratio": 11}
    inputs[field] = value
    with pytest.raises(ValueError, match=field):
        Pipe(**inputs, fluid_type="water")


def test_standalone_u_tube_rejects_overlapping_legs():
    with pytest.raises(ValueError, match=r"shank_space must be at least 0\.016 m.*U-tube legs.*overlap"):
        UTube(0.032, 11, 100, 0.015, 0.4, "water")
