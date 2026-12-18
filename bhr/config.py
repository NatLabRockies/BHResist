"""Read a built-in-fluid borehole configuration for the command line."""

import json
from math import isfinite, sqrt

from scp import available_fluids

from bhr.enums import BoreholeType, BoundaryCondition, DoubleUPipeInletArrangement
from bhr.pipe import Pipe

_COMMON = {"borehole_diameter", "length", "grout_conductivity", "soil_conductivity"}
_PIPE = {"pipe_outer_diameter", "pipe_dimension_ratio", "pipe_conductivity"}


def _unique_fields(pairs: list[tuple]) -> dict:
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"Duplicate field: {key}")
        result[key] = value
    return result


def _check_fields(data: dict, expected: set[str], prefix: str = "") -> None:
    if not isinstance(data, dict):
        raise ValueError(f"{prefix.rstrip('.') or 'Configuration'} must be a JSON object")
    for key in sorted(data.keys() - expected):
        raise ValueError(f"Unknown field: {prefix}{key}")
    for key in sorted(expected - data.keys()):
        raise ValueError(f"Missing field: {prefix}{key}")


def _number(value: object, field: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not isfinite(value):
        raise ValueError(f"{field} must be a finite number")
    return value


def _positive_fields(data: dict, fields: set[str], prefix: str = "") -> None:
    for key in sorted(fields):
        minimum = 2 if key.endswith("dimension_ratio") else 0
        if _number(data[key], prefix + key) <= minimum:
            raise ValueError(f"{prefix}{key} must be greater than {minimum}")


def _check_geometry(kind: str, geometry: dict, diameter: float) -> None:
    prefix = kind + "."
    if kind == "coaxial":
        fields = {side + key for side in ("inner_", "outer_") for key in _PIPE}
        _check_fields(geometry, fields, prefix)
        _positive_fields(geometry, fields, prefix)
        outer = geometry["outer_pipe_outer_diameter"]
        if outer >= diameter:
            raise ValueError("outer_pipe_outer_diameter must be smaller than borehole_diameter")
        if geometry["inner_pipe_outer_diameter"] >= Pipe.get_inner_dia(outer, geometry["outer_pipe_dimension_ratio"]):
            raise ValueError("inner_pipe_outer_diameter must leave an open annulus inside the outer pipe")
        return

    double = kind == "double_u_tube"
    numeric = _PIPE | {"shank_space"}
    _check_fields(geometry, numeric | {"pipe_inlet_arrangement"} if double else numeric, prefix)
    _positive_fields(geometry, numeric, prefix)
    if double:
        arrangement = str(geometry["pipe_inlet_arrangement"]).upper()
        if arrangement not in DoubleUPipeInletArrangement.__members__:
            raise ValueError("pipe_inlet_arrangement must be ADJACENT or DIAGONAL")
        geometry["pipe_inlet_arrangement"] = arrangement

    pipe = geometry["pipe_outer_diameter"]
    minimum = sqrt(pipe**2 / 2) if double else pipe / 2
    maximum = (diameter - pipe) / 2
    if not minimum <= geometry["shank_space"] <= maximum:
        raise ValueError(f"{prefix}shank_space must keep pipes inside the borehole without overlap")


def load_config(source: str) -> dict:
    """Validate JSON and resolve defaults before calling Borehole.init_from_dict."""
    config = json.loads(source, object_pairs_hook=_unique_fields)
    if not isinstance(config, dict):
        raise ValueError("Configuration must be a JSON object")
    kind = str(config.get("borehole_type", "")).lower()
    if kind.upper() not in BoreholeType.__members__:
        raise ValueError("borehole_type must be single_u_tube, double_u_tube or coaxial")
    config["borehole_type"] = kind
    config.setdefault("fluid_concentration", 0.0)
    config.setdefault("boundary_condition", "uniform_heat_flux")
    _check_fields(config, _COMMON | {"borehole_type", "boundary_condition", "fluid_type", "fluid_concentration", kind})
    _positive_fields(config, _COMMON)
    boundary = str(config["boundary_condition"]).lower()
    if boundary.upper() not in BoundaryCondition.__members__:
        raise ValueError("boundary_condition must be uniform_heat_flux or uniform_borehole_wall_temp")
    config["boundary_condition"] = boundary

    fluids = available_fluids(include_user_defined=False)
    # Accept the compact names used by older BHResist configurations.
    key = str(config["fluid_type"]).lower()
    names = {name.replace("_", ""): name for name in fluids}
    fluid = names.get(key, key)
    if fluid not in fluids:
        raise ValueError(f"fluid_type must be one of {', '.join(fluids)}")
    config["fluid_type"] = fluid
    concentration = _number(config["fluid_concentration"], "fluid_concentration")
    if not 0 <= concentration <= 0.6:
        raise ValueError("fluid_concentration must be between 0 and 0.6")
    if fluid == "water" and concentration:
        raise ValueError("fluid_concentration must be 0 for water")

    _check_geometry(kind, config[kind], config["borehole_diameter"])
    return config
