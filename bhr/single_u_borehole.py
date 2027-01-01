from math import log, pi

from scp.base_fluid import BaseFluid

from bhr.enums import BoundaryCondition
from bhr.geometry import validate_conductivities, validate_shank_space
from bhr.u_tube import UTube
from bhr.utilities import coth, validate_operating_point


class SingleUBorehole(UTube):
    """First-order multipole model for a symmetric, grouted single U-tube borehole."""

    def __init__(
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
        *,
        fluid: BaseFluid | None = None,
    ) -> None:
        """
        Constructs a grouted single U-tube borehole model.

        The resistance equations follow Javed and Spitler (2017), "Accuracy of
        Borehole Thermal Resistance Calculation Methods for Grouted Single U-tube
        Ground Heat Exchangers," Applied Energy 187:790-806.

        :param borehole_diameter: borehole diameter, m
        :param pipe_outer_diameter: outer diameter of one U-tube leg, m
        :param pipe_dimension_ratio: ratio of pipe outer diameter to wall thickness
        :param length: active borehole length, m
        :param shank_space: radial distance from the borehole center to a pipe center, m;
                            this is one-half of the center-to-center spacing ``s`` in the source
        :param pipe_conductivity: pipe thermal conductivity, W/(m-K)
        :param grout_conductivity: grout thermal conductivity, W/(m-K)
        :param soil_conductivity: ground thermal conductivity, W/(m-K)
        :param fluid_type: built-in fluid key accepted by scp.get_fluid;
                           omit when passing fluid
        :param fluid_concentration: antifreeze fraction from 0 to 0.6, zero for water
        :param fluid: existing SecondaryCoolantProps fluid instance, including a
                      user-defined fluid created by scp.get_fluid
        """
        validate_shank_space(borehole_diameter, pipe_outer_diameter, shank_space, double=False)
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

        self.borehole_diameter = borehole_diameter
        self.grout_conductivity = grout_conductivity
        self.soil_conductivity = soil_conductivity
        # Javed and Spitler (2017), Eq. 14: dimensionless geometry and conductivity parameters.
        self.theta_1 = 2 * self.shank_space / self.borehole_diameter
        self.theta_2 = self.borehole_diameter / self.pipe_outer_diameter
        self.theta_3 = 1 / (2 * self.theta_1 * self.theta_2)
        self.sigma = (self.grout_conductivity - self.soil_conductivity) / (
            self.grout_conductivity + self.soil_conductivity
        )
        self.bh_length = length
        self.two_pi_kg = 2 * pi * self.grout_conductivity
        self._init_multipole_terms()

        # Cached fluid-to-outer-pipe-wall resistance R_p for one U-tube leg.
        self.pipe_resist: float | None = None

    def _init_multipole_terms(self) -> None:
        """Precompute the parts of Eqs. 13 and 26 independent of flow and fluid properties."""
        theta_1_sq = self.theta_1**2
        theta_1_fourth = self.theta_1**4
        gap = 1 - theta_1_fourth
        self._theta_3_sq = self.theta_3**2

        # Javed and Spitler (2017), Eq. 13: local resistance R_b.
        self._local_scale = 1 / (4 * pi * self.grout_conductivity)
        self._local_log = log(self.theta_2 / (2 * self.theta_1 * gap**self.sigma))
        self._local_numerator = (1 - 4 * self.sigma * theta_1_fourth / gap) ** 2
        self._local_denominator = 1 + 16 * self.sigma * theta_1_fourth / gap**2

        # Javed and Spitler (2017), Eq. 26: total internal resistance R_a.
        self._internal_scale = 1 / (pi * self.grout_conductivity)
        self._internal_log = log((1 + theta_1_sq) ** self.sigma / (self.theta_3 * (1 - theta_1_sq) ** self.sigma))
        self._internal_numerator = (gap + 4 * self.sigma * theta_1_sq) ** 2
        self._internal_gap_sq = gap**2
        self._theta_1_sq = theta_1_sq
        self._one_plus_theta_1_fourth = 1 + theta_1_fourth

    def update_beta(self, m_dot: float, temp: float) -> float:
        """
        Calculate the dimensionless parameter ``beta`` and store the current pipe resistance.

        Javed and Spitler (2017), Equation 14, defines
        ``beta = 2 pi k_g R_p``. The equivalent definition is Equation 3.47 in
        Javed and Spitler (2016), in Rees (ed.).

        :param m_dot: total mass flow rate through the single U-tube, kg/s
        :param temp: mean fluid temperature, Celsius
        :return: dimensionless pipe-resistance parameter ``beta``
        """

        return self._beta_from_pipe_resistance(self.calc_fluid_pipe_resist(m_dot, temp))

    def _beta_from_pipe_resistance(self, pipe_resist: float) -> float:
        self.pipe_resist = pipe_resist
        return self.two_pi_kg * pipe_resist

    def _multipole_factor(self, beta: float) -> float:
        """Return b1 * theta_3**2, shared by the first-order terms in Eqs. 13 and 26."""
        # Scale each correction's numerator and denominator by b1 so the
        # correction vanishes at beta = 1 without dividing by 1 - beta.
        b1 = (1 - beta) / (1 + beta)
        return b1 * self._theta_3_sq

    def _local_resistance(self, beta: float, factor: float) -> float:
        correction = factor * self._local_numerator / (1 + factor * self._local_denominator)
        return self._local_scale * (beta + self._local_log - correction)

    def _internal_resistance(self, beta: float, factor: float) -> float:
        denominator = (1 - factor) * self._internal_gap_sq
        denominator += 8 * factor * self.sigma * self._theta_1_sq * self._one_plus_theta_1_fourth
        correction = factor * self._internal_numerator / denominator
        return self._internal_scale * (beta + self._internal_log - correction)

    def _multipole_resistances(self, beta: float) -> tuple[float, float]:
        """Evaluate R_b and R_a with the same first-order coefficient."""
        factor = self._multipole_factor(beta)
        return self._local_resistance(beta, factor), self._internal_resistance(beta, factor)

    def _resistances_from_pipe(
        self, pipe_resist: float, r_v: float, boundary: BoundaryCondition
    ) -> tuple[float, float, float]:
        """Return local, internal and effective resistances from one leg's R_p and the flow parameter R_v."""
        r_b, r_a = self._multipole_resistances(self._beta_from_pipe_resistance(pipe_resist))
        if boundary == BoundaryCondition.UNIFORM_HEAT_FLUX:
            # Javed and Spitler (2016), Eq. 3.67.
            effective = r_b + (1 / (3 * r_a)) * r_v**2
        elif boundary == BoundaryCondition.UNIFORM_BOREHOLE_WALL_TEMP:
            # Javed and Spitler (2016), Eqs. 3.68-3.69.
            eta = r_v / (r_b * r_a) ** 0.5
            effective = r_b * eta * coth(eta)
        else:
            raise NotImplementedError(f'Boundary Condition: "{boundary}" not implemented.')
        return r_b, r_a, effective

    def calc_direct_coupling_resistance(self, m_dot: float, temp: float) -> tuple[float, float]:
        """
        Calculates the direct fluid-to-fluid branch in the symmetric delta network.

        Javed and Spitler (2016), in Rees (ed.), Equations 3.12-3.14, relate
        ``R_1-b = 2 R_b`` and ``R_1-2 = 4 R_a R_b / (4 R_b - R_a)``.
        ``R_1-2`` is network-specific and may be negative even though the physical
        total internal resistance ``R_a`` remains positive.

        :param m_dot: total mass flow rate through the single U-tube, kg/s
        :param temp: mean fluid temperature, Celsius
        :return: direct coupling resistance ``R_1-2`` and local borehole resistance
                 ``R_b``, both in K/(W/m)
        """
        r_b, r_a = self._multipole_resistances(self.update_beta(m_dot, temp))

        return self.direct_coupling(r_a, r_b), r_b

    @staticmethod
    def direct_coupling(r_a: float, r_b: float) -> float:
        """Return R_1-2 from Javed and Spitler (2016), Eqs. 3.12-3.14."""
        return (4 * r_a * r_b) / (4 * r_b - r_a)

    def calc_local_bh_resistance(self, m_dot: float, temp: float) -> float:
        """
        Calculates local borehole resistance using the first-order multipole method.

        Javed and Spitler (2017), Equation 13, gives the resistance ``R_b``
        between the mean U-tube fluid temperature and the borehole wall.

        :param m_dot: total mass flow rate through the single U-tube, kg/s
        :param temp: mean fluid temperature, Celsius
        :return: local borehole resistance ``R_b``, K/(W/m)
        """
        beta = self.update_beta(m_dot, temp)
        return self._local_resistance(beta, self._multipole_factor(beta))

    def calc_total_internal_bh_resistance(self, m_dot: float, temp: float) -> float:
        """
        Calculates total internal resistance using the first-order multipole method.

        Javed and Spitler (2017), Equation 26, gives the resistance ``R_a``
        between the downward- and upward-flowing U-tube legs.

        :param m_dot: total mass flow rate through the single U-tube, kg/s
        :param temp: mean fluid temperature, Celsius
        :return: total internal resistance ``R_a``, K/(W/m)
        """
        beta = self.update_beta(m_dot, temp)
        return self._internal_resistance(beta, self._multipole_factor(beta))

    def calc_grout_resistance(self, m_dot: float, temp: float) -> float:
        """
        Calculates grout resistance from local and pipe resistances.

        Javed and Spitler (2017), Equation 3, gives ``R_b = R_g + R_p/N``.
        A single U-tube has two pipe legs, so ``N = 2``.

        :param m_dot: total mass flow rate through the single U-tube, kg/s
        :param temp: mean fluid temperature, Celsius
        :return: grout resistance ``R_g``, K/(W/m)
        """

        # Javed and Spitler (2017), Eq. 3 with N = 2: R_g = R_b - R_p / 2.
        pipe_resist = self.calc_fluid_pipe_resist(m_dot, temp)
        beta = self._beta_from_pipe_resistance(pipe_resist)
        local = self._local_resistance(beta, self._multipole_factor(beta))
        return local - pipe_resist / 2

    def calc_effective_bh_resistance_uhf(self, m_dot: float, temp: float) -> float:
        """
        Calculates effective resistance for a uniform heat-flux boundary condition.

        Javed and Spitler (2016), in Rees (ed.), Equation 3.67, accounts for
        axial fluid-temperature variation using local resistance ``R_b`` and total
        internal resistance ``R_a``.

        :param m_dot: total mass flow rate through the single U-tube, kg/s
        :param temp: mean fluid temperature, Celsius
        :return: effective borehole resistance ``R_b*`` under UHF, K/(W/m)
        """

        validate_operating_point(self.fluid, m_dot, temp)
        r_p = self.calc_fluid_pipe_resist(m_dot, temp)
        r_v = self.bh_length / (m_dot * self.fluid.cp(temp))
        _, _, effective = self._resistances_from_pipe(r_p, r_v, BoundaryCondition.UNIFORM_HEAT_FLUX)
        return effective

    def calc_effective_bh_resistance_ubwt(self, m_dot: float, temp: float) -> float:
        """
        Calculates effective resistance for a uniform borehole-wall temperature.

        Javed and Spitler (2016), in Rees (ed.), Equations 3.68-3.69, define
        ``R_b* = R_b eta coth(eta)``. The expression for ``eta`` below is the
        algebraically equivalent form obtained using Equations 3.12-3.14.

        :param m_dot: total mass flow rate through the single U-tube, kg/s
        :param temp: mean fluid temperature, Celsius
        :return: effective borehole resistance ``R_b*`` under UBWT, K/(W/m)
        """

        validate_operating_point(self.fluid, m_dot, temp)
        r_p = self.calc_fluid_pipe_resist(m_dot, temp)
        r_v = self.bh_length / (m_dot * self.fluid.cp(temp))
        _, _, effective = self._resistances_from_pipe(r_p, r_v, BoundaryCondition.UNIFORM_BOREHOLE_WALL_TEMP)
        return effective
