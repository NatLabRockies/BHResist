from math import log, pi

from scp.base_fluid import BaseFluid

from bhr.enums import BoundaryCondition
from bhr.fluid import resolve_fluid
from bhr.geometry import (
    validate_annulus,
    validate_coaxial_fit,
    validate_conductivities,
    validate_pipe,
    validate_positive,
)
from bhr.pipe import Pipe
from bhr.report import CoaxialBranches
from bhr.utilities import coth, smoothing_function, validate_flow_rate, validate_operating_point


def _annulus_reynolds_factor(inner: float, outer: float) -> float:
    """Return Re_eff / Re_Dh for a concentric annulus (KSC-STD-Z-0017 Rev. A, Eqs. 7 and 8)."""
    gap = (outer - inner) / (outer + inner)
    if gap < 1e-3:
        # Series about the parallel-plate limit avoids subtracting nearly equal terms.
        return 2 / 3 + 2 * gap**2 / 45
    ratio = inner / outer
    return (1 + ratio**2 + (1 - ratio) * (1 + ratio) / log(ratio)) / (1 - ratio) ** 2


class Coaxial:
    """One-dimensional resistance-network model for a grouted coaxial borehole."""

    def __init__(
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
        *,
        fluid: BaseFluid | None = None,
    ):
        """
        Constructs a grouted concentric coaxial borehole model.

        :param borehole_diameter: borehole diameter, m
        :param outer_pipe_outer_diameter: outer diameter of the outer pipe, m
        :param outer_pipe_dimension_ratio: ratio of outer-pipe outer diameter to wall thickness
        :param outer_pipe_conductivity: outer-pipe thermal conductivity, W/(m-K)
        :param inner_pipe_outer_diameter: outer diameter of the inner pipe, m
        :param inner_pipe_dimension_ratio: ratio of inner-pipe outer diameter to wall thickness
        :param inner_pipe_conductivity: inner-pipe thermal conductivity, W/(m-K)
        :param length: active borehole length, m
        :param grout_conductivity: grout thermal conductivity, W/(m-K)
        :param soil_conductivity: ground thermal conductivity, W/(m-K)
        :param fluid_type: built-in fluid key accepted by scp.get_fluid;
                           omit when passing fluid
        :param fluid_concentration: antifreeze fraction from 0 to 0.6, zero for water
        :param fluid: existing SecondaryCoolantProps fluid instance, including a
                      user-defined fluid created by scp.get_fluid
        """

        validate_positive("length", length)
        validate_conductivities(grout_conductivity, soil_conductivity)
        validate_pipe(outer_pipe_outer_diameter, outer_pipe_dimension_ratio, outer_pipe_conductivity, prefix="outer_")
        validate_pipe(inner_pipe_outer_diameter, inner_pipe_dimension_ratio, inner_pipe_conductivity, prefix="inner_")
        validate_coaxial_fit(borehole_diameter, outer_pipe_outer_diameter)
        self.borehole_diameter = borehole_diameter
        self.grout_conductivity = grout_conductivity
        self.soil_conductivity = soil_conductivity
        self.fluid = resolve_fluid(fluid_type, fluid_concentration, fluid=fluid)
        self.length = length

        self.outer_pipe = Pipe(
            outer_pipe_outer_diameter,
            outer_pipe_dimension_ratio,
            length,
            outer_pipe_conductivity,
            fluid=self.fluid,
        )
        self.inner_pipe = Pipe(
            inner_pipe_outer_diameter,
            inner_pipe_dimension_ratio,
            length,
            inner_pipe_conductivity,
            fluid=self.fluid,
        )

        inner = self.inner_pipe.pipe_outer_diameter
        outer = self.outer_pipe.pipe_inner_diameter
        validate_annulus(inner, outer)
        self.annular_hydraulic_diameter = outer - inner
        self.annular_wetted_perimeter = pi * (outer + inner)
        self._annular_area = self.annular_wetted_perimeter * self.annular_hydraulic_diameter / 4
        self._annular_reynolds_factor = _annulus_reynolds_factor(inner, outer)

        # Both laminar Nusselt numbers depend only on the annulus diameter ratio.
        ratio = inner / outer
        self._laminar_nusselt = (3.66 + 1.2 * ratio**-0.8, 3.66 + 1.2 * ratio**0.5)
        self._grout_log_diameter_ratio = log(borehole_diameter / outer_pipe_outer_diameter)

    def set_fluid(self, fluid: BaseFluid) -> None:
        """
        Adopt an existing SecondaryCoolantProps fluid throughout the coaxial model.

        :param fluid: SecondaryCoolantProps fluid instance
        """
        self.fluid = resolve_fluid(fluid=fluid)
        self.inner_pipe.set_fluid(self.fluid)
        self.outer_pipe.set_fluid(self.fluid)

    def re_annulus(self, m_dot: float, temp: float) -> float:
        """
        Calculate the annular Reynolds number from mass flow.

        :param m_dot: total borehole mass flow rate, kg/s
        :param temp: fluid temperature, °C
        :return: dimensionless annular Reynolds number
        :raises ValueError: if the flow rate is negative or nonfinite
        """
        validate_flow_rate("m_dot", m_dot)
        return 4 * m_dot / (self.fluid.mu(temp) * self.annular_wetted_perimeter)

    def vdot_to_re_annulus(self, v_dot: float, temp: float) -> float:
        """
        Calculate the annular Reynolds number from volumetric flow.

        Both passages carry the full borehole flow. For the inner pipe,
        use ``inner_pipe.vdot_to_re(v_dot, temp)``.

        :param v_dot: total borehole volumetric flow rate, m³/s
        :param temp: fluid temperature, °C
        :return: dimensionless annular Reynolds number
        :raises ValueError: if the flow rate is negative or nonfinite
        """
        validate_flow_rate("v_dot", v_dot)
        m_dot = self.fluid.density(temp) * v_dot
        return self.re_annulus(m_dot, temp)

    def pressure_loss_annulus(self, m_dot: float, temp: float) -> float:
        """Calculate straight annulus pressure loss in Pa at the given kg/s and °C.

        Use the geometry-corrected Reynolds number only for the Darcy factor.
        This gives the concentric laminar solution and approximates transition
        and turbulent flow with the existing smooth-pipe correlation.
        """
        re = self.re_annulus(m_dot, temp)
        if re == 0:
            return 0.0
        friction = self.outer_pipe.friction_factor(re * self._annular_reynolds_factor)
        diameter = self.annular_hydraulic_diameter
        density = self.fluid.density(temp)
        velocity = m_dot / (density * self._annular_area)
        return friction * (self.length / diameter) * density * velocity**2 / 2

    def laminar_nusselt_annulus(self):
        """
        Laminar Nusselt numbers for annulus flow

        Hellström, G. 1991. Ground Heat Storage: Thermal Analyses of Duct Storage Systems.
        Department of Mathematical Physics, University of Lund, Sweden. pp 67-71

        :return: nu_ii: Laminar Nusselt number for inner surface of annulus pipe
        :return: nu_oo: Laminar Nusselt number for outer annulus pipe surface
        """
        return self._laminar_nusselt

    def turbulent_nusselt_annulus(self, re, temp):
        """
        Turbulent Nusselt numbers for annulus flow

        Grundmann, Rachel Marie. "Improved design methods for ground heat exchangers."
        Master's thesis, Oklahoma State University, 2016.

        Eqns 4.10 and 4.11 based on the Dittus-Boelter equation

        :param re: Reynolds number
        :param temp: temperature, C
        :return: nu_ii: Turbulent Nusselt number for inner surface of annulus pipe
        :return: nu_oo: Turbulent Nusselt number for outer annulus pipe surface
        """

        pr = self.fluid.prandtl(temp)

        nu_ii = 0.023 * re**0.8 * pr**0.35
        nu_oo = nu_ii

        return nu_ii, nu_oo

    def calc_conv_resist_annulus(self, m_dot, temp):
        """
        Grundmann, Rachel Marie. "Improved design methods for ground heat exchangers."
        Master's thesis, Oklahoma State University, 2016.

        Eqns 4.4 - 4.11

        :param m_dot: mass flow rate, kg/s
        :param temp: temperature, C
        :return: r_conv_outside_inner_pipe: convective resistances along the outer wall of the inner pipe, K/(W/m)
        :return: r_conv_inside_outer_pipe: convective resistance along the inside wall of the outer pipe, K/(W/m)
        """

        # limit determined from Hellström, G. 1991. Ground Heat Storage: Thermal Analyses of
        # Duct Storage Systems. Department of Mathematical Physics, University of Lund, Sweden.

        low_reynolds = 2300

        # limit based on Dittus-Boelter equation
        high_reynolds = 10000

        re = self.re_annulus(m_dot, temp)

        if re <= low_reynolds:
            # use this Nusselt number when the flow is laminar
            nu_ii, nu_oo = self.laminar_nusselt_annulus()

        elif re < high_reynolds:
            nu_ii_low, nu_oo_low = self.laminar_nusselt_annulus()
            nu_ii_high, nu_oo_high = self.turbulent_nusselt_annulus(high_reynolds, temp)
            # Dittus-Boelter gives dNu/dRe = 0.8 Nu / Re at fixed Pr.
            nu_ii = smoothing_function(
                re, low_reynolds, high_reynolds, nu_ii_low, nu_ii_high, slope_high=0.8 * nu_ii_high / high_reynolds
            )
            nu_oo = smoothing_function(
                re, low_reynolds, high_reynolds, nu_oo_low, nu_oo_high, slope_high=0.8 * nu_oo_high / high_reynolds
            )

        else:
            # use this Nusselt number when the flow is fully turbulent
            nu_ii, nu_oo = self.turbulent_nusselt_annulus(re, temp)

        conductivity = self.fluid.k(temp)
        r_conv_outside_inner_pipe = self.annular_hydraulic_diameter / (
            nu_ii * conductivity * self.inner_pipe.pipe_outer_diameter * pi
        )
        r_conv_inside_outer_pipe = self.annular_hydraulic_diameter / (
            nu_oo * conductivity * self.outer_pipe.pipe_inner_diameter * pi
        )

        return r_conv_outside_inner_pipe, r_conv_inside_outer_pipe

    def calc_local_bh_resistance(self, m_dot, temp):
        """
        Calculates the local resistance branches for a concentric coaxial borehole.

        Grundmann, Rachel Marie. "Improved design methods for ground heat exchangers."
        Master's thesis, Oklahoma State University, 2016.

        Equation 4.4 defines the fluid-to-fluid short-circuit resistance ``R_12 = R_a``.
        Equation 4.5 defines the annular-fluid-to-borehole-wall resistance ``R_b``.

        :param m_dot: mass flow rate, kg/s
        :param temp: temperature, C
        :return: resistance list ``[R_a + R_b, R_a, R_b]``, with each value
                 in K/(W/m)

        """
        internal, local = self._branch_resistances(m_dot, temp)
        return [internal + local, internal, local]

    def _branch_terms(self, m_dot: float, temp: float) -> tuple[tuple[float, float, float], tuple[float, float, float]]:
        """Group the terms of Grundmann (2016), Eqs. 4.4 and 4.5, by internal and local branch."""
        inner_cond, outer_cond = self.calc_cond_resist()
        annulus_inner, annulus_outer = self.calc_conv_resist_annulus(m_dot, temp)
        internal = (self.inner_pipe.calc_conv_resist(m_dot, temp), inner_cond, annulus_inner)
        grout = self._grout_log_diameter_ratio / (2 * pi * self.grout_conductivity)
        local = (annulus_outer, outer_cond, grout)
        return internal, local

    def _branch_resistances(self, m_dot: float, temp: float) -> tuple[float, float]:
        internal, local = self._branch_terms(m_dot, temp)
        return sum(internal), sum(local)

    def calc_branches(self, m_dot: float, temp: float) -> CoaxialBranches:
        """Return the terms of Grundmann (2016), Equations 4.4 and 4.5, in m·K/W."""
        internal, local = self._branch_terms(m_dot, temp)
        return CoaxialBranches(*internal, *local)

    @staticmethod
    def _effective_resistance(r_b: float, r_a: float, r_v: float, boundary: BoundaryCondition) -> float:
        """Apply the boundary condition to the local and internal branch totals."""
        if boundary == BoundaryCondition.UNIFORM_HEAT_FLUX:
            # Grundmann (2016), Eq. 4.33.
            return r_b + 1 / (3 * r_a) * r_v**2
        if boundary == BoundaryCondition.UNIFORM_BOREHOLE_WALL_TEMP:
            # Grundmann (2016), Eqs. 4.28-4.29.
            eta = r_v / (2 * r_b) * (1 + 4 * r_b / r_a) ** 0.5
            return r_b * eta * coth(eta)
        raise NotImplementedError(f'Boundary Condition: "{boundary}" not implemented.')

    def calc_effective_bh_resistance_uhf(self, m_dot, temp):
        """
        Grundmann, Rachel Marie. "Improved design methods for ground heat exchangers."
        Master's thesis, Oklahoma State University, 2016.

        Eqn 4.33

        :param m_dot: mass flow rate, kg/s
        :param temp: temperature, C
        :return: effective_bhr_uhf: effective borehole resistance for
                 uniform heat flux boundary condition, K/(W/m)
        """

        validate_operating_point(self.fluid, m_dot, temp)
        r_a, r_b = self._branch_resistances(m_dot, temp)
        r_v = self.length / (m_dot * self.fluid.cp(temp))
        return self._effective_resistance(r_b, r_a, r_v, BoundaryCondition.UNIFORM_HEAT_FLUX)

    def calc_effective_bh_resistance_ubwt(self, m_dot, temp):
        """
        Grundmann, Rachel Marie. "Improved design methods for ground heat exchangers."
        Master's thesis, Oklahoma State University, 2016.

        Eqns 4.28 & 4.29

        :param m_dot: mass flow rate, kg/s
        :param temp: temperature, C
        :return: effective_bhr_ubwt: effective borehole resistance for
                 uniform borehole wall temperature boundary condition, K/(W/m)
        """

        validate_operating_point(self.fluid, m_dot, temp)
        r_a, r_b = self._branch_resistances(m_dot, temp)
        r_v = self.length / (m_dot * self.fluid.cp(temp))
        return self._effective_resistance(r_b, r_a, r_v, BoundaryCondition.UNIFORM_BOREHOLE_WALL_TEMP)

    def calc_cond_resist(self) -> tuple[float, float]:
        """
        Computes the pipe conduction resistance for the inner and outer pipes.
        :return: pipe conduction resistance, K/(W/m)
        """
        return self.inner_pipe.calc_cond_resist(), self.outer_pipe.calc_cond_resist()

    def calc_conv_resist(self, m_dot, temp) -> tuple[float, float]:
        """
        Computes the convection resistance for the inner pipe and annular space between inner and outer pipes.
        :param m_dot: mass flow rate, kg/s
        :param temp: temperature, C
        :return: convection resistance, K/(W/m)
        """
        return self.inner_pipe.calc_conv_resist(m_dot, temp), sum(self.calc_conv_resist_annulus(m_dot, temp))

    def calc_fluid_pipe_resist(self, m_dot, temp):
        """
        Calculates the convection resistance at the inner surface of the outer pipe
        and the conduction resistance of the outer pipe.

        This is ``R_c,ao + R_p,a``, the fluid-to-outer-pipe-wall portion of
        Grundmann (2016), Equation 4.5. It excludes grout resistance and the
        inner-annulus convection resistance assigned to ``R_a`` by Equation 4.4.

        :param m_dot: mass flow rate, kg/s
        :param temp: temperature, C
        :return: outer annular convection resistance and outer pipe conduction resistance, K/(W/m)
        """

        _, r_cond_outer_pipe = self.calc_cond_resist()
        r_conv_inside_outer_pipe = self.calc_conv_resist_annulus(m_dot, temp)[1]

        # Grundmann (2016), Eq. 4.5, excluding the grout term R_g.
        return r_cond_outer_pipe + r_conv_inside_outer_pipe
