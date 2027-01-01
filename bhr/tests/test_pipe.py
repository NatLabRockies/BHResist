import unittest
from math import log

from scp import get_fluid

from bhr.pipe import Pipe


class TestPipe(unittest.TestCase):
    def setUp(self):
        self.inputs = {
            "pipe_outer_diameter": 0.0334,
            "pipe_dimension_ratio": 11,
            "pipe_length": 100,
            "pipe_conductivity": 0.4,
            "fluid_type": "WATER",
        }

    def test_init_pipe(self):
        p = Pipe(**self.inputs)
        tol = 1e-4

        # props
        self.assertAlmostEqual(p.pipe_conductivity, 0.4, delta=tol)

        # geometry
        self.assertAlmostEqual(p.pipe_outer_diameter, 0.0334, delta=tol)
        self.assertAlmostEqual(p.pipe_inner_diameter, 0.0273, delta=tol)
        self.assertAlmostEqual(p.pipe_length, 100, delta=tol)
        self.assertAlmostEqual(p.thickness, 0.00303, delta=tol)

        # areas
        self.assertAlmostEqual(p.area_cr_outer, 8.761e-4, delta=tol)
        self.assertAlmostEqual(p.area_cr_inner, 5.628e-4, delta=tol)
        self.assertAlmostEqual(p.area_cr_pipe, 3.078e-4, delta=tol)
        self.assertAlmostEqual(p.area_s_outer, 10.4929, delta=tol)
        self.assertAlmostEqual(p.area_s_inner, 8.5851, delta=tol)

        # volumes
        self.assertAlmostEqual(p.total_vol, 0.0876, delta=tol)
        self.assertAlmostEqual(p.fluid_vol, 0.0586, delta=tol)
        self.assertAlmostEqual(p.pipe_wall_vol, 0.0289, delta=tol)

    def test_adopts_user_defined_fluid(self):
        custom_fluid = get_fluid(
            "user_defined",
            viscosity=0.002,
            specific_heat=3200.0,
            density=1050.0,
            conductivity=0.42,
        )
        inputs = self.inputs.copy()
        inputs.pop("fluid_type")
        pipe = Pipe(**inputs, fluid=custom_fluid)

        self.assertIs(pipe.fluid, custom_fluid)

        replacement = get_fluid("water")
        pipe.set_fluid(replacement)
        self.assertIs(pipe.fluid, replacement)

    def test_mdot_to_re(self):
        p = Pipe(**self.inputs)
        tol = 0.1
        self.assertAlmostEqual(p.mdot_to_re(0.1, 20), 4649.9, delta=tol)

    def test_vdot_to_re(self):
        pipe = Pipe(**self.inputs)
        for m_dot, temp in [(0.0, 20), (0.1, 5), (0.5, 30)]:
            with self.subTest(m_dot=m_dot, temp=temp):
                v_dot = pipe.mdot_to_vdot(m_dot, temp)
                self.assertAlmostEqual(pipe.vdot_to_re(v_dot, temp), pipe.mdot_to_re(m_dot, temp))

    def test_reynolds_flow_limits(self):
        pipe = Pipe(**self.inputs)
        for method, name in [(pipe.mdot_to_re, "m_dot"), (pipe.vdot_to_re, "v_dot")]:
            self.assertEqual(method(0.0, 20), 0.0)
            for flow in (-0.1, float("nan"), float("inf"), float("-inf")):
                with self.subTest(method=method.__name__, flow=flow), self.assertRaisesRegex(ValueError, name):
                    method(flow, 20)

    def test_mass_to_volume_flow(self):
        pipe = Pipe(**self.inputs)
        mass_flow_rate = 0.1
        temperature = 20

        self.assertAlmostEqual(
            pipe.mdot_to_vdot(mass_flow_rate, temperature),
            mass_flow_rate / pipe.fluid.density(temperature),
        )

    def test_pipe_diameter_helpers(self):
        pipe = Pipe(**self.inputs)
        dimension_ratio = 11
        nominal_to_outer_diameter = {
            0.75: 1.05,
            1.0: 1.315,
            1.25: 1.66,
            1.5: 1.9,
            2.0: 2.375,
            3.0: 3.5,
            4.0: 4.5,
            6.0: 6.625,
            8.0: 8.625,
        }

        for nominal_size, outer_diameter_inches in nominal_to_outer_diameter.items():
            with self.subTest(nominal_size=nominal_size):
                inner_diameter, outer_diameter = pipe.get_pipe_diameters_imperial(nominal_size, dimension_ratio)
                self.assertAlmostEqual(outer_diameter, outer_diameter_inches * 0.0254)
                self.assertAlmostEqual(
                    inner_diameter,
                    Pipe.get_inner_dia(outer_diameter_inches, dimension_ratio) * 0.0254,
                )

        with self.assertRaisesRegex(ValueError, "Unsupported pipe size"):
            pipe.get_pipe_diameters_imperial(10, dimension_ratio)

    def test_friction_factor_outside_transition(self):
        pipe = Pipe(**self.inputs)
        for re in (100, 1000, 1400, 2000):
            self.assertEqual(pipe.friction_factor(re), 64.0 / re)
        for re in (4000, 5000, 15000, 25000):
            self.assertEqual(pipe.friction_factor(re), (0.79 * log(re) - 1.64) ** (-2.0))

    def test_friction_factor_requires_positive_finite_reynolds_number(self):
        pipe = Pipe(**self.inputs)
        for re in (0, -1, float("inf"), float("nan")):
            with self.subTest(re=re), self.assertRaises(ValueError):
                pipe.friction_factor(re)

    def test_friction_factor_transition(self):
        pipe = Pipe(**self.inputs)
        # Reference values from the Hermite-linear pressure-loss diagrams.
        for re, expected in [
            (2150, 0.030983533263),
            (2300, 0.031704496257),
            (3000, 0.036720507078),
            (3700, 0.041736517898),
            (3850, 0.041982441729),
        ]:
            with self.subTest(re=re):
                self.assertAlmostEqual(pipe.friction_factor(re), expected, delta=1e-12)

        slope = 7.16572974396e-6
        for re in range(2300, 3700, 100):
            self.assertAlmostEqual(pipe.friction_factor(re + 100) - pipe.friction_factor(re), 100 * slope, delta=1e-12)

    def test_friction_factor_joins(self):
        f = Pipe(**self.inputs).friction_factor
        # One-sided differences at the join detect jumps in either value or slope.
        h = 0.01
        for re in (2000, 2300, 3700, 4000):
            with self.subTest(re=re):
                left = (3 * f(re) - 4 * f(re - h) + f(re - 2 * h)) / (2 * h)
                right = (4 * f(re + h) - f(re + 2 * h) - 3 * f(re)) / (2 * h)
                self.assertAlmostEqual(left, right, delta=1e-11)

    def test_laminar_nusselt(self):
        p = Pipe(**self.inputs)
        tol = 0.01
        self.assertAlmostEqual(p.laminar_nusselt(), 4.01, delta=tol)

    def test_turbulent_nusselt(self):
        p = Pipe(**self.inputs)
        tol = 0.01
        self.assertAlmostEqual(p.turbulent_nusselt(3000, 20), 19.55, delta=tol)
        self.assertAlmostEqual(p.turbulent_nusselt(10000, 20), 79.50, delta=tol)

    def test_calc_conduction_resistance(self):
        p = Pipe(**self.inputs)
        tolerance = 0.00001
        self.assertAlmostEqual(p.calc_cond_resist(), 0.0798443, delta=tolerance)

    def test_calc_convection_resistance(self):
        p = Pipe(**self.inputs)
        temp = 20
        tol = 0.00001
        self.assertAlmostEqual(p.calc_conv_resist(0, temp), 0.13266, delta=tol)
        self.assertAlmostEqual(p.calc_conv_resist(0.07, temp), 0.026044, delta=tol)
        self.assertAlmostEqual(p.calc_conv_resist(2, temp), 0.00094, delta=tol)

    def test_convection_matches_value_and_slope_at_transition_limits(self):
        pipe = Pipe(**self.inputs)
        re_per_kg_s = pipe.mdot_to_re(1.0, 20)

        def resistance(re):
            return pipe.calc_conv_resist(re / re_per_kg_s, 20)

        h = 0.01
        for re in (2000, 4000):
            with self.subTest(re=re):
                self.assertAlmostEqual(resistance(re - 1e-6), resistance(re + 1e-6), delta=1e-9)
                a, b, c, d, e = (resistance(re + i * h) for i in (-2, -1, 0, 1, 2))
                left = (3 * c - 4 * b + a) / (2 * h)
                right = (-3 * c + 4 * d - e) / (2 * h)
                self.assertAlmostEqual(left, right, delta=1e-11)

    def test_calc_resist(self):
        pipe = Pipe(**self.inputs)
        tol = 0.00001
        self.assertAlmostEqual(pipe.calc_fluid_pipe_resist(0.5, 20), 0.082985, delta=tol)

    def test_pressure_loss(self):
        pipe = Pipe(**self.inputs)
        tol = 1
        self.assertAlmostEqual(pipe.pressure_loss(0.5, 20), 33533, delta=tol)
        self.assertEqual(pipe.pressure_loss(0, 20), 0)
        self.assertEqual(pipe.pressure_loss_v_dot(0, 20), 0)

    def test_pressure_loss_rejects_invalid_flow(self):
        pipe = Pipe(**self.inputs)
        for method, name in [(pipe.pressure_loss, "m_dot"), (pipe.pressure_loss_v_dot, "v_dot")]:
            for flow in (-0.5, float("-inf"), float("inf"), float("nan"), True, False):
                with self.subTest(method=method.__name__, flow=flow), self.assertRaisesRegex(ValueError, name):
                    method(flow, 20)

    def test_single_u_pressure_loss_per_meter(self):
        # One-inch DR-11 pipe, both legs of a 100 m borehole, 10 L/min.
        pipe = Pipe(0.033401, 11, 200, 0.4, "propylene_glycol", 0.25)
        for temp, expected in [(5, 106.96672), (15, 104.48310), (25, 126.34841)]:
            with self.subTest(temp=temp):
                loss_per_meter = pipe.pressure_loss_v_dot(10 / 60000, temp) / 100
                self.assertAlmostEqual(loss_per_meter, expected, delta=1e-4)

    def test_pressure_loss_from_volume_flow(self):
        pipe = Pipe(**self.inputs)
        temperature = 20
        volume_flow_rate = 0.0005
        mass_flow_rate = pipe.fluid.density(temperature) * volume_flow_rate

        self.assertAlmostEqual(
            pipe.pressure_loss_v_dot(volume_flow_rate, temperature),
            pipe.pressure_loss(mass_flow_rate, temperature),
        )
