"""Small JSON interface called from the Pyodide worker."""

import json
from math import isfinite

from bhr.borehole import Borehole
from bhr.cli import _render
from bhr.config import load_config
from bhr.fluid import resolve_fluid


def calculate(
    source: str | None,
    temperature: float,
    flow: float,
    volumetric: bool,
    fluid_type: str | None = None,
    concentration: float = 0,
) -> str:
    """Resolve fluid properties even when form validation prevents a borehole calculation."""
    result: dict = {}
    try:
        config = load_config(source) if source is not None else None
        if config is not None:
            inputs = config.copy()
            fluid_type = inputs.pop("fluid_type")
            concentration = inputs.pop("fluid_concentration")
        fluid = resolve_fluid(fluid_type, concentration)
        result["temperatureRange"] = [fluid.t_min, fluid.t_max]
        if not fluid.t_min <= temperature <= fluid.t_max:
            return json.dumps({"error": {"temperatureRange": result["temperatureRange"]}})
        density = fluid.density(temperature)
        result["density"] = density
        if config is None:
            return json.dumps(result, allow_nan=False)
        if not isfinite(flow) or flow <= 0:
            raise ValueError("Total flow rate must be finite and positive")
        mass_flow = flow * density if volumetric else flow
        model = Borehole()
        model.init_from_dict({**inputs, "fluid": fluid})
        report = model.calc_resistance_report(mass_flow, temperature)
        result["report"] = json.loads(_render(config, report, "json"))
        result["volumeFlow"] = flow if volumetric else mass_flow / density
    except (ValueError, TypeError, ArithmeticError, RecursionError) as error:
        result["error"] = str(error)
    return json.dumps(result, allow_nan=False)
