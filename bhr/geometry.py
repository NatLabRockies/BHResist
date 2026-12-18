"""Geometry checks for coaxial and U-tube boreholes."""

from math import isclose, sqrt


def _shorter(a: float, b: float) -> bool:
    """Treat lengths that differ only by floating-point roundoff as equal."""
    return a < b and not isclose(a, b, rel_tol=1e-12)


def validate_annulus(inner_pipe_od: float, outer_pipe_id: float) -> None:
    """Coaxial pipes require positive clearance for flow."""
    if not _shorter(inner_pipe_od, outer_pipe_id):
        raise ValueError("inner_pipe_outer_diameter must leave an open annulus inside the outer pipe")


def validate_shank_space(diameter: float, pipe_od: float, spacing: float, *, double: bool) -> None:
    """U-tube legs may touch one another or the wall without overlapping."""
    minimum = pipe_od / sqrt(2) if double else pipe_od / 2
    maximum = (diameter - pipe_od) / 2
    if _shorter(spacing, minimum):
        raise ValueError("shank_space is too small to prevent pipe overlap")
    if _shorter(maximum, spacing):
        raise ValueError("shank_space is too large to keep pipes inside the borehole")
