from math import isfinite
from typing import cast

from scp.base_fluid import BaseFluid

from bhr.coaxial_borehole import Coaxial
from bhr.double_u_borehole import DoubleUTube
from bhr.enums import BoreholeType, BoundaryCondition, DoubleUFlowConfiguration, DoubleUPipeInletArrangement
from bhr.report import (
    CoaxialHydraulics,
    Contributions,
    Network,
    PerLeg,
    ResistanceReport,
    SeriesDoubleUNetwork,
    SingleUNetwork,
    Totals,
    UTubeHydraulics,
)
from bhr.single_u_borehole import SingleUBorehole
from bhr.utilities import set_boundary_condition_enum

AnyBHType = Coaxial | DoubleUTube | SingleUBorehole | None


class OperatingPointError(ValueError):
    """The requested temperature or flow is outside the model's range."""


class Borehole:
    def __init__(self):
        self._bh_type = None
        self._boundary_condition = None
        self._bh: AnyBHType = None
        self.length = None

    def init_single_u_borehole(
        self,
        borehole_diameter: float,
        pipe_outer_diameter: float,
        pipe_dimension_ratio: float,
        length: float,
        shank_space: float,
        pipe_conductivity: float,
        grout_conductivity: float,
        soil_conductivity: float,
        fluid_type: str | None = None,
        fluid_concentration: float = 0,
        boundary_condition: str = "UNIFORM_HEAT_FLUX",
        *,
        fluid: BaseFluid | None = None,
    ) -> None:
        """
        Constructs a grouted single U-tube borehole.

        :param borehole_diameter: borehole diameter, in m.
        :param pipe_outer_diameter: outer diameter of the pipe, in m.
        :param pipe_dimension_ratio: ratio of pipe outer diameter to wall thickness.
        :param length: active borehole length, in m.
        :param shank_space: radial distance from the borehole center to a pipe center, in m;
                            half the center-to-center distance between the two legs.
        :param pipe_conductivity: pipe thermal conductivity, in W/(m-K).
        :param grout_conductivity: grout thermal conductivity, in W/(m-K).
        :param soil_conductivity: ground thermal conductivity, in W/(m-K).
        :param fluid_type: built-in fluid key accepted by scp.get_fluid;
                           omit when passing fluid.
        :param fluid_concentration: mixture concentration fraction for a built-in fluid, from 0 to 0.6.
        :param boundary_condition: borehole wall boundary condition. "UNIFORM_HEAT_FLUX" or "UNIFORM_BOREHOLE_WALL_TEMP"
        :param fluid: existing SecondaryCoolantProps fluid instance, including a
                      user-defined fluid created by scp.get_fluid.
        """

        self._bh_type = BoreholeType.SINGLE_U_TUBE
        self._boundary_condition = set_boundary_condition_enum(boundary_condition)
        self._bh = SingleUBorehole(
            borehole_diameter,
            pipe_outer_diameter,
            pipe_dimension_ratio,
            length,
            shank_space,
            pipe_conductivity,
            grout_conductivity,
            soil_conductivity,
            fluid_type,
            fluid_concentration,
            fluid=fluid,
        )

    def init_double_u_borehole(
        self,
        borehole_diameter: float,
        pipe_outer_diameter: float,
        pipe_dimension_ratio: float,
        length: float,
        shank_space: float,
        pipe_conductivity: float,
        pipe_inlet_arrangement: str,
        grout_conductivity: float,
        soil_conductivity: float,
        fluid_type: str | None = None,
        fluid_concentration: float = 0,
        boundary_condition: str = "UNIFORM_HEAT_FLUX",
        *,
        fluid: BaseFluid | None = None,
        flow_configuration: str = "PARALLEL",
    ) -> None:
        """
        Constructs a grouted double U-tube borehole with U-tubes in parallel or in series.

        Calculation methods take the total borehole flow. Parallel U-tubes each carry
        half of it; in series, every leg carries all of it. For series U-tubes,
        ``pipe_inlet_arrangement`` gives the positions of the two down legs, and
        ``"ADJACENT"`` matches the series leg order of GHEDesigner and pygfunction.
        See :class:`bhr.double_u_borehole.DoubleUTube` for both leg layouts.

        :param borehole_diameter: borehole diameter, in m.
        :param pipe_outer_diameter: outer diameter of the pipe, in m.
        :param pipe_dimension_ratio: ratio of pipe outer diameter to wall thickness.
        :param length: active borehole length, in m.
        :param shank_space: radial distance from the borehole center to each pipe center, in m.
        :param pipe_conductivity: pipe thermal conductivity, in W/(m-K).
        :param pipe_inlet_arrangement: arrangement of the pipe inlets. "ADJACENT", or "DIAGONAL"
        :param grout_conductivity: grout thermal conductivity, in W/(m-K).
        :param soil_conductivity: ground thermal conductivity, in W/(m-K).
        :param fluid_type: built-in fluid key accepted by scp.get_fluid;
                           omit when passing fluid.
        :param fluid_concentration: mixture concentration fraction for a built-in fluid, from 0 to 0.6.
        :param boundary_condition: borehole wall boundary condition. "UNIFORM_HEAT_FLUX" or "UNIFORM_BOREHOLE_WALL_TEMP"
        :param fluid: existing SecondaryCoolantProps fluid instance, including a
                      user-defined fluid created by scp.get_fluid.
        :param flow_configuration: "PARALLEL" (default) or "SERIES".
        :raises NotImplementedError: for series U-tubes with a uniform heat flux boundary condition.
        """

        boundary = set_boundary_condition_enum(boundary_condition)
        model = DoubleUTube(
            borehole_diameter,
            pipe_outer_diameter,
            pipe_dimension_ratio,
            length,
            shank_space,
            pipe_conductivity,
            pipe_inlet_arrangement,
            grout_conductivity,
            soil_conductivity,
            fluid_type,
            fluid_concentration,
            fluid=fluid,
            flow_configuration=flow_configuration,
        )
        if (
            model.flow_configuration == DoubleUFlowConfiguration.SERIES
            and boundary == BoundaryCondition.UNIFORM_HEAT_FLUX
        ):
            raise NotImplementedError(
                'Series double U-tubes support only boundary_condition="UNIFORM_BOREHOLE_WALL_TEMP".'
            )

        self._bh_type = BoreholeType.DOUBLE_U_TUBE
        self._boundary_condition = boundary
        self._bh = model

    def init_coaxial_borehole(
        self,
        borehole_diameter: float,
        outer_pipe_outer_diameter: float,
        outer_pipe_dimension_ratio: float,
        outer_pipe_conductivity: float,
        inner_pipe_outer_diameter: float,
        inner_pipe_dimension_ratio: float,
        inner_pipe_conductivity: float,
        length: float,
        grout_conductivity: float,
        soil_conductivity: float,
        fluid_type: str | None = None,
        fluid_concentration: float = 0,
        boundary_condition: str = "UNIFORM_HEAT_FLUX",
        *,
        fluid: BaseFluid | None = None,
    ) -> None:
        """
        Constructs a grouted coaxial borehole.

        :param borehole_diameter: borehole diameter, in m.
        :param outer_pipe_outer_diameter: outer diameter of outer pipe, in m.
        :param outer_pipe_dimension_ratio: ratio of outer-pipe outer diameter to wall thickness.
        :param outer_pipe_conductivity: outer-pipe thermal conductivity, in W/(m-K).
        :param inner_pipe_outer_diameter: outer diameter of the inner pipe, in m.
        :param inner_pipe_dimension_ratio: ratio of inner-pipe outer diameter to wall thickness.
        :param inner_pipe_conductivity: inner-pipe thermal conductivity, in W/(m-K).
        :param length: active borehole length, in m.
        :param grout_conductivity: grout thermal conductivity, in W/(m-K).
        :param soil_conductivity: ground thermal conductivity, in W/(m-K).
        :param fluid_type: built-in fluid key accepted by scp.get_fluid;
                           omit when passing fluid.
        :param fluid_concentration: mixture concentration fraction for a built-in fluid, from 0 to 0.6.
        :param boundary_condition: borehole wall boundary condition. "UNIFORM_HEAT_FLUX" or "UNIFORM_BOREHOLE_WALL_TEMP"
        :param fluid: existing SecondaryCoolantProps fluid instance, including a
                      user-defined fluid created by scp.get_fluid.
        """

        self._bh_type = BoreholeType.COAXIAL
        self._boundary_condition = set_boundary_condition_enum(boundary_condition)
        self._bh = Coaxial(
            borehole_diameter,
            outer_pipe_outer_diameter,
            outer_pipe_dimension_ratio,
            outer_pipe_conductivity,
            inner_pipe_outer_diameter,
            inner_pipe_dimension_ratio,
            inner_pipe_conductivity,
            length,
            grout_conductivity,
            soil_conductivity,
            fluid_type,
            fluid_concentration,
            fluid=fluid,
        )

    def init_from_dict(self, inputs: dict):
        """
        Constructs a borehole from a set of dictionary inputs.

        :param inputs: dict of input data.
        """

        bh_type_str = inputs["borehole_type"].upper()
        if bh_type_str == BoreholeType.SINGLE_U_TUBE.name:
            self._bh_type = BoreholeType.SINGLE_U_TUBE
        elif bh_type_str == BoreholeType.DOUBLE_U_TUBE.name:
            self._bh_type = BoreholeType.DOUBLE_U_TUBE
        elif bh_type_str == BoreholeType.COAXIAL.name:
            self._bh_type = BoreholeType.COAXIAL
        else:
            raise LookupError(f'borehole_type "{bh_type_str}" not supported')

        bc_str = inputs.get("boundary_condition", BoundaryCondition.UNIFORM_HEAT_FLUX.name).upper()
        if bc_str == BoundaryCondition.UNIFORM_HEAT_FLUX.name:
            self._boundary_condition = BoundaryCondition.UNIFORM_HEAT_FLUX
        elif bc_str == BoundaryCondition.UNIFORM_BOREHOLE_WALL_TEMP.name:
            self._boundary_condition = BoundaryCondition.UNIFORM_BOREHOLE_WALL_TEMP
        else:
            raise LookupError(f'boundary_condition "{bc_str}" not supported')

        bh_diameter = inputs["borehole_diameter"]
        length = inputs["length"]
        grout_conductivity = inputs["grout_conductivity"]
        soil_conductivity = inputs["soil_conductivity"]
        fluid = inputs.get("fluid")
        fluid_type = inputs.get("fluid_type")
        fluid_concentration = inputs.get("fluid_concentration", 0)

        if self._bh_type == BoreholeType.SINGLE_U_TUBE:
            pipe_outer_dia_single = inputs["single_u_tube"]["pipe_outer_diameter"]
            dimension_ratio_single = inputs["single_u_tube"]["pipe_dimension_ratio"]
            shank_space_single = inputs["single_u_tube"]["shank_space"]
            pipe_conductivity_single = inputs["single_u_tube"]["pipe_conductivity"]

            self.init_single_u_borehole(
                bh_diameter,
                pipe_outer_dia_single,
                dimension_ratio_single,
                length,
                shank_space_single,
                pipe_conductivity_single,
                grout_conductivity,
                soil_conductivity,
                fluid_type,
                fluid_concentration,
                bc_str,
                fluid=fluid,
            )

        elif self._bh_type == BoreholeType.DOUBLE_U_TUBE:
            pipe_outer_dia_double = inputs["double_u_tube"]["pipe_outer_diameter"]
            dimension_ratio_double = inputs["double_u_tube"]["pipe_dimension_ratio"]
            shank_space_double = inputs["double_u_tube"]["shank_space"]
            pipe_conductivity_double = inputs["double_u_tube"]["pipe_conductivity"]
            pipe_inlet_arrangement = inputs["double_u_tube"]["pipe_inlet_arrangement"]
            flow_configuration = inputs["double_u_tube"].get("flow_configuration", "PARALLEL")

            self.init_double_u_borehole(
                bh_diameter,
                pipe_outer_dia_double,
                dimension_ratio_double,
                length,
                shank_space_double,
                pipe_conductivity_double,
                pipe_inlet_arrangement,
                grout_conductivity,
                soil_conductivity,
                fluid_type,
                fluid_concentration,
                bc_str,
                fluid=fluid,
                flow_configuration=flow_configuration,
            )

        elif self._bh_type == BoreholeType.COAXIAL:
            pipe_outer_dia_coax = inputs["coaxial"]["outer_pipe_outer_diameter"]
            outer_pipe_dimension_ratio = inputs["coaxial"]["outer_pipe_dimension_ratio"]
            pipe_conductivity_coax = inputs["coaxial"]["outer_pipe_conductivity"]
            inner_pipe_outer_diameter = inputs["coaxial"]["inner_pipe_outer_diameter"]
            inner_pipe_dimension_ratio = inputs["coaxial"]["inner_pipe_dimension_ratio"]
            inner_pipe_conductivity = inputs["coaxial"]["inner_pipe_conductivity"]

            self.init_coaxial_borehole(
                bh_diameter,
                pipe_outer_dia_coax,
                outer_pipe_dimension_ratio,
                pipe_conductivity_coax,
                inner_pipe_outer_diameter,
                inner_pipe_dimension_ratio,
                inner_pipe_conductivity,
                length,
                grout_conductivity,
                soil_conductivity,
                fluid_type,
                fluid_concentration,
                bc_str,
                fluid=fluid,
            )

        else:
            raise NotImplementedError(f'bh_type "{self._bh_type.name}" not implemented')

    def set_fluid(self, fluid: BaseFluid) -> None:
        """
        Adopt an existing SecondaryCoolantProps fluid in an initialized borehole.

        This method supports user-defined fluids constructed with scp.get_fluid.
        All pipe objects in a coaxial model are updated to use the same fluid
        instance.

        :param fluid: SecondaryCoolantProps fluid instance
        """
        if self._bh is None:
            raise RuntimeError("Initialize the borehole before setting its fluid.")
        self._bh.set_fluid(fluid)

    def calc_bh_resist(self, mass_flow_rate: float, temperature: float) -> float:
        """
        Computes the effective borehole thermal resistance.

        :param mass_flow_rate: total borehole mass flow rate, in kg/s
        :param temperature: average fluid temperature, in Celsius
        :return: effective borehole resistance, in K/(W/m)
        """

        if self._bh is None:
            raise TypeError("Borehole not initialized")

        if self._boundary_condition == BoundaryCondition.UNIFORM_HEAT_FLUX:
            return self._bh.calc_effective_bh_resistance_uhf(mass_flow_rate, temperature)

        if self._boundary_condition == BoundaryCondition.UNIFORM_BOREHOLE_WALL_TEMP:
            return self._bh.calc_effective_bh_resistance_ubwt(mass_flow_rate, temperature)

        raise NotImplementedError(f'Boundary Condition: "{self._boundary_condition}" implemented.')

    def calc_resistance_report(self, mass_flow_rate: float, temperature: float) -> ResistanceReport:
        """
        Return Reynolds numbers, straight-pipe pressure losses in kPa and thermal resistances in m·K/W.

        :param mass_flow_rate: total borehole mass flow rate in kg/s
        :param temperature: mean fluid temperature in Celsius
        :raises OperatingPointError: if flow is invalid or temperature is outside the fluid range
        """
        model = self._bh
        if model is None:
            raise TypeError("Borehole not initialized")
        if not isfinite(mass_flow_rate) or mass_flow_rate <= 0:
            raise OperatingPointError("Total mass flow rate must be finite and positive (kg/s)")
        fluid = model.fluid
        if not fluid.t_min <= temperature <= fluid.t_max:
            raise OperatingPointError(f"Mean fluid temperature must be between {fluid.t_min} and {fluid.t_max} °C")

        effective = self.calc_bh_resist(mass_flow_rate, temperature)
        circuit_flow = model.u_tube_mass_flow(mass_flow_rate) if isinstance(model, DoubleUTube) else mass_flow_rate
        r_v = model.length / (circuit_flow * fluid.cp(temperature))
        per_leg = None
        coaxial = None
        network: Network
        hydraulics: UTubeHydraulics | CoaxialHydraulics
        if isinstance(model, Coaxial):
            hydraulics = CoaxialHydraulics(
                inner_pipe_reynolds_number=model.inner_pipe.mdot_to_re(circuit_flow, temperature),
                annulus_reynolds_number=model.re_annulus(circuit_flow, temperature),
                inner_pipe_pressure_loss_kpa=model.inner_pipe.pressure_loss(circuit_flow, temperature) / 1000,
                annulus_pressure_loss_kpa=model.pressure_loss_annulus(circuit_flow, temperature) / 1000,
            )
            coaxial = model.calc_branches(circuit_flow, temperature)
            local = coaxial.local
            network = Network(coaxial.internal, r_v)
            convection = coaxial.annulus_outer_convection
            conduction = coaxial.outer_pipe_conduction
            grout = coaxial.grout
        else:
            if isinstance(model, DoubleUTube):
                pressure_loss = model.calc_borehole_pressure_loss(mass_flow_rate, temperature)
            else:
                pressure_loss = model.pressure_loss(circuit_flow, temperature)
            hydraulics = UTubeHydraulics(
                reynolds_number=model.mdot_to_re(circuit_flow, temperature),
                pressure_loss_kpa=pressure_loss / 1000,
            )
            if isinstance(model, SingleUBorehole):
                legs = 2
                local = model.calc_local_bh_resistance(circuit_flow, temperature)
                internal = model.calc_total_internal_bh_resistance(circuit_flow, temperature)
                try:
                    coupling = model.direct_coupling(internal, local)
                except ZeroDivisionError:
                    # An open delta branch does not invalidate the other resistances.
                    coupling = None
                network = SingleUNetwork(internal, r_v, coupling, 2 * local)
            else:
                legs = 4
                local = model.calc_bh_resist_local(circuit_flow, temperature)
                internal = model.calc_internal_resist(circuit_flow, temperature)
                if model.flow_configuration == DoubleUFlowConfiguration.SERIES:
                    diagonal = model.pipe_inlet_arrangement == DoubleUPipeInletArrangement.DIAGONAL
                    other = DoubleUPipeInletArrangement.ADJACENT if diagonal else DoubleUPipeInletArrangement.DIAGONAL
                    other_internal = model.calc_internal_resist(circuit_flow, temperature, other)
                    network = SeriesDoubleUNetwork(internal, r_v, other_internal)
                else:
                    network = Network(internal, r_v)

            leg_conv = model.calc_conv_resist(circuit_flow, temperature)
            leg_cond = model.calc_cond_resist()
            per_leg = PerLeg(leg_conv, leg_cond, leg_conv + leg_cond)
            convection = leg_conv / legs
            conduction = leg_cond / legs
            grout = local - per_leg.fluid_pipe / legs

        return ResistanceReport(
            temperature,
            mass_flow_rate,
            circuit_flow,
            hydraulics,
            Contributions(convection, conduction, grout, effective - local),
            Totals(local, effective),
            network,
            per_leg,
            coaxial,
        )

    def calc_pipe_cond_resist(self) -> float:
        """
        Computes the pipe conduction resistance.

        In the case of coaxial boreholes, the function only returns the conduction resistances for the outer pipe.

        :return: pipe conduction resistance, K/(W/m)
        """

        match self._bh_type:
            case BoreholeType.SINGLE_U_TUBE:
                return cast(SingleUBorehole, self._bh).calc_cond_resist()
            case BoreholeType.DOUBLE_U_TUBE:
                return cast(DoubleUTube, self._bh).calc_cond_resist()
            case BoreholeType.COAXIAL:
                return cast(Coaxial, self._bh).calc_cond_resist()[1]
            case _:
                raise NotImplementedError(f"{self._bh_type} not implemented.")

    def calc_fluid_resist(self, mass_flow_rate: float, temperature: float) -> float:
        """
        Computes the fluid convection resistance.

        ``mass_flow_rate`` is the total borehole flow. For a parallel double U-tube,
        it is divided equally between the two identical U-tubes, consistent with the
        flow definition used by Claesson and Javed (2019), Equations 42-46. Each leg
        of a series double U-tube carries the total flow.

        In the case of coaxial boreholes, the function returns the sum of the convection resistances
        at the two surfaces of the annular region.

        :param mass_flow_rate: total borehole mass flow rate, kg/s
        :param temperature: average fluid temperature, Celsius
        :return: fluid convection, K/(W/m)
        """

        match self._bh_type:
            case BoreholeType.SINGLE_U_TUBE:
                return cast(SingleUBorehole, self._bh).calc_conv_resist(mass_flow_rate, temperature)
            case BoreholeType.DOUBLE_U_TUBE:
                double_u = cast(DoubleUTube, self._bh)
                return double_u.calc_conv_resist(double_u.u_tube_mass_flow(mass_flow_rate), temperature)
            case BoreholeType.COAXIAL:
                return sum(cast(Coaxial, self._bh).calc_conv_resist_annulus(mass_flow_rate, temperature))
            case _:
                raise NotImplementedError(f"{self._bh_type} not implemented.")

    def calc_fluid_pipe_resist(self, mass_flow_rate: float, temperature: float) -> float:
        """
        Computes the fluid convection + pipe conduction resistance.

        ``mass_flow_rate`` is the total borehole flow. For a parallel double U-tube,
        it is divided equally between the two identical U-tubes, consistent with the
        flow definition used by Claesson and Javed (2019), Equations 42-46. Each leg
        of a series double U-tube carries the total flow.

        For coaxial boreholes, this returns ``R_c,ao + R_p,a`` from Grundmann
        (2016), Equation 4.5: convection at the inner surface of the outer pipe plus
        outer-pipe conduction. It excludes the grout term from Equation 4.5.

        :param mass_flow_rate: total borehole mass flow rate, kg/s
        :param temperature: average fluid temperature, Celsius
        :return: fluid convection + pipe conduction resistance, K/(W/m)
        """

        if self._bh is None:
            raise TypeError("Borehole not initialized")

        if self._bh_type is None:
            raise NotImplementedError(f"{self._bh_type} not implemented.")

        if self._bh_type == BoreholeType.DOUBLE_U_TUBE:
            double_u = cast(DoubleUTube, self._bh)
            return double_u.calc_fluid_pipe_resist(double_u.u_tube_mass_flow(mass_flow_rate), temperature)

        return self._bh.calc_fluid_pipe_resist(mass_flow_rate, temperature)

    def calc_pressure_loss(self, mass_flow_rate: float, temperature: float) -> float:
        """
        Computes the straight-pipe pressure loss across the borehole, excluding bends, crossovers and fittings.

        A single U-tube carries the total flow through both legs. A parallel double U-tube
        loses as much as one U-tube at half the flow. A series double U-tube carries the
        total flow through both U-tubes. A coaxial borehole carries the total flow through
        the inner pipe and the annulus in turn.

        :param mass_flow_rate: total borehole mass flow rate, kg/s
        :param temperature: average fluid temperature, Celsius
        :return: pressure loss, Pa
        """

        match self._bh_type:
            case BoreholeType.SINGLE_U_TUBE:
                return cast(SingleUBorehole, self._bh).pressure_loss(mass_flow_rate, temperature)
            case BoreholeType.DOUBLE_U_TUBE:
                return cast(DoubleUTube, self._bh).calc_borehole_pressure_loss(mass_flow_rate, temperature)
            case BoreholeType.COAXIAL:
                coaxial = cast(Coaxial, self._bh)
                inner = coaxial.inner_pipe.pressure_loss(mass_flow_rate, temperature)
                return inner + coaxial.pressure_loss_annulus(mass_flow_rate, temperature)
            case _:
                raise NotImplementedError(f"{self._bh_type} not implemented.")
