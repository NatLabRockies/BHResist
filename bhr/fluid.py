from scp import get_fluid
from scp.base_fluid import BaseFluid

from bhr.utilities import is_finite_number

# Deprecated: legacy fluid keys will be removed in the v1.0.0 release.
_LEGACY_FLUID_KEYS = {
    "ETHYLALCOHOL": "ethyl_alcohol",
    "ETHYLENEGLYCOL": "ethylene_glycol",
    "METHYLALCOHOL": "methyl_alcohol",
    "PROPYLENEGLYCOL": "propylene_glycol",
    "WATER": "water",
}


def validate_concentration(fluid_type: str, concentration: float) -> None:
    """Check the mixture fraction before SecondaryCoolantProps can clamp it."""
    if not is_finite_number(concentration):
        raise ValueError("fluid_concentration must be a finite number")
    if not 0 <= concentration <= 0.6:
        raise ValueError("fluid_concentration must be between 0 and 0.6")
    if fluid_type == "water" and concentration:
        raise ValueError("fluid_concentration must be 0 for water")


def resolve_fluid(
    fluid_type: str | None = None,
    fluid_concentration: float = 0.0,
    *,
    fluid: BaseFluid | None = None,
) -> BaseFluid:
    """
    Return a SecondaryCoolantProps fluid for use by BHResist.

    Pass either a built-in fluid key and concentration or an existing
    SecondaryCoolantProps BaseFluid instance. Existing instances support
    user-defined fluids created by scp.get_fluid.

    The compact, uppercase keys accepted by earlier BHResist releases remain
    supported and are translated to the canonical SecondaryCoolantProps keys.

    :param fluid_type: built-in fluid key accepted by scp.get_fluid
    :param fluid_concentration: mixture fraction from 0 to 0.6, zero for water
    :param fluid: existing SecondaryCoolantProps fluid instance
    :return: resolved fluid instance
    """
    if fluid is not None:
        if fluid_type is not None:
            raise ValueError("Specify either fluid_type or fluid, not both.")
        if isinstance(fluid_concentration, bool) or fluid_concentration != 0.0:
            raise ValueError("fluid_concentration cannot be used with an existing fluid instance.")
        if not isinstance(fluid, BaseFluid):
            raise TypeError("fluid must be an instance of scp.base_fluid.BaseFluid.")
        return fluid

    if fluid_type is None:
        raise ValueError("Specify either fluid_type or fluid.")

    fluid_key = _LEGACY_FLUID_KEYS.get(fluid_type.upper(), fluid_type)
    validate_concentration(fluid_key, fluid_concentration)
    return get_fluid(fluid_key, concentration=fluid_concentration)


__all__ = ["BaseFluid", "get_fluid", "resolve_fluid"]
