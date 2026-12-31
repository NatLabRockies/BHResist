from math import isfinite, tanh

from scp.base_fluid import BaseFluid

from bhr.enums import BoundaryCondition


class OperatingPointError(ValueError):
    """The requested temperature or flow is outside the model's range."""


def is_finite_number(value: float) -> bool:
    """Reject booleans and values that cannot be represented as finite numbers."""
    try:
        return not isinstance(value, bool) and isfinite(value)
    except (TypeError, OverflowError):
        return False


def validate_operating_point(fluid: BaseFluid, mass_flow_rate: float, temperature: float) -> None:
    """Check the total flow and fluid temperature before calculating effective resistance."""
    if not is_finite_number(mass_flow_rate) or mass_flow_rate <= 0:
        raise OperatingPointError("Total mass flow rate must be finite and positive (kg/s)")
    if not is_finite_number(temperature) or not fluid.t_min <= temperature <= fluid.t_max:
        raise OperatingPointError(f"Mean fluid temperature must be between {fluid.t_min} and {fluid.t_max} °C")


def validate_flow_rate(name: str, value: float) -> None:
    """Check that a mass or volumetric flow rate is finite and nonnegative."""
    if not is_finite_number(value) or value < 0:
        raise ValueError(f"{name} must be finite and nonnegative")


def set_boundary_condition_enum(bh_str: str) -> BoundaryCondition:
    boundary_condition_map = {bc.name: bc for bc in BoundaryCondition}
    if bh_str.upper() in boundary_condition_map:
        return boundary_condition_map[bh_str.upper()]

    raise ValueError(f"Invalid boundary condition: '{bh_str}'")


def inch_to_m(x_inch: float) -> float:
    """
    Convert inches to meters

    :param x_inch: value to convert, inches
    :return: float value, meters
    """
    return x_inch * 0.0254


def smoothing_function(
    x: float,
    x_low_limit: float,
    x_high_limit: float,
    y_low_limit: float,
    y_high_limit: float,
    slope_low: float = 0.0,
    slope_high: float = 0.0,
) -> float:
    """
    Interpolate with a cubic Hermite polynomial matching endpoint values and slopes.

    :param x: independent variable
    :param x_low_limit: lower limit on x range
    :param x_high_limit: upper limit on x range
    :param y_low_limit: value at the lower x limit
    :param y_high_limit: value at the upper x limit
    :param slope_low: derivative dy/dx at the lower end of the interpolation interval
    :param slope_high: derivative dy/dx at the upper end of the interpolation interval
    :return: interpolated value, clamped to the endpoint values outside the interval
    """

    if x <= x_low_limit:
        return y_low_limit

    if x >= x_high_limit:
        return y_high_limit

    span = x_high_limit - x_low_limit
    t = (x - x_low_limit) / span
    return (1 - t) ** 2 * ((1 + 2 * t) * y_low_limit + span * t * slope_low) + t**2 * (
        (3 - 2 * t) * y_high_limit + span * (t - 1) * slope_high
    )


def coth(x):
    return 1 / tanh(x)
