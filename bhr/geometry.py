"""Physical input checks shared by the model constructors and JSON configuration."""

from math import isclose, isfinite, sqrt
from numbers import Real


def validate_positive(name: str, value: object, *, minimum: float = 0) -> None:
    """Require a finite real number strictly above the given lower bound."""
    if isinstance(value, bool) or not isinstance(value, Real) or not isfinite(value) or value <= minimum:
        limit = "positive" if minimum == 0 else f"greater than {minimum}"
        raise ValueError(f"{name} must be finite and {limit}")


def validate_conductivities(grout_conductivity: float, soil_conductivity: float) -> None:
    validate_positive("grout_conductivity", grout_conductivity)
    validate_positive("soil_conductivity", soil_conductivity)


def validate_pipe(outer_diameter: float, dimension_ratio: float, conductivity: float, *, prefix: str = "") -> None:
    """Use the caller's field names to distinguish the two pipes of a coaxial borehole."""
    validate_positive(prefix + "pipe_outer_diameter", outer_diameter)
    validate_positive(prefix + "pipe_dimension_ratio", dimension_ratio, minimum=2)
    validate_positive(prefix + "pipe_conductivity", conductivity)


def _less_than_with_tolerance(a: float, b: float) -> bool:
    """Return True if a is smaller than b by more than the roundoff tolerance."""
    return a < b and not isclose(a, b, rel_tol=1e-12)


def validate_coaxial_fit(borehole_diameter: float, outer_pipe_od: float) -> None:
    """Leave room for grout between the outer pipe and the borehole wall."""
    validate_positive("borehole_diameter", borehole_diameter)
    validate_positive("outer_pipe_outer_diameter", outer_pipe_od)
    if outer_pipe_od >= borehole_diameter:
        raise ValueError("outer_pipe_outer_diameter must be smaller than borehole_diameter")


def validate_annulus(inner_pipe_od: float, outer_pipe_id: float) -> None:
    """Coaxial pipes require positive clearance for flow."""
    validate_positive("inner_pipe_outer_diameter", inner_pipe_od)
    validate_positive("outer_pipe_inner_diameter", outer_pipe_id)
    if not _less_than_with_tolerance(inner_pipe_od, outer_pipe_id):
        raise ValueError(
            "inner_pipe_outer_diameter must be smaller than outer_pipe_inner_diameter "
            f"({outer_pipe_id:.14g} m) to leave an open annulus"
        )


def validate_leg_spacing(pipe_od: float, spacing: float, *, double: bool) -> None:
    """Check for overlapping legs even when no borehole diameter is available."""
    validate_positive("pipe_outer_diameter", pipe_od)
    validate_positive("shank_space", spacing)
    minimum = pipe_od / sqrt(2) if double else pipe_od / 2
    if _less_than_with_tolerance(spacing, minimum):
        raise ValueError(f"shank_space must be at least {minimum:.14g} m to prevent U-tube legs from overlapping")


def validate_shank_space(borehole_diameter: float, pipe_od: float, spacing: float, *, double: bool) -> None:
    """U-tube legs may touch one another or the wall without overlapping."""
    validate_positive("borehole_diameter", borehole_diameter)
    validate_leg_spacing(pipe_od, spacing, double=double)
    maximum = (borehole_diameter - pipe_od) / 2
    if _less_than_with_tolerance(maximum, spacing):
        raise ValueError("shank_space is too large to keep the U-tube legs inside the borehole")
