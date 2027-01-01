from math import log, pi
from unittest import TestCase

from scp import get_fluid

from bhr.coaxial_borehole import Coaxial


class TestCoaxialBorehole(TestCase):
    def setUp(self):
        self.inputs = {
            "borehole_diameter": 0.115,
            "outer_pipe_outer_diameter": 0.064,
            "outer_pipe_dimension_ratio": 11,
            "outer_pipe_conductivity": 0.389,
            "inner_pipe_outer_diameter": 0.032,
            "inner_pipe_dimension_ratio": 11,
            "inner_pipe_conductivity": 0.389,
            "length": 200,
            "grout_conductivity": 1.5,
            "soil_conductivity": 3,
            "fluid_type": "WATER",
            "fluid_concentration": 0,
        }

    def test_init(self):
        coax = Coaxial(**self.inputs)
        self.assertEqual(coax.borehole_diameter, 0.115)

    def test_conductivity_changes_match_fresh_model(self):
        coax = Coaxial(**self.inputs)
        original = coax.calc_branches(0.5, 20)
        coax.inner_pipe.pipe_conductivity = 0.8
        coax.outer_pipe.pipe_conductivity = 0.5
        coax.grout_conductivity = 2.1
        changes = {"inner_pipe_conductivity": 0.8, "outer_pipe_conductivity": 0.5, "grout_conductivity": 2.1}
        updated = Coaxial(**(self.inputs | changes))
        self.assertNotEqual(coax.calc_branches(0.5, 20), original)
        self.assertEqual(coax.calc_cond_resist(), updated.calc_cond_resist())
        self.assertEqual(coax.calc_branches(0.5, 20), updated.calc_branches(0.5, 20))
        self.assertEqual(coax.calc_fluid_pipe_resist(0.5, 20), updated.calc_fluid_pipe_resist(0.5, 20))
        for method in ("calc_effective_bh_resistance_uhf", "calc_effective_bh_resistance_ubwt"):
            self.assertEqual(getattr(coax, method)(0.5, 20), getattr(updated, method)(0.5, 20))

    def test_invalid_annulus_diameters(self):
        for field in ("inner_pipe_outer_diameter", "outer_pipe_outer_diameter"):
            for value in (0.0, -0.01, float("nan"), float("inf"), float("-inf")):
                with self.subTest(field=field, value=value), self.assertRaisesRegex(ValueError, "finite and positive"):
                    Coaxial(**(self.inputs | {field: value}))

    def test_closed_annulus(self):
        self.inputs.update(
            outer_pipe_outer_diameter=0.068,
            outer_pipe_dimension_ratio=17,
            inner_pipe_outer_diameter=0.060,
        )
        with self.assertRaisesRegex(ValueError, "open annulus"):
            Coaxial(**self.inputs)

    def test_adopts_user_defined_fluid_throughout_model(self):
        custom_fluid = get_fluid(
            "user_defined",
            viscosity=0.002,
            specific_heat=3200.0,
            density=1050.0,
            conductivity=0.42,
        )
        inputs = self.inputs.copy()
        inputs.pop("fluid_type")
        inputs.pop("fluid_concentration")
        coax = Coaxial(**inputs, fluid=custom_fluid)

        self.assertIs(coax.fluid, custom_fluid)
        self.assertIs(coax.inner_pipe.fluid, custom_fluid)
        self.assertIs(coax.outer_pipe.fluid, custom_fluid)

        replacement = get_fluid("water")
        coax.set_fluid(replacement)
        self.assertIs(coax.fluid, replacement)
        self.assertIs(coax.inner_pipe.fluid, replacement)
        self.assertIs(coax.outer_pipe.fluid, replacement)

    def test_re_annulus(self):
        coax = Coaxial(**self.inputs)

        # laminar flow
        self.assertAlmostEqual(coax.re_annulus(m_dot=0.1, temp=20), 1506.215, delta=1e-3)
        # transitional flow
        self.assertAlmostEqual(coax.re_annulus(m_dot=0.2, temp=20), 3012.430, delta=1e-3)
        self.assertAlmostEqual(coax.re_annulus(m_dot=0.5, temp=20), 7531.077, delta=1e-3)

    def test_vdot_to_re_annulus(self):
        coax = Coaxial(**self.inputs)
        for m_dot, temp in [(0.0, 20), (0.1, 5), (0.2, 20), (1.0, 30)]:
            with self.subTest(m_dot=m_dot, temp=temp):
                v_dot = m_dot / coax.fluid.density(temp)
                self.assertAlmostEqual(coax.vdot_to_re_annulus(v_dot, temp), coax.re_annulus(m_dot, temp))

    def test_annular_reynolds_flow_limits(self):
        coax = Coaxial(**self.inputs)
        for method, name in [(coax.re_annulus, "m_dot"), (coax.vdot_to_re_annulus, "v_dot")]:
            self.assertEqual(method(0.0, 20), 0.0)
            for flow in (-0.1, float("nan"), float("inf"), float("-inf")):
                with self.subTest(method=method.__name__, flow=flow), self.assertRaisesRegex(ValueError, name):
                    method(flow, 20)

    def test_annular_reynolds_from_velocity(self):
        coax = Coaxial(**self.inputs)
        fluid = get_fluid("propylene_glycol", concentration=0.2)
        coax.set_fluid(fluid)
        outer = coax.outer_pipe.pipe_inner_diameter
        inner = coax.inner_pipe.pipe_outer_diameter
        v_dot = 0.0005  # m³/s through each passage
        velocity = v_dot / (pi * (outer**2 - inner**2) / 4)
        expected = fluid.density(20) * velocity * (outer - inner) / fluid.mu(20)
        self.assertAlmostEqual(coax.vdot_to_re_annulus(v_dot=v_dot, temp=20), expected)

    def test_laminar_annulus_pressure_loss(self):
        coax = Coaxial(**self.inputs)
        self.assertEqual(coax.pressure_loss_annulus(0, 20), 0)
        # Fully developed annular Poiseuille flow, independently evaluated using radii.
        outer = coax.outer_pipe.pipe_inner_diameter / 2
        inner = coax.inner_pipe.pipe_outer_diameter / 2
        geometry = outer**4 - inner**4 - (outer**2 - inner**2) ** 2 / log(outer / inner)
        volume_flow = 0.1 / coax.fluid.density(20)
        expected = 8 * coax.fluid.mu(20) * coax.length * volume_flow / (pi * geometry)
        self.assertAlmostEqual(coax.pressure_loss_annulus(0.1, 20), expected)

    def test_narrow_annulus_pressure_loss(self):
        # In the narrow-gap limit, the laminar Darcy factor approaches 96 / Re.
        self.inputs.update(
            outer_pipe_outer_diameter=0.068, outer_pipe_dimension_ratio=17, inner_pipe_outer_diameter=0.059999
        )
        coax = Coaxial(**self.inputs)
        velocity = 0.01
        density = coax.fluid.density(20)
        diameter = coax.annular_hydraulic_diameter
        flow = velocity * density * coax.annular_wetted_perimeter * diameter / 4
        expected = 48 * coax.fluid.mu(20) * coax.length * velocity / diameter**2
        self.assertAlmostEqual(coax.pressure_loss_annulus(flow, 20) / expected, 1.0)

    def test_annulus_pressure_loss_at_higher_flows(self):
        coax = Coaxial(**self.inputs)
        # Transition and turbulent flow using the corrected Reynolds number.
        self.assertAlmostEqual(coax.pressure_loss_annulus(0.3, 20), 8973.196, delta=0.001)
        self.assertAlmostEqual(coax.pressure_loss_annulus(0.5, 20), 26024.021, delta=0.001)

    def test_laminar_nusselt_annulus(self):
        coax = Coaxial(**self.inputs)

        tolerance = 1e-3

        self.assertAlmostEqual(coax.laminar_nusselt_annulus()[0], 5.4394, delta=tolerance)
        self.assertAlmostEqual(coax.laminar_nusselt_annulus()[1], 4.5980, delta=tolerance)

    def test_turbulent_nusselt_annulus(self):
        coax = Coaxial(**self.inputs)
        self.assertAlmostEqual(coax.turbulent_nusselt_annulus(re=10000, temp=20)[0], 72.0409, delta=1e-3)
        self.assertAlmostEqual(coax.turbulent_nusselt_annulus(re=20000, temp=20)[1], 125.4305, delta=1e-3)

    def test_convective_resist_annulus(self):
        coax = Coaxial(**self.inputs)

        # Both annular surfaces in laminar flow and on either side of the transition midpoint.
        for flow, inner, outer in [
            (0.1, 0.062236, 0.044993),
            (0.2, 0.050530, 0.035192),
            (0.5, 0.006864, 0.004212),
        ]:
            with self.subTest(flow=flow):
                r_inner, r_outer = coax.calc_conv_resist_annulus(flow, 20)
                self.assertAlmostEqual(r_inner, inner, delta=1e-6)
                self.assertAlmostEqual(r_outer, outer, delta=1e-6)

        # fully turbulent flow above the interpolation range
        fully_turbulent = coax.calc_conv_resist_annulus(m_dot=1.0, temp=20)
        transitional = coax.calc_conv_resist_annulus(m_dot=0.5, temp=20)
        self.assertLess(fully_turbulent[0], transitional[0])
        self.assertLess(fully_turbulent[1], transitional[1])

    def test_annulus_convection_matches_value_and_slope_at_transition_limits(self):
        coax = Coaxial(**self.inputs)
        re_per_kg_s = coax.re_annulus(1.0, 20)

        def resistance(re, surface):
            return coax.calc_conv_resist_annulus(re / re_per_kg_s, 20)[surface]

        h = 0.01
        for re in (2300, 10000):
            for surface in (0, 1):
                with self.subTest(re=re, surface=surface):
                    self.assertAlmostEqual(resistance(re - 1e-6, surface), resistance(re + 1e-6, surface), delta=1e-9)
                    a, b, c, d, e = (resistance(re + i * h, surface) for i in (-2, -1, 0, 1, 2))
                    left = (3 * c - 4 * b + a) / (2 * h)
                    right = (-3 * c + 4 * d - e) / (2 * h)
                    self.assertAlmostEqual(left, right, delta=1e-11)

    def test_calc_conv_resist_returns_inner_pipe_and_annular_values(self):
        coax = Coaxial(**self.inputs)
        mass_flow_rate = 0.5
        temperature = 20

        expected_inner = coax.inner_pipe.calc_conv_resist(mass_flow_rate, temperature)
        expected_annular = sum(coax.calc_conv_resist_annulus(mass_flow_rate, temperature))

        self.assertEqual(
            coax.calc_conv_resist(mass_flow_rate, temperature),
            (expected_inner, expected_annular),
        )

    def test_calc_local_bh_resistance(self):
        coax = Coaxial(**self.inputs)

        # laminar flow
        self.assertAlmostEqual(coax.calc_local_bh_resistance(m_dot=0.1, temp=20)[0], 0.3472, delta=1e-3)
        # transitional flow
        self.assertAlmostEqual(coax.calc_local_bh_resistance(m_dot=0.2, temp=20)[0], 0.3190, delta=1e-3)
        self.assertAlmostEqual(coax.calc_local_bh_resistance(m_dot=0.5, temp=20)[0], 0.2405, delta=1e-3)

    def test_calc_fluid_pipe_resist_uses_outer_annulus_path(self):
        coax = Coaxial(**self.inputs)
        _, outer_pipe_conduction = coax.calc_cond_resist()
        _, outer_annulus_convection = coax.calc_conv_resist_annulus(m_dot=0.5, temp=20)

        expected = outer_pipe_conduction + outer_annulus_convection
        self.assertAlmostEqual(coax.calc_fluid_pipe_resist(m_dot=0.5, temp=20), expected)

    def test_calc_effective_bh_resistance_uhf(self):
        coax = Coaxial(**self.inputs)

        self.assertAlmostEqual(coax.calc_effective_bh_resistance_uhf(m_dot=0.02, temp=20), 7.07, delta=1e-3)

    def test_calc_effective_bh_resistance_ubwt(self):
        coax = Coaxial(**self.inputs)

        self.assertAlmostEqual(coax.calc_effective_bh_resistance_ubwt(m_dot=0.02, temp=20), 2.31, delta=1e-3)
