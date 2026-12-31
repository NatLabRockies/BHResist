"""Read a built-in-fluid borehole configuration for the command line."""

import json
from math import isfinite

from scp import available_fluids

from bhr.enums import BoreholeType, BoundaryCondition, DoubleUFlowConfiguration, DoubleUPipeInletArrangement
from bhr.geometry import (
    validate_annulus,
    validate_coaxial_fit,
    validate_conductivities,
    validate_pipe,
    validate_positive,
    validate_shank_space,
)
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


def _check_fields(data: dict, expected: set[str], prefix: str = "", optional: frozenset[str] = frozenset()) -> None:
    if not isinstance(data, dict):
        raise TypeError(f"{prefix.rstrip('.') or 'Configuration'} must be a JSON object")
    for key in sorted(data.keys() - expected - optional):
        raise ValueError(f"Unknown field: {prefix}{key}")
    for key in sorted(expected - data.keys()):
        raise ValueError(f"Missing field: {prefix}{key}")


def _number(value: object, field: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not isfinite(value):
        raise ValueError(f"{field} must be a finite number")
    return value


def _check_pipe(geometry: dict, prefix: str, side: str = "") -> None:
    validate_pipe(
        geometry[side + "pipe_outer_diameter"],
        geometry[side + "pipe_dimension_ratio"],
        geometry[side + "pipe_conductivity"],
        prefix=prefix + side,
    )


def _check_geometry(kind: str, geometry: dict, borehole_diameter: float) -> None:
    prefix = kind + "."
    if kind == "coaxial":
        fields = {side + key for side in ("inner_", "outer_") for key in _PIPE}
        _check_fields(geometry, fields, prefix)
        _check_pipe(geometry, prefix, "inner_")
        _check_pipe(geometry, prefix, "outer_")
        outer_pipe_od = geometry["outer_pipe_outer_diameter"]
        validate_coaxial_fit(borehole_diameter, outer_pipe_od)
        outer_pipe_id = Pipe.get_inner_dia(outer_pipe_od, geometry["outer_pipe_dimension_ratio"])
        validate_annulus(geometry["inner_pipe_outer_diameter"], outer_pipe_id)
        return

    double = kind == "double_u_tube"
    numeric = _PIPE | {"shank_space"}
    if double:
        _check_fields(geometry, numeric | {"pipe_inlet_arrangement"}, prefix, frozenset({"flow_configuration"}))
    else:
        _check_fields(geometry, numeric, prefix)
    _check_pipe(geometry, prefix)
    if double:
        arrangement = str(geometry["pipe_inlet_arrangement"]).upper()
        if arrangement not in DoubleUPipeInletArrangement.__members__:
            raise ValueError("pipe_inlet_arrangement must be ADJACENT or DIAGONAL")
        geometry["pipe_inlet_arrangement"] = arrangement
        # Optional, so that configurations without it keep their exact form.
        if "flow_configuration" in geometry:
            flow = str(geometry["flow_configuration"]).upper()
            if flow not in DoubleUFlowConfiguration.__members__:
                raise ValueError("flow_configuration must be PARALLEL or SERIES")
            geometry["flow_configuration"] = flow

    validate_shank_space(borehole_diameter, geometry["pipe_outer_diameter"], geometry["shank_space"], double=double)


def load_config(source: str) -> dict:
    """Validate JSON and resolve defaults before calling Borehole.init_from_dict."""
    config = json.loads(source, object_pairs_hook=_unique_fields)
    if not isinstance(config, dict):
        raise TypeError("Configuration must be a JSON object")
    kind = str(config.get("borehole_type", "")).lower()
    if kind.upper() not in BoreholeType.__members__:
        raise ValueError("borehole_type must be single_u_tube, double_u_tube or coaxial")
    config["borehole_type"] = kind
    config.setdefault("fluid_concentration", 0.0)
    config.setdefault("boundary_condition", "uniform_heat_flux")
    _check_fields(config, _COMMON | {"borehole_type", "boundary_condition", "fluid_type", "fluid_concentration", kind})
    validate_positive("length", config["length"])
    validate_conductivities(config["grout_conductivity"], config["soil_conductivity"])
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
    series = kind == "double_u_tube" and config[kind].get("flow_configuration") == "SERIES"
    if series and boundary == "uniform_heat_flux":
        raise ValueError("Series double U-tubes require boundary_condition uniform_borehole_wall_temp")
    return config
