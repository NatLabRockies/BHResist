from math import log as ln
from math import pi, tanh

from scp.base_fluid import BaseFluid

from bhr.enums import DoubleUFlowConfiguration, DoubleUPipeInletArrangement
from bhr.geometry import validate_conductivities, validate_shank_space
from bhr.u_tube import UTube
from bhr.utilities import coth, validate_flow_rate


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
        :param fluid_concentration: antifreeze fraction from 0 to 0.6; ignored for water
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
        self.grout_conductivity = grout_conductivity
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

        # non-static parameters
        self.pipe_resist: float | None = None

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

        pipe_resist = self.calc_fluid_pipe_resist(m_dot_per_u_tube, temperature)
        self.pipe_resist = pipe_resist
        beta = 2 * pi * self.grout_conductivity * pipe_resist
        b1 = (1 - beta) / (1 + beta)  # dimensionless parameter

        return b1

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

        # --Borehole resistance, 0th order [K/(W/m)]--
        rb0 = self.pipe_resist / 4 + 1 / self.eight_pi_kg * (self.b_2 + self.sigma * self.b_3)

        # --Borehole resistance, 1st order [K/(W/m)]--
        borehole_resist_local = rb0 - 1 / self.eight_pi_kg * (
            b1 * self.p_pc * (3 - 8 * self.sigma * self.p_c**4) ** 2
        ) / (1 + b1 * self.p_pc * (5 + 64 * self.sigma * self.p_c**4 * self.p_b**4))

        return borehole_resist_local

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

        if arrangement == DoubleUPipeInletArrangement.DIAGONAL:
            # Claesson and Javed (2019), Eq. 18: zeroth-order R_a^d.
            ra0 = 2 * self.pipe_resist + 2 / self.two_pi_kg * (ln(self.c_1) + self.sigma * self.ln_c2_c3)

            # Claesson and Javed (2019), Eq. 19: first-order R_a^d.
            internal_resist = ra0 - 2 / self.two_pi_kg * (b1 * self.p_pc * (1 + 8 * self.sigma * self.c_4) ** 2) / (
                1 - b1 * self.p_pc * (3 - 32 * self.sigma * self.c_5)
            )

            return internal_resist

        elif arrangement == DoubleUPipeInletArrangement.ADJACENT:
            # Claesson and Javed (2019), Eq. 22: zeroth-order R_a^a.
            ra0 = 2 * self.pipe_resist + 2 / self.two_pi_kg * (ln(2 * self.c_1) + self.sigma * self.ln_d2_d3)

            # Claesson and Javed (2019), Eqs. 23-24: first-order R_a^a.
            matrix_element_11 = 1 + 16 * b1 * self.sigma * self.p_pc * self.d_4
            matrix_element_22 = -1 - 16 * b1 * self.sigma * self.p_pc * self.d_5
            matrix_element_21 = b1 * self.p_pc
            vector_1 = 1 - 8 * self.sigma * self.p_c**3 * self.p_b
            vector_2 = 3 + 8 * self.sigma * self.p_c * self.p_b**3

            internal_resist = ra0 + 2 / self.two_pi_kg * b1 * self.p_pc / 2 * (
                vector_2**2 * matrix_element_11
                - 2 * vector_1 * vector_2 * matrix_element_21
                - vector_1**2 * matrix_element_22
            ) / (matrix_element_11 * matrix_element_22 + matrix_element_21**2)

            return internal_resist

        raise AssertionError("Developer error. Invalid pipe inlet arrangement.")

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

        # Claesson and Javed (2019), Eqs. 42-44: the symmetric double U-tube is
        # two identical U-tubes in parallel; V_f is the flow in one U-tube.
        m_dot_per_u_tube = m_dot / 2
        internal_resist = self.calc_internal_resist(m_dot_per_u_tube, temp)
        borehole_resist_local = self.calc_bh_resist_local(m_dot_per_u_tube, temp)
        r_v = self.bh_length / (self.fluid.cp(temp) * m_dot_per_u_tube)  # K/(W/m)

        # Claesson and Javed (2019), Eq. 44: R_b* = R_b + R_v^2 / (6 R_a^{d,a}).
        effective_bhr_uhf = borehole_resist_local + r_v**2 / (6 * internal_resist)

        return effective_bhr_uhf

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

        if self.flow_configuration == DoubleUFlowConfiguration.SERIES:
            return self._calc_series_effective_bh_resistance_ubwt(m_dot, temp)

        # Claesson and Javed (2019), Eqs. 42 and 46: the symmetric double U-tube
        # is two identical U-tubes in parallel; V_f is the flow in one U-tube.
        m_dot_per_u_tube = m_dot / 2
        internal_resist = self.calc_internal_resist(m_dot_per_u_tube, temp)
        borehole_resist_local = self.calc_bh_resist_local(m_dot_per_u_tube, temp)

        r_v = self.bh_length / (self.fluid.cp(temp) * m_dot_per_u_tube)  # K/(W/m)
        # Claesson and Javed (2019), Eq. 46: eta = R_v / sqrt(2 R_b R_a^{d,a}).
        eta = r_v / (2 * borehole_resist_local * internal_resist) ** 0.5

        # Claesson and Javed (2019), Eq. 46: R_b* = R_b eta coth(eta).
        effective_bhr_ubwt = borehole_resist_local * eta * coth(eta)

        return effective_bhr_ubwt

    def _calc_series_effective_bh_resistance_ubwt(self, m_dot: float, temp: float) -> float:
        """
        Effective borehole resistance of two U-tubes in series; see ``calc_effective_bh_resistance_ubwt``.

        :param m_dot: total borehole mass flow rate, kg/s
        :param temp: temperature, Celsius

        :return: effective borehole resistance for uniform borehole wall temperature, K/(W/m)
        """

        borehole_resist_local = self.calc_bh_resist_local(m_dot, temp)
        internal_adjacent = self.calc_internal_resist(m_dot, temp, DoubleUPipeInletArrangement.ADJACENT)
        internal_diagonal = self.calc_internal_resist(m_dot, temp, DoubleUPipeInletArrangement.DIAGONAL)
        if self.pipe_inlet_arrangement == DoubleUPipeInletArrangement.ADJACENT:
            internal_inlet, internal_other = internal_adjacent, internal_diagonal
        else:
            internal_inlet, internal_other = internal_diagonal, internal_adjacent

        r_v = self.bh_length / (self.fluid.cp(temp) * m_dot)  # K/(W/m)

        # Sums of paired leg temperatures: C&J (2019), Eq. 46, with every leg at the total flow.
        eta = r_v / (2 * borehole_resist_local * internal_inlet) ** 0.5
        wall_exchange = borehole_resist_local * eta * coth(eta)

        # Differences of paired leg temperatures: heat passing between the two U-tubes.
        ratio = (internal_adjacent / internal_other) ** 0.5
        between_u_tubes = r_v / 4 * ratio * tanh(2 * r_v / (internal_adjacent * internal_other) ** 0.5)

        return wall_exchange + between_u_tubes
