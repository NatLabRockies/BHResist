from math import log as ln
from math import pi, tanh

from scp.base_fluid import BaseFluid

from bhr.enums import BoundaryCondition, DoubleUFlowConfiguration, DoubleUPipeInletArrangement
from bhr.geometry import validate_conductivities, validate_shank_space
from bhr.u_tube import UTube
from bhr.utilities import coth, validate_flow_rate, validate_operating_point


class DoubleUTube(UTube):
    """First-order multipole model for a grouted double U-tube borehole, U-tubes in parallel or in series."""

    def __init__(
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
        *,
        fluid: BaseFluid | None = None,
        flow_configuration: str = "PARALLEL",
    ):
        """
        Constructs a grouted double U-tube borehole model.

        The resistance equations follow Claesson and Javed (2019), "Explicit
        Multipole Formulas and Thermal Network Models for Calculating Thermal
        Resistances of Double U-Pipe Borehole Heat Exchangers."

        Four legs sit at 90-degree intervals around the borehole center. With the
        U-tubes in parallel, the total flow divides equally between them. In series,
        the total flow passes through the legs in sequence: down leg A, U-bend, up
        leg B, crossover at the top, down leg C, U-bend, up leg D. The inlet
        arrangement then names the positions of the two down legs, A and C:

        - ``"ADJACENT"``: A and C are adjacent. Each U-tube joins diagonally opposite
          legs (A-B and C-D), the crossover joins adjacent legs B and C, and the
          borehole inlet leg A sits next to the outlet leg D. This is the leg order of
          pygfunction's ``MultipleUTube(config="series")`` with GHEDesigner's pipe
          positions, which GHEDesigner pairs with ``"ADJACENT"``.
        - ``"DIAGONAL"``: A and C are diagonally opposite. Each U-tube joins adjacent
          legs, and the crossover joins adjacent legs B and C.

        The third layout, with U-tubes joining adjacent legs and a crossover between
        diagonally opposite legs, is not modeled.

        :param borehole_diameter: borehole diameter, m
        :param pipe_outer_diameter: outer diameter of one pipe leg, m
        :param pipe_dimension_ratio: ratio of pipe outer diameter to wall thickness
        :param length: active borehole length, m
        :param shank_space: radial distance from the borehole center to each pipe center, m
        :param pipe_conductivity: pipe thermal conductivity, W/(m-K)
        :param pipe_inlet_arrangement: inlet arrangement, ``"ADJACENT"`` or ``"DIAGONAL"``
        :param grout_conductivity: grout thermal conductivity, W/(m-K)
        :param soil_conductivity: ground thermal conductivity, W/(m-K)
        :param fluid_type: built-in fluid key accepted by scp.get_fluid;
                           omit when passing fluid
        :param fluid_concentration: antifreeze fraction from 0 to 0.6, zero for water
        :param fluid: existing SecondaryCoolantProps fluid instance, including a
                      user-defined fluid created by scp.get_fluid
        :param flow_configuration: ``"PARALLEL"`` (default) or ``"SERIES"``, case-insensitive.
                                   Series U-tubes support only uniform borehole wall temperature.
        :raises ValueError: if ``flow_configuration`` is not one of the allowed values
        """
        try:
            validate_shank_space(borehole_diameter, pipe_outer_diameter, shank_space, double=True)
        except ValueError as exc:
            # Preserve the constructor's existing exception type for invalid leg geometry.
            raise AssertionError(str(exc)) from exc
        validate_conductivities(grout_conductivity, soil_conductivity)
        super().__init__(
            pipe_outer_diameter,
            pipe_dimension_ratio,
            length,
            shank_space,
            pipe_conductivity,
            fluid_type,
            fluid_concentration,
            fluid=fluid,
        )

        # static parameters
        self.borehole_diameter = borehole_diameter
        self.borehole_radius = borehole_diameter / 2  # radius of borehole (m)
        self.pipe_radius = pipe_outer_diameter / 2  # pipe outer radius (m)

        if pipe_inlet_arrangement == DoubleUPipeInletArrangement.ADJACENT.name:
            self.pipe_inlet_arrangement = DoubleUPipeInletArrangement.ADJACENT
        elif pipe_inlet_arrangement == DoubleUPipeInletArrangement.DIAGONAL.name:
            self.pipe_inlet_arrangement = DoubleUPipeInletArrangement.DIAGONAL
        else:
            msg = (
                f"Invalid pipe_inlet_arrangement. Use one of the allowed values: "
                f"{', '.join(map(str, DoubleUPipeInletArrangement._member_names_))}"
            )
            raise AssertionError(msg)

        configuration = str(flow_configuration).upper()
        if configuration not in DoubleUFlowConfiguration.__members__:
            msg = (
                f"Invalid flow_configuration. Use one of the allowed values: "
                f"{', '.join(DoubleUFlowConfiguration.__members__)}"
            )
            raise ValueError(msg)
        self.flow_configuration = DoubleUFlowConfiguration[configuration]

        self.bh_length = length  # length of borehole (m)
        self.grout_conductivity = grout_conductivity  # W/(m-K)
        self.soil_conductivity = soil_conductivity  # W/(m-K)

        # (m) radial distance between centers of symmetrically placed pipes and borehole center (rc)
        self.pipe_centers_radius = shank_space

        # thermal conductivity ratio, dimensionless
        self.sigma = (self.grout_conductivity - self.soil_conductivity) / (
            self.grout_conductivity + self.soil_conductivity
        )

        # static parameters - calc_bh_resist_local
        self.p_pc = self.pipe_radius**2 / (4 * self.pipe_centers_radius**2)
        self.p_c = self.pipe_centers_radius**2 / (self.borehole_radius**8 - self.pipe_centers_radius**8) ** 0.25
        self.p_b = self.borehole_radius**2 / (self.borehole_radius**8 - self.pipe_centers_radius**8) ** 0.25
        self.eight_pi_kg = 8 * pi * self.grout_conductivity
        self.b_2 = ln(self.borehole_radius**4 / (4 * self.pipe_radius * self.pipe_centers_radius**3))
        self.b_3 = ln(self.borehole_radius**8 / (self.borehole_radius**8 - self.pipe_centers_radius**8))

        # static parameter - calc_internal_resist
        self.two_pi_kg = 2 * pi * self.grout_conductivity
        self.c_1 = self.pipe_centers_radius / self.pipe_radius
        c_2 = self.borehole_radius**4 + self.pipe_centers_radius**4
        c_3 = self.borehole_radius**4 - self.pipe_centers_radius**4
        self.ln_c2_c3 = ln(c_2 / c_3)
        self.c_4 = self.p_c**2 * self.p_b**2
        self.c_5 = self.p_c**2 * self.p_b**6 + self.p_c**6 * self.p_b**2
        d_2 = self.borehole_radius**2 + self.pipe_centers_radius**2
        d_3 = self.borehole_radius**2 - self.pipe_centers_radius**2
        self.ln_d2_d3 = ln(d_2 / d_3)
        self.d_4 = 3 * self.p_c**3 * self.p_b**5 + self.p_c**7 * self.p_b
        self.d_5 = self.p_c * self.p_b**7 + 3 * self.p_c**5 * self.p_b**3
        self._init_multipole_terms()

        # non-static parameters
        self.pipe_resist: float | None = None

    def _init_multipole_terms(self) -> None:
        """Precompute the terms of Claesson and Javed (2019) that depend only on geometry and materials."""
        # Eqs. 13-14, local resistance.
        self._local_scale = 1 / self.eight_pi_kg
        self._local_grout = self._local_scale * (self.b_2 + self.sigma * self.b_3)
        self._local_numerator = (3 - 8 * self.sigma * self.p_c**4) ** 2
        self._local_denominator = 5 + 64 * self.sigma * self.p_c**4 * self.p_b**4

        # Eqs. 18-19, diagonally opposite inlets.
        self._internal_scale = 2 / self.two_pi_kg
        self._diagonal_grout = self._internal_scale * (ln(self.c_1) + self.sigma * self.ln_c2_c3)
        self._diagonal_numerator = (1 + 8 * self.sigma * self.c_4) ** 2
        self._diagonal_denominator = 3 - 32 * self.sigma * self.c_5

        # Eqs. 22-24, adjacent inlets. The vector is independent of b1.
        self._adjacent_grout = self._internal_scale * (ln(2 * self.c_1) + self.sigma * self.ln_d2_d3)
        vector_1 = 1 - 8 * self.sigma * self.p_c**3 * self.p_b
        vector_2 = 3 + 8 * self.sigma * self.p_c * self.p_b**3
        self._vector_1_sq = vector_1**2
        self._vector_2_sq = vector_2**2
        self._vector_cross = 2 * vector_1 * vector_2

    def u_tube_mass_flow(self, m_dot: float) -> float:
        """
        Returns the mass flow rate through each U-tube, which is also the flow in each leg.

        :param m_dot: total borehole mass flow rate, kg/s

        :return: half the total flow for U-tubes in parallel, or the total flow for U-tubes in series, kg/s
        """

        if self.flow_configuration == DoubleUFlowConfiguration.SERIES:
            return m_dot
        # Claesson and Javed (2019), Eqs. 42-46: two identical U-tubes in parallel.
        return m_dot / 2

    def calc_borehole_pressure_loss(self, m_dot: float, temp: float) -> float:
        """
        Calculates the straight-pipe pressure loss across the borehole, excluding bends and fittings.

        Parallel U-tubes each carry half the flow, so the borehole loss equals the
        loss through one U-tube. In series, the total flow passes through both
        U-tubes, so the loss is twice the loss through one U-tube.

        :param m_dot: total borehole mass flow rate, kg/s
        :param temp: temperature, Celsius

        :return: pressure loss, Pa
        :raises ValueError: if the mass flow rate is negative or nonfinite
        """

        validate_flow_rate("m_dot", m_dot)
        pressure_loss = self.pressure_loss(self.u_tube_mass_flow(m_dot), temp)
        if self.flow_configuration == DoubleUFlowConfiguration.SERIES:
            return 2 * pressure_loss
        return pressure_loss

    def update_b1(self, m_dot_per_u_tube: float, temperature: float) -> float:
        """
        Updates the dimensionless first-order multipole coefficient ``b1``.

        Claesson and Javed (2019), Equation 15, defines
        ``b1 = (1 - beta) / (1 + beta)``. The resistance parameter
        ``beta = 2 pi k_g R_p`` follows Javed and Spitler (2016), Equation
        3.47, and Javed and Spitler (2017), Equation 14.

        :param m_dot_per_u_tube: mass flow rate in each U-tube, kg/s
        :param temperature: temperature, Celsius

        :return: coefficient ``b1``, dimensionless
        """

        return self._b1_from_pipe_resistance(self.calc_fluid_pipe_resist(m_dot_per_u_tube, temperature))

    def _b1_from_pipe_resistance(self, pipe_resist: float) -> float:
        self.pipe_resist = pipe_resist
        beta = self.two_pi_kg * pipe_resist
        return (1 - beta) / (1 + beta)

    def calc_bh_resist_local(self, m_dot_per_u_tube: float, temperature: float) -> float:
        """
        Calculates tube-to-borehole resistance (aka local borehole resistance).

        Claesson, Johan, and Saqib Javed. 2019. “Explicit Multipole Formulas
        and Thermal Network Models for Calculating Thermal Resistances of
        Double U-Pipe Borehole Heat Exchangers.” Science and Technology for
        the Built Environment 25 (8): 980-92. doi:10.1080/23744731.2019.1620565.

        Eq: 13 & 14

        :param m_dot_per_u_tube: mass flow rate in each U-tube, kg/s
        :param temperature: temperature, Celsius

        :return: borehole_resist_local: local borehole resistance, K/(W/m)
        """

        b1 = self.update_b1(m_dot_per_u_tube, temperature)

        if self.pipe_resist is None:
            raise ValueError("Pipe resistance has not been calculated yet.")

        return self._local_resistance(self.pipe_resist, b1)

    def _local_resistance(self, pipe_resist: float, b1: float) -> float:
        factor = b1 * self.p_pc
        rb0 = pipe_resist / 4 + self._local_grout
        return rb0 - self._local_scale * (factor * self._local_numerator) / (1 + factor * self._local_denominator)

    def calc_internal_resist(
        self,
        m_dot_per_u_tube: float,
        temperature: float,
        arrangement: DoubleUPipeInletArrangement | None = None,
    ) -> float:
        """
        Calculates tube-to-tube resistance (aka internal resistance).

        Claesson, Johan, and Saqib Javed. 2019. “Explicit Multipole Formulas
        and Thermal Network Models for Calculating Thermal Resistances of
        Double U-Pipe Borehole Heat Exchangers.” Science and Technology for
        the Built Environment 25 (8): 980-92. doi:10.1080/23744731.2019.1620565.

        Eq: 18, 19, 22, 23

        :param m_dot_per_u_tube: mass flow rate in each U-tube, kg/s
        :param temperature: temperature, Celsius
        :param arrangement: inlet arrangement to evaluate; defaults to this borehole's arrangement

        :return: diagonal ``R_a^d`` or adjacent ``R_a^a`` internal
                 resistance selected by the inlet arrangement, K/(W/m)
        """

        b1 = self.update_b1(m_dot_per_u_tube, temperature)

        if self.pipe_resist is None:
            raise ValueError("Pipe resistance has not been calculated yet.")

        if arrangement is None:
            arrangement = self.pipe_inlet_arrangement
        return self._internal_resistance(self.pipe_resist, b1, arrangement)

    def _internal_resistance(self, pipe_resist: float, b1: float, arrangement: DoubleUPipeInletArrangement) -> float:
        factor = b1 * self.p_pc
        if arrangement == DoubleUPipeInletArrangement.DIAGONAL:
            ra0 = 2 * pipe_resist + self._diagonal_grout
            return ra0 - self._internal_scale * (factor * self._diagonal_numerator) / (
                1 - factor * self._diagonal_denominator
            )

        if arrangement == DoubleUPipeInletArrangement.ADJACENT:
            ra0 = 2 * pipe_resist + self._adjacent_grout
            scale = 16 * b1 * self.sigma * self.p_pc
            m11 = 1 + scale * self.d_4
            m22 = -1 - scale * self.d_5
            # Eq. 24 has m21 = b1 * p_pc and m12 = -m21.
            numerator = self._vector_2_sq * m11 - self._vector_cross * factor - self._vector_1_sq * m22
            return ra0 + self._internal_scale * b1 * self.p_pc / 2 * numerator / (m11 * m22 + factor**2)

        raise AssertionError("Developer error. Invalid pipe inlet arrangement.")

    def _resistances_from_pipe(
        self, pipe_resist: float, r_v: float, boundary: BoundaryCondition
    ) -> tuple[float, float, float | None, float]:
        """Return local, inlet internal, other internal (series only) and effective resistances."""
        b1 = self._b1_from_pipe_resistance(pipe_resist)
        local = self._local_resistance(pipe_resist, b1)
        internal = self._internal_resistance(pipe_resist, b1, self.pipe_inlet_arrangement)

        parallel = self.flow_configuration == DoubleUFlowConfiguration.PARALLEL
        if boundary == BoundaryCondition.UNIFORM_HEAT_FLUX and parallel:
            # Claesson and Javed (2019), Eq. 44, for two identical U-tubes in parallel.
            return local, internal, None, local + r_v**2 / (6 * internal)
        if boundary != BoundaryCondition.UNIFORM_BOREHOLE_WALL_TEMP:
            raise NotImplementedError(f'Boundary Condition: "{boundary}" not implemented.')

        # Eq. 46 describes wall exchange at the flow through each U-tube.
        eta = r_v / (2 * local * internal) ** 0.5
        effective = local * eta * coth(eta)
        if parallel:
            return local, internal, None, effective

        # In series the differences of paired leg temperatures also transfer heat between the U-tubes.
        adjacent_inlets = self.pipe_inlet_arrangement == DoubleUPipeInletArrangement.ADJACENT
        other = DoubleUPipeInletArrangement.DIAGONAL if adjacent_inlets else DoubleUPipeInletArrangement.ADJACENT
        other_internal = self._internal_resistance(pipe_resist, b1, other)
        adjacent = internal if adjacent_inlets else other_internal
        ratio = (adjacent / other_internal) ** 0.5
        effective += r_v / 4 * ratio * tanh(2 * r_v / (adjacent * other_internal) ** 0.5)
        return local, internal, other_internal, effective

    def calc_effective_bh_resistance_uhf(self, m_dot: float, temp: float) -> float:
        """
        Calculates effective borehole resistance for uniform heat flux along the borehole.

        Claesson, Johan, and Saqib Javed. 2019. “Explicit Multipole Formulas
        and Thermal Network Models for Calculating Thermal Resistances of
        Double U-Pipe Borehole Heat Exchangers.” Science and Technology for
        the Built Environment 25 (8): 980-92. doi:10.1080/23744731.2019.1620565.

        Equation 44. The paper defines ``V_f`` as flow in one of the two
        parallel U-tubes; ``m_dot`` is total borehole flow.

        :param m_dot: total borehole mass flow rate, kg/s
        :param temp: temperature, Celsius

        :return: effective_bhr_uhf: effective borehole resistance under uniform heat flux boundary conditions [K/(W/m)]
        :raises NotImplementedError: for U-tubes in series
        """

        if self.flow_configuration == DoubleUFlowConfiguration.SERIES:
            raise NotImplementedError(
                "Series double U-tubes support only the uniform borehole wall temperature boundary condition."
            )

        return self._effective_resistance(m_dot, temp, BoundaryCondition.UNIFORM_HEAT_FLUX)

    def calc_effective_bh_resistance_ubwt(self, m_dot: float, temp: float) -> float:
        """
        Calculates effective borehole resistance for uniform borehole wall temperature.

        Claesson, Johan, and Saqib Javed. 2019. “Explicit Multipole Formulas
        and Thermal Network Models for Calculating Thermal Resistances of
        Double U-Pipe Borehole Heat Exchangers.” Science and Technology for
        the Built Environment 25 (8): 980-92. doi:10.1080/23744731.2019.1620565.

        Equation 46. The paper defines ``V_f`` as flow in one of the two
        parallel U-tubes; ``m_dot`` is total borehole flow.

        For U-tubes in series, each leg carries the total flow, so ``R_b``,
        ``R_a^a`` and ``R_a^d`` are evaluated at that flow and
        ``R_v = H / (m_dot c_p)``. The constructor describes the leg layout. With
        ``R_a^i`` the internal resistance of the inlet arrangement and ``R_a^o``
        that of the other arrangement,

        ``R_b* = R_b eta coth(eta) + (R_v / 4) sqrt(R_a^a / R_a^o) tanh(2 R_v / sqrt(R_a^a R_a^o))``,

        where ``eta = R_v / sqrt(2 R_b R_a^i)``.

        Derivation: Claesson and Javed (2019), Eqs. 25-26, give the delta network of
        Fig. 3 (leg to wall ``4 R_b``, adjacent legs ``R_12``, diagonal legs ``R_13``).
        Energy balances on the four legs give four coupled first-order equations in
        depth, with leg B equal to leg A at the bottom, leg C equal to leg B at the
        top, and leg D equal to leg C at the bottom. Both layouts are unchanged when
        the two U-tubes swap places, so the sums of the paired leg temperatures
        (A + C and B + D) and their differences (A - C and B - D) separate into two
        counterflow problems, each closed by a single U-bend condition. The sums
        exchange heat with the borehole wall through the inlet arrangement's network
        and give C&J Eq. 46 at the total flow, the first term. The differences carry
        no net heat to the wall. They describe heat passing between the U-tubes along
        the series path and give the second term. The result equals a direct solution
        of the four-leg network. It agrees with pygfunction's
        ``MultipleUTube(config="series")`` with multipole order 1 within about 1e-5
        (relative), the difference between the explicit Claesson and Javed
        resistances and pygfunction's numerical ones.

        :param m_dot: total borehole mass flow rate, kg/s
        :param temp: temperature, Celsius

        :return: effective_bhr_ubwt: effective borehole resistance for uniform borehole wall temperature
                                    boundary condition [K/(W/m)]
        """

        return self._effective_resistance(m_dot, temp, BoundaryCondition.UNIFORM_BOREHOLE_WALL_TEMP)

    def _effective_resistance(self, m_dot: float, temp: float, boundary: BoundaryCondition) -> float:
        validate_operating_point(self.fluid, m_dot, temp)
        circuit_flow = self.u_tube_mass_flow(m_dot)
        pipe_resist = self.calc_fluid_pipe_resist(circuit_flow, temp)
        r_v = self.bh_length / (circuit_flow * self.fluid.cp(temp))
        _, _, _, effective = self._resistances_from_pipe(pipe_resist, r_v, boundary)
        return effective
