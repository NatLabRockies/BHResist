import single from '../../bhr/examples/single-u.json';
import double from '../../bhr/examples/double-u.json';
import coaxial from '../../bhr/examples/coaxial.json';

export const examples = {
  single_u_tube: single,
  double_u_tube: double,
  coaxial,
};

// Labels use nominal IPS sizes or metric OD. Only outside diameters (metres)
// enter the configuration, as in PipeDiagrams.ipynb and bhr.pipe.Pipe.
export const pipeSizes = [
  { label: '3/4" IPS', value: 1.050 * 0.0254 },
  { label: '32 mm', value: 0.032 },
  { label: '1" IPS', value: 1.315 * 0.0254 },
  { label: '40 mm', value: 0.040 },
  { label: '1-1/4" IPS', value: 1.660 * 0.0254 },
  { label: '1-1/2" IPS', value: 1.900 * 0.0254 },
  { label: '50 mm', value: 0.050 },
  { label: '2" IPS', value: 2.375 * 0.0254 },
];

export type Kind = keyof typeof examples;
export type FlowConfiguration = 'PARALLEL' | 'SERIES';
type DoubleConfig = typeof double & { double_u_tube: { flow_configuration?: FlowConfiguration } };
export type Config = typeof single | DoubleConfig | typeof coaxial;

export function isSeries(config: Config): boolean {
  return 'double_u_tube' in config && config.double_u_tube.flow_configuration === 'SERIES';
}

export interface FluidProperties {
  density: number;
  dynamicViscosity: number;
  specificHeat: number;
  conductivity: number;
  prandtl: number;
  freezePoint: number;
}

export interface Report {
  configuration: Config;
  temperature_c: number;
  mass_flow_rate_kg_s: number;
  circuit_mass_flow_rate_kg_s: number;
  hydraulics: {
    pressure_loss_kpa: number;
    reynolds_number?: number;
    inner_pipe_reynolds_number?: number;
    annulus_reynolds_number?: number;
    inner_pipe_pressure_loss_kpa?: number;
    annulus_pressure_loss_kpa?: number;
  };
  contributions: {
    convection: number;
    pipe_conduction: number;
    grout: number;
    axial_correction: number;
  };
  totals: { local: number; effective: number };
  network: Record<string, number | null>;
  per_leg?: Record<string, number>;
  coaxial?: Record<string, number>;
}

export const types: { key: Kind; label: string }[] = [
  { key: 'single_u_tube', label: 'Single U-tube' },
  { key: 'double_u_tube', label: 'Double U-tube' },
  { key: 'coaxial', label: 'Coaxial' },
];

export const fluids: Record<string, string> = {
  water: 'Water',
  propylene_glycol: 'Propylene glycol',
  ethylene_glycol: 'Ethylene glycol',
  ethyl_alcohol: 'Ethyl alcohol',
  methyl_alcohol: 'Methyl alcohol',
};
