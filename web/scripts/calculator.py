"""Small JSON interface called from the Pyodide worker."""

import json
from math import isfinite

from bhr.borehole import Borehole
from bhr.cli import _render
from bhr.config import _number, load_config
from bhr.fluid import resolve_fluid

# The form, drawing and explanations describe parallel U-tubes.
SERIES_MESSAGE = "The calculator models parallel double U-tubes. Use the bhresist command for series."


def _is_series(source: str) -> bool:
    """Spot a series configuration before load_config, whose boundary-condition check would hide SERIES_MESSAGE."""
    try:
        data = json.loads(source)
    except (ValueError, RecursionError):
        return False
    tube = data.get("double_u_tube") if isinstance(data, dict) else None
    return isinstance(tube, dict) and str(tube.get("flow_configuration")).upper() == "SERIES"


def _check_concentration(fluid_type: str | None, concentration: object) -> None:
    """Apply the load_config rules, since SecondaryCoolantProps clamps out-of-range concentrations."""
    if not 0 <= _number(concentration, "fluid_concentration") <= 0.6:
        raise ValueError("fluid_concentration must be between 0 and 0.6")
    if fluid_type == "water" and concentration:
        raise ValueError("fluid_concentration must be 0 for water")


def calculate(
    source: str | None,
    temperature: float | None,
    flow: float | None,
    volumetric: bool,
    fluid_type: str | None = None,
    concentration: float = 0,
) -> str:
    """Resolve fluid properties even when form validation prevents a borehole calculation.

    A valid imported configuration is returned before the operating point is checked, so the form can report
    temperature and flow problems without rejecting the import.
    """
    result: dict = {}
    try:
        if source is None:
            config = None
            _check_concentration(fluid_type, concentration)
        else:
            if _is_series(source):
                raise ValueError(SERIES_MESSAGE)
            config = load_config(source)
            if config.get("double_u_tube", {}).get("flow_configuration") == "SERIES":
                raise ValueError(SERIES_MESSAGE)
            inputs = config.copy()
            fluid_type = inputs.pop("fluid_type")
            concentration = inputs.pop("fluid_concentration")
        fluid = resolve_fluid(fluid_type, concentration)
        result["temperatureRange"] = [fluid.t_min, fluid.t_max]
        if config is not None:
            model = Borehole()
            model.init_from_dict({**inputs, "fluid": fluid})
            result["configuration"] = config
        if temperature is None:
            return json.dumps(result, allow_nan=False)
        if not fluid.t_min <= temperature <= fluid.t_max:
            result["error"] = {"temperatureRange": result["temperatureRange"]}
            return json.dumps(result, allow_nan=False)
        density = fluid.density(temperature)
        result["fluidProperties"] = {
            "density": density,
            "dynamicViscosity": fluid.mu(temperature),
            "specificHeat": fluid.cp(temperature),
            "conductivity": fluid.k(temperature),
            "prandtl": fluid.prandtl(temperature),
            "freezePoint": fluid.freeze_point(concentration),
        }
        if config is None or flow is None:
            return json.dumps(result, allow_nan=False)
        if not isfinite(flow) or flow <= 0:
            raise ValueError("Total flow rate must be finite and positive")
        mass_flow = flow * density if volumetric else flow
        report = model.calc_resistance_report(mass_flow, temperature)
        result["report"] = json.loads(_render(config, report, "json"))
        result["volumeFlow"] = flow if volumetric else mass_flow / density
    except (ValueError, TypeError, ArithmeticError, RecursionError) as error:
        result["error"] = str(error)
    return json.dumps(result, allow_nan=False)
